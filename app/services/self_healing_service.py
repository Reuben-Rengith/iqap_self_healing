"""Self-healing service for test execution integration."""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, UTC
from sqlalchemy.orm import Session

from app.agents.self_healing.self_healing_agent import SelfHealingAgent
from app.models.models import (
    SelfHealingConfig,
    SelfHealingEvent,
    HealingAlternative,
    SelfHealingLearning,
    TestStep,
    TestRun,
    TestSuite,
    Screenshot
)

logger = logging.getLogger(__name__)


class SelfHealingService:
    """
    Service for managing self-healing functionality.
    
    Responsibilities:
    - Coordinate healing attempts
    - Manage healing configuration
    - Track healing events and history
    - Update test steps with healed selectors
    - Manage learning and patterns
    """
    
    def __init__(self, db: Session, llm_config: Optional[Dict[str, Any]] = None):
        self.db = db
        self.agent = SelfHealingAgent(llm_config=llm_config)
    
    async def attempt_healing(
        self,
        test_run_id: int,
        test_step_id: int,
        original_selector: str,
        action_type: str,
        failure_reason: str,
        page_context: Dict[str, Any],
        page_handler: Any = None  # Browser page object for testing selectors
    ) -> Dict[str, Any]:
        """
        Attempt to heal a failed test step.
        
        Args:
            test_run_id: Test run ID
            test_step_id: Test step ID
            original_selector: Original selector that failed
            action_type: Action type (click, type, etc.)
            failure_reason: Reason for failure
            page_context: Page context including HTML, URL, etc.
            page_handler: Browser page object for testing selectors
            
        Returns:
            Healing result with success status and healed selector
        """
        logger.info(f"Attempting self-healing for step {test_step_id}")
        
        # Get configuration
        config = self._get_healing_config(test_run_id)
        
        # Check if healing is enabled
        if not config or not config.enabled:
            logger.info("Self-healing disabled")
            return {
                "success": False,
                "reason": "Self-healing disabled",
                "healed_selector": None
            }
        
        # Create healing event
        healing_event = SelfHealingEvent(
            test_run_id=test_run_id,
            test_step_id=test_step_id,
            config_id=config.id if config else None,
            original_selector=original_selector,
            original_action=action_type,
            failure_reason=failure_reason,
            healing_status="in_progress",
            healing_started_at=datetime.now(UTC)
        )
        self.db.add(healing_event)
        self.db.commit()
        
        try:
            # Load historical learnings
            historical_patterns = self._load_historical_patterns(
                original_selector,
                action_type,
                page_context.get("url", "")
            )
            
            # Prepare config for agent
            agent_config = {
                "max_attempts": 20 ,#config.max_healing_attempts if config else 20,
                "min_confidence_score": config.min_confidence_score if config else 70,
                "auto_update": config.auto_update_on_success if config else False,
                "require_approval": config.require_manual_approval if config else True,
                "strategies_enabled": {
                    "ai": config.use_ai_healing if config else True,
                    "xpath": config.use_xpath_alternatives if config else True,
                    "text": config.use_text_content if config else True,
                    "aria": config.use_aria_labels if config else True,
                    "visual": config.use_image_recognition if config else False
                }
            }
            
            # Add historical patterns to page context
            page_context["historical_patterns"] = historical_patterns
            page_context["page_handler"] = page_handler  # Pass page handler for testing selectors
            
            # Attempt healing with agent
            healing_result = await self.agent.heal_selector(
                original_selector=original_selector,
                action_type=action_type,
                failure_reason=failure_reason,
                page_context=page_context,
                config=agent_config
            )
            
            # Update healing event with results
            healing_event.healing_status = "succeeded" if healing_result["success"] else "failed"
            healing_event.healing_completed_at = datetime.now(UTC)
            healing_event.healing_duration_ms = healing_result["duration_ms"]
            healing_event.attempts_made = healing_result["attempts_made"]
            
            if healing_result["success"]:
                healing_event.healed_selector = healing_result["healed_selector"]
                healing_event.healing_strategy = healing_result["strategy"]
                healing_event.confidence_score = healing_result["confidence"]
                healing_event.ai_suggestions = healing_result.get("ai_suggestions", [])
                
                # Set approval status based on config
                if config and config.auto_update_on_success:
                    healing_event.approval_status = "auto_applied"
                    healing_event.applied_to_test = True
                    # Update test step immediately
                    self._update_test_step_selector(test_step_id, healing_result["healed_selector"])
                else:
                    healing_event.approval_status = "pending"
                    healing_event.applied_to_test = False
            else:
                # Healing failed - no selector to approve, mark as not applicable
                healing_event.approval_status = "not_applicable"
                healing_event.applied_to_test = False
            
            # Save all attempts
            for i, attempt in enumerate(healing_result["all_attempts"]):
                alt = HealingAlternative(
                    healing_event_id=healing_event.id,
                    selector=attempt["selector"],
                    strategy=attempt["strategy"],
                    attempt_order=i + 1,
                    success=attempt["success"],
                    error_message=attempt["error"],
                    confidence_score=attempt["confidence"],
                    element_found=attempt["success"]
                )
                self.db.add(alt)
            
            # Save learning if present
            if healing_result.get("learning"):
                self._save_learning(healing_result["learning"], test_run_id)
            
            self.db.commit()
            
            logger.info(f"{'Healing succeeded' if healing_result['success'] else 'Healing failed'}")
            
            return {
                "success": healing_result["success"],
                "healed_selector": healing_result["healed_selector"],
                "strategy": healing_result["strategy"],
                "confidence": healing_result["confidence"],
                "requires_approval": config.require_manual_approval if config else True,
                "auto_applied": config.auto_update_on_success if config and healing_result["success"] else False,
                "healing_event_id": healing_event.id,
                "attempts_made": healing_result["attempts_made"],
                "duration_ms": healing_result["duration_ms"]
            }
            
        except Exception as e:
            logger.error(f"Healing error: {e}", exc_info=True)
            healing_event.healing_status = "failed"
            healing_event.healing_completed_at = datetime.now(UTC)
            healing_event.failure_reason = str(e)
            self.db.commit()
            
            return {
                "success": False,
                "reason": str(e),
                "healed_selector": None
            }
    
    def approve_healing(
        self,
        healing_event_id: int,
        approved_by: str,
        apply_to_test: bool = True
    ) -> Dict[str, Any]:
        """
        Approve a healing event and optionally apply to test.
        
        Args:
            healing_event_id: Healing event ID
            approved_by: User who approved
            apply_to_test: Whether to update test step
            
        Returns:
            Result of approval
        """
        healing_event = self.db.query(SelfHealingEvent).filter(
            SelfHealingEvent.id == healing_event_id
        ).first()
        
        if not healing_event:
            return {"success": False, "error": "Healing event not found"}
        
        healing_event.approval_status = "approved"
        healing_event.approved_by = approved_by
        healing_event.approved_at = datetime.now(UTC)
        
        if apply_to_test and healing_event.healed_selector:
            self._update_test_step_selector(
                healing_event.test_step_id,
                healing_event.healed_selector
            )
            healing_event.applied_to_test = True
        
        self.db.commit()
        
        logger.info(f"Healing event {healing_event_id} approved by {approved_by}")
        
        return {
            "success": True,
            "applied": apply_to_test,
            "healed_selector": healing_event.healed_selector
        }
    
    def reject_healing(
        self,
        healing_event_id: int,
        rejected_by: str,
        reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """Reject a healing event"""
        healing_event = self.db.query(SelfHealingEvent).filter(
            SelfHealingEvent.id == healing_event_id
        ).first()
        
        if not healing_event:
            return {"success": False, "error": "Healing event not found"}
        
        healing_event.approval_status = "rejected"
        healing_event.approved_by = rejected_by
        healing_event.approved_at = datetime.now(UTC)
        if reason:
            healing_event.notes = reason
        
        self.db.commit()
        
        logger.info(f"Healing event {healing_event_id} rejected by {rejected_by}")
        
        return {"success": True}
    
    def get_healing_history(
        self,
        test_run_id: Optional[int] = None,
        test_step_id: Optional[int] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get healing history"""
        query = self.db.query(SelfHealingEvent)
        
        if test_run_id:
            query = query.filter(SelfHealingEvent.test_run_id == test_run_id)
        if test_step_id:
            query = query.filter(SelfHealingEvent.test_step_id == test_step_id)
        
        events = query.order_by(SelfHealingEvent.created_at.desc()).limit(limit).all()
        
        return [
            {
                "id": event.id,
                "test_run_id": event.test_run_id,
                "test_step_id": event.test_step_id,
                "original_selector": event.original_selector,
                "healed_selector": event.healed_selector,
                "strategy": event.healing_strategy,
                "confidence": event.confidence_score,
                "status": event.healing_status,
                "approval_status": event.approval_status,
                "applied": event.applied_to_test,
                "attempts": event.attempts_made,
                "duration_ms": event.healing_duration_ms,
                "created_at": event.created_at.isoformat() if event.created_at else None,
                "success_rate": event.success_rate
            }
            for event in events
        ]
    
    def get_healing_stats(
        self,
        test_run_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Get healing statistics"""
        query = self.db.query(SelfHealingEvent)
        
        if test_run_id:
            query = query.filter(SelfHealingEvent.test_run_id == test_run_id)
        
        all_events = query.all()
        
        total = len(all_events)
        succeeded = sum(1 for e in all_events if e.healing_status == "succeeded")
        failed = sum(1 for e in all_events if e.healing_status == "failed")
        pending_approval = sum(1 for e in all_events if e.approval_status == "pending")
        approved = sum(1 for e in all_events if e.approval_status == "approved")
        rejected = sum(1 for e in all_events if e.approval_status == "rejected")
        auto_applied = sum(1 for e in all_events if e.approval_status == "auto_applied")
        
        avg_duration = (
            sum(e.healing_duration_ms for e in all_events if e.healing_duration_ms) / total
            if total > 0 else 0
        )
        
        avg_attempts = (
            sum(e.attempts_made for e in all_events if e.attempts_made) / total
            if total > 0 else 0
        )
        
        # Strategy breakdown with success rates
        strategies = {}
        strategy_success = {}
        for event in all_events:
            if event.healing_strategy:
                strategy = event.healing_strategy
                strategies[strategy] = strategies.get(strategy, 0) + 1
                if event.healing_status == "succeeded":
                    strategy_success[strategy] = strategy_success.get(strategy, 0) + 1
        
        by_strategy = []
        for strategy, count in strategies.items():
            successes = strategy_success.get(strategy, 0)
            by_strategy.append({
                "strategy": strategy,
                "count": count,
                "success_rate": round((successes / count * 100) if count > 0 else 0, 1)
            })
        
        # Get recent events (last 5)
        recent_events = sorted(all_events, key=lambda e: e.created_at, reverse=True)[:5]
        
        # Average confidence score
        avg_confidence = (
            sum(e.confidence_score for e in all_events if e.confidence_score) / total
            if total > 0 else 0
        )
        
        return {
            "total_events": total,
            "successful_healings": succeeded,
            "failed_healings": failed,
            "success_rate": round((succeeded / total * 100) if total > 0 else 0, 1),
            "pending_approvals": pending_approval,
            "approved": approved,
            "rejected": rejected,
            "auto_applied": auto_applied,
            "average_confidence": round(avg_confidence, 1),
            "average_duration_ms": int(avg_duration),
            "by_strategy": by_strategy,
            "recent_events": [
                {
                    "id": e.id,
                    "test_run_id": e.test_run_id,
                    "test_step_id": e.test_step_id,
                    "original_action": e.original_action,
                    "healing_status": e.healing_status,
                    "approval_status": e.approval_status,
                    "created_at": e.created_at.isoformat() if e.created_at else None
                }
                for e in recent_events
            ]
        }
    
    def create_config(
        self,
        config_name: str,
        test_suite_id: Optional[int] = None,
        **settings
    ) -> SelfHealingConfig:
        """Create a new healing configuration"""
        config = SelfHealingConfig(
            config_name=config_name,
            test_suite_id=test_suite_id,
            **settings
        )
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        
        logger.info(f"Created self-healing config: {config_name}")
        return config
    
    def get_config(self, config_id: int) -> Optional[SelfHealingConfig]:
        """Get healing configuration by ID"""
        return self.db.query(SelfHealingConfig).filter(
            SelfHealingConfig.id == config_id
        ).first()
    
    def get_default_config(self) -> Optional[SelfHealingConfig]:
        """Get default healing configuration"""
        return self.db.query(SelfHealingConfig).filter(
            SelfHealingConfig.is_default == True,
            SelfHealingConfig.is_active == True
        ).first()
    
    def update_config(
        self,
        config_id: int,
        **settings
    ) -> Optional[SelfHealingConfig]:
        """Update healing configuration"""
        config = self.get_config(config_id)
        if not config:
            return None
        
        for key, value in settings.items():
            if hasattr(config, key):
                setattr(config, key, value)
        
        config.updated_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(config)
        
        logger.info(f"Updated self-healing config: {config.config_name}")
        return config
    
    def _get_healing_config(self, test_run_id: int) -> Optional[SelfHealingConfig]:
        """Get healing configuration for a test run"""
        # Try to get test suite config
        test_run = self.db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if test_run and test_run.test_suites:
            for suite in test_run.test_suites:
                config = self.db.query(SelfHealingConfig).filter(
                    SelfHealingConfig.test_suite_id == suite.id,
                    SelfHealingConfig.is_active == True
                ).first()
                if config:
                    return config
        
        # Fall back to default config
        return self.get_default_config()
    
    def _update_test_step_selector(self, test_step_id: int, new_selector: str) -> None:
        """
        Update test step with healed selector.
        
        This method updates:
        1. The TestStep record (for current execution tracking)
        2. The TestSuite.structured_steps JSON (so future runs use the healed selector)
        """
        test_step = self.db.query(TestStep).filter(TestStep.id == test_step_id).first()
        if not test_step:
            logger.warning(f"Test step {test_step_id} not found for selector update")
            return
            
        original_selector = test_step.selector
        step_number = test_step.step_number
        test_run_id = test_step.test_run_id
        
        # Update the TestStep record
        test_step.selector = new_selector
        logger.info(f"Updated test step {test_step_id} selector to: {new_selector}")
        
        # Also update the TestSuite.structured_steps to persist for future runs
        self._update_suite_structured_steps(
            test_run_id=test_run_id,
            step_number=step_number,
            original_selector=original_selector,
            new_selector=new_selector
        )
        
        self.db.commit()
    
    def _update_suite_structured_steps(
        self,
        test_run_id: int,
        step_number: int,
        original_selector: str,
        new_selector: str
    ) -> None:
        """
        Update the TestSuite.structured_steps JSON with the healed selector.
        
        This ensures that future runs of the same test suite use the healed selector
        instead of requiring self-healing again.
        """
        # Get the test run
        test_run = self.db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            logger.warning(f"Test run {test_run_id} not found for suite update")
            return
        
        # Get associated test suites
        suites = test_run.test_suites
        if not suites:
            logger.info(f"No test suites associated with test run {test_run_id}")
            return
        
        for suite in suites:
            if not suite.structured_steps:
                continue
                
            # Find and update ALL steps with the same selector in structured_steps JSON
            # This ensures that if multiple steps use the same wrong selector, they all get fixed
            updated = False
            update_count = 0
            steps = list(suite.structured_steps)  # Make a copy to modify
            
            for i, step in enumerate(steps):
                step_selector = step.get("selector")
                
                # Update ALL steps that have the same original selector (not just the first one)
                if step_selector == original_selector:
                    steps[i] = {**step, "selector": new_selector}
                    updated = True
                    update_count += 1
                    logger.info(
                        f"Updated suite '{suite.name}' (ID: {suite.id}) "
                        f"step {i + 1} selector: '{original_selector}' → '{new_selector}'"
                    )
                    # NOTE: No break here - continue to update ALL matching steps!
            
            if update_count > 1:
                logger.info(f" Fixed {update_count} steps with the same selector in suite '{suite.name}'")
            
            if updated:
                # Update the suite's structured_steps
                suite.structured_steps = steps
                logger.info(f"Persisted healed selector to suite '{suite.name}' for future runs")
            else:
                logger.warning(
                    f"Could not find matching step in suite '{suite.name}' "
                    f"(step_number={step_number}, original_selector='{original_selector}')"
                )
    
    def _load_historical_patterns(
        self,
        original_selector: str,
        action_type: str,
        page_url: str
    ) -> List[Dict[str, Any]]:
        """Load historical healing patterns from database"""
        # Extract domain from URL
        try:
            from urllib.parse import urlparse
            domain = urlparse(page_url).netloc
        except:
            domain = ""
        
        # Query for similar past healings
        learnings = self.db.query(SelfHealingLearning).filter(
            SelfHealingLearning.action_type == action_type,
            SelfHealingLearning.success_rate > 50  # Only successful patterns
        ).order_by(
            SelfHealingLearning.success_rate.desc(),
            SelfHealingLearning.times_applied.desc()
        ).limit(5).all()
        
        patterns = []
        for learning in learnings:
            patterns.append({
                "original_selector": learning.original_selector_pattern,
                "healed_selector": learning.healed_selector_pattern,
                "strategy": learning.transformation_rule.get("strategy") if learning.transformation_rule else "unknown",
                "success_rate": learning.success_rate,
                "success_count": learning.success_count,
                "times_applied": learning.times_applied
            })
        
        return patterns
    
    def _save_learning(self, learning: Dict[str, Any], test_run_id: int) -> None:
        """Save learning pattern to database"""
        try:
            # Check if similar pattern already exists
            existing = self.db.query(SelfHealingLearning).filter(
                SelfHealingLearning.original_selector_pattern == learning.get("transformation_rule", {}).get("from_pattern"),
                SelfHealingLearning.healed_selector_pattern == learning.get("transformation_rule", {}).get("to_pattern")
            ).first()
            
            if existing:
                # Update existing pattern
                existing.times_applied += 1
                existing.success_count += 1
                existing.success_rate = int((existing.success_count / existing.times_applied) * 100)
                existing.last_used_at = datetime.now(UTC)
                logger.info(f"Updated existing learning pattern")
            else:
                # Create new learning
                new_learning = SelfHealingLearning(
                    original_selector_pattern=learning.get("transformation_rule", {}).get("from_pattern", ""),
                    healed_selector_pattern=learning.get("transformation_rule", {}).get("to_pattern", ""),
                    transformation_rule=learning.get("transformation_rule", {}),
                    element_type=learning.get("applicability", {}).get("element_types", [""])[0] if learning.get("applicability") else "",
                    action_type="",  # Would come from context
                    times_applied=1,
                    success_count=1,
                    success_rate=100,
                    confidence_trend=[learning.get("confidence", 0)]
                )
                self.db.add(new_learning)
                logger.info(f"Created new learning pattern")
            
            self.db.commit()
            
        except Exception as e:
            logger.error(f"Error saving learning: {e}")
            self.db.rollback()

