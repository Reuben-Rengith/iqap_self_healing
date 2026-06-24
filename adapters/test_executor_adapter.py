"""
Test Executor Adapter

Bridges old TestExecutor interface to new TestExecutionService.
Allows existing routes to work without modification during migration.
"""
import json
import logging
import re
from typing import Optional
from sqlalchemy.orm import Session
from datetime import datetime, UTC

# Old imports (existing code)
from app.models.models import TestRun, TestStep
from app.services.websocket_manager import WebSocketManager
from app.core.config import settings

# New imports (refactored code)
import sys
from pathlib import Path

# Add src to path for iqap imports
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

from iqap.application.services import TestExecutionService
from iqap.infrastructure.ai import LLMProviderFactory


logger = logging.getLogger(__name__)


class TestExecutorAdapter:
    """
    Adapter that makes new TestExecutionService compatible with old TestExecutor interface.
    
    This allows existing routes to continue working while we gradually migrate to the new architecture.
    
    Example:
        # Old code (still works!)
        executor = TestExecutor(websocket_manager)
        await executor.execute_test_run(test_run_id, db)
        
        # New code (using adapter)
        executor = TestExecutorAdapter(websocket_manager)
        await executor.execute_test_run(test_run_id, db)  # Same interface!
    """
    
    def __init__(self, websocket_manager: WebSocketManager):
        """
        Initialize adapter.
        
        Args:
            websocket_manager: WebSocket manager for real-time updates
        """
        self.websocket_manager = websocket_manager
        
        # Initialize new service
        llm_config = self._get_llm_config()
        self.service = TestExecutionService(
            llm_config=llm_config,
            websocket_manager=websocket_manager
        )
        
        logger.info("TestExecutorAdapter initialized (using new architecture)")
    
    def _validate_and_fix_steps(self, steps: list) -> list:
        """
        Validate generated steps and fix common issues.
        
        Args:
            steps: List of generated test steps
            
        Returns:
            Fixed list of steps (may have some steps removed)
        """
        logger.info(f"VALIDATION STARTING - Checking {len(steps)} generated steps...")

        from src.iqap.infrastructure.ai.utils.gojs_step_normalizer import normalize_gojs_selection_steps

        steps = normalize_gojs_selection_steps(steps)
        
        # Inject scroll steps before palette element clicks/drags
        steps = self._inject_palette_scroll_steps(steps)
        
        fixed_steps = []
        removed_count = 0
        
        for i, step in enumerate(steps):
            action = step.get("action")
            
            # Validate wait_for_text has required "text" parameter
            if action == "wait_for_text":
                text_param = step.get("text") or step.get("value")
                logger.info(f"   Step {i+1}: wait_for_text - text_param={repr(text_param)}")
                if not text_param or (isinstance(text_param, str) and not text_param.strip()):
                    logger.warning(
                        f"Step {i+1}: wait_for_text missing 'text' parameter - REMOVING STEP\n"
                        f"   Description: {step.get('description', 'N/A')}\n"
                        f"   This is an AI generation error - the step will be skipped."
                    )
                    removed_count += 1
                    continue  # Skip this step
                
                # Ensure text is in the "text" field (not "value")
                if not step.get("text") and step.get("value"):
                    step["text"] = step.get("value")
                    logger.info(f"   Fixed: Moved 'value' to 'text' parameter")
            
            # Validate wait_time has required "timeout" parameter
            elif action == "wait_time":
                timeout_param = step.get("timeout")
                if not timeout_param:
                    logger.warning(
                        f"Step {i+1}: wait_time missing 'timeout' parameter - REMOVING STEP\n"
                        f"   Description: {step.get('description', 'N/A')}"
                    )
                    removed_count += 1
                    continue
            
            # Validate goto has required "url" parameter
            elif action == "goto":
                url_param = step.get("url")
                if not url_param:
                    logger.warning(
                        f"Step {i+1}: goto missing 'url' parameter - REMOVING STEP\n"
                        f"   Description: {step.get('description', 'N/A')}"
                    )
                    removed_count += 1
                    continue
            
            # Validate assert_text has both selector and value
            elif action == "assert_text":
                selector = step.get("selector")
                value = step.get("value")
                if not value or not value.strip():
                    logger.warning(
                        f"Step {i+1}: assert_text missing 'value' (expected text) - REMOVING STEP\n"
                        f"   Description: {step.get('description', 'N/A')}\n"
                        f"   Selector: {selector}"
                    )
                    removed_count += 1
                    continue
            
            # Step is valid, add to fixed list
            fixed_steps.append(step)
        
        if removed_count > 0:
            logger.warning(f"Removed {removed_count} invalid step(s) from generated test")
            logger.warning(f"   Remaining steps: {len(fixed_steps)}")
        else:
            logger.info(f"VALIDATION COMPLETE - All {len(fixed_steps)} steps are valid")
        
        return fixed_steps
    
    def _inject_palette_scroll_steps(self, steps: list) -> list:
        """
        Automatically inject gojs_scroll_palette steps before gojs_click/gojs_drag
        actions that target palette elements.
        
        This handles virtualized GoJS palettes where elements may not be visible
        until scrolled into view.
        
        IMPORTANT: Only inject for the FIRST click on a palette element, not for:
        - Elements inside expanded groups (these don't need scrolling)
        - Subsequent clicks on the same element
        - Elements that were just double-clicked to expand
        
        Args:
            steps: List of generated test steps
            
        Returns:
            Steps with scroll steps injected before palette element interactions
        """
        result_steps = []
        scroll_injected_count = 0
        elements_scrolled_to = set()  # Track elements we've already scrolled to
        recently_expanded_elements = set()  # Track elements that were double-clicked to expand
        
        for i, step in enumerate(steps):
            action = step.get("action", "")
            description = step.get("description", "").lower()
            
            # Check if this is a gojs_click or gojs_drag targeting a palette element
            if action in ("gojs_click", "gojs_drag"):
                node_identifier = step.get("node_identifier", "")
                source_identifier = step.get("source_identifier", "")
                source_type = step.get("source_type", "")
                click_type = step.get("click_type", "single")
                
                # Determine if this targets a palette element
                is_palette_target = False
                element_to_scroll = ""
                
                # Check description for palette keywords
                palette_keywords = ["palette", "from palette", "in palette"]
                if any(kw in description for kw in palette_keywords):
                    is_palette_target = True
                    element_to_scroll = node_identifier or source_identifier
                
                # For gojs_drag, check if source is from palette
                if action == "gojs_drag" and source_type == "palette":
                    is_palette_target = True
                    element_to_scroll = source_identifier
                
                # Skip common palette elements that are usually visible (like "Palette" header itself)
                skip_elements = ["palette", "fields", ""]
                if element_to_scroll.lower() in skip_elements:
                    is_palette_target = False
                
                # Skip if this element is INSIDE an expanded group (description mentions "inside", "expanded", or "under")
                expanded_keywords = ["inside", "expanded", "under", "within"]
                if any(kw in description for kw in expanded_keywords):
                    is_palette_target = False
                    logger.debug(f"   Skipping scroll for '{element_to_scroll}' - inside expanded group")
                
                # Skip if we already scrolled to this element
                if element_to_scroll.lower() in elements_scrolled_to:
                    is_palette_target = False
                    logger.debug(f"   Skipping scroll for '{element_to_scroll}' - already scrolled")
                
                # Skip if this element was just expanded (double-clicked in previous step)
                if element_to_scroll.lower() in recently_expanded_elements:
                    is_palette_target = False
                    logger.debug(f"   Skipping scroll for '{element_to_scroll}' - recently expanded")
                
                # If targeting palette and we haven't already added a scroll for this element
                if is_palette_target and element_to_scroll:
                    # Check if previous step is already a scroll for this element
                    already_has_scroll = False
                    if result_steps:
                        prev_step = result_steps[-1]
                        if (prev_step.get("action") in ("gojs_scroll_palette", "gojs_scroll_canvas") and 
                            prev_step.get("element_text", "").lower() == element_to_scroll.lower()):
                            already_has_scroll = True
                    
                    if not already_has_scroll:
                        # Inject scroll step before this action
                        scroll_step = {
                            "action": "gojs_scroll_palette",
                            "element_text": element_to_scroll,
                            "direction": "to_element",
                            "description": f"Scroll palette to find {element_to_scroll}"
                        }
                        # Copy test_case_group if present
                        if "test_case_group" in step:
                            scroll_step["test_case_group"] = step["test_case_group"]
                        
                        result_steps.append(scroll_step)
                        scroll_injected_count += 1
                        elements_scrolled_to.add(element_to_scroll.lower())
                        logger.info(f"Injected scroll step before clicking '{element_to_scroll}' in palette")
                
                # Track if this is a double-click (expansion)
                if click_type == "double" or "double" in description or "expand" in description:
                    recently_expanded_elements.add(node_identifier.lower())
            
            result_steps.append(step)
        
        if scroll_injected_count > 0:
            logger.info(f"Injected {scroll_injected_count} palette scroll step(s) automatically")
        
        return result_steps

    def _get_llm_config(self) -> dict:
        """Get LLM configuration from settings."""
        return settings.get_llm_factory_config()

    def _get_ordered_test_steps(self, db: Session, test_run_id: int) -> list:
        """
        Load test steps in the correct execution order.

        Why this is needed:
        - step_number resets for each test_case_group.
        - If we order only by TestStep.step_number, multiple test cases get interleaved:
              TC1 step 1, TC2 step 1, TC3 step 1,
              TC1 step 2, TC2 step 2, TC3 step 2...
        - This method preserves test case grouping:
              TC1 step 1, TC1 step 2, TC1 step 3,
              TC2 step 1, TC2 step 2, TC2 step 3...
        """

        raw_steps = (
            db.query(TestStep)
            .filter(TestStep.test_run_id == test_run_id)
            .order_by(TestStep.id.asc())
            .all()
        )

        if not raw_steps:
            return []

        has_grouped_steps = any(step.test_case_group for step in raw_steps)

        # If no test_case_group exists, support old/imported single-test flows.
        if not has_grouped_steps:
            ordered_steps = sorted(
                raw_steps,
                key=lambda step: (
                    step.step_number or 0,
                    step.id or 0,
                ),
            )
        else:
            # Preserve first-seen test case group order based on DB insertion order.
            group_order = {}

            for step in raw_steps:
                group = step.test_case_group or "__ungrouped__"

                if group not in group_order:
                    group_order[group] = len(group_order)

            ordered_steps = sorted(
                raw_steps,
                key=lambda step: (
                    group_order.get(step.test_case_group or "__ungrouped__", 999999),
                    step.step_number or 0,
                    step.id or 0,
                ),
            )

        logger.info("Execution order for test_run_id=%s:", test_run_id)

        for index, step in enumerate(ordered_steps, start=1):
            logger.info(
                "Exec %s: db_id=%s group=%s step_number=%s action=%s selector=%s",
                index,
                step.id,
                step.test_case_group,
                step.step_number,
                step.action,
                step.selector,
            )

        return ordered_steps

    async def execute_test_run(
        self,
        test_run_id: int,
        db: Session,
        background_tasks: Optional[any] = None
    ) -> None:
        """
        Execute a complete test run.

        Maintains compatibility with old interface.

        Args:
            test_run_id: Test run ID
            db: Database session
            background_tasks: Optional background tasks
        """
        try:
            logger.info(f"Executing test run {test_run_id}")

            # Get test run from database
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if not test_run:
                raise ValueError(f"Test run {test_run_id} not found")

            # Update status and set started_at timestamp
            test_run.status = "running"
            test_run.started_at = datetime.now(UTC)
            db.commit()

            # CRITICAL FIX:
            # Do NOT order only by TestStep.step_number.
            # Since step_number resets per test_case_group, ordering only by step_number
            # causes all step 1s to execute first, then all step 2s, etc.
            db_steps = self._get_ordered_test_steps(db, test_run_id)

            # Generate steps if not already done
            # Only generate if BOTH structured_steps and db_steps are missing.
            if not test_run.structured_steps and len(db_steps) == 0:
                logger.info("No steps found, generating them now...")

                await self.generate_steps_only(test_run_id, db)
                db.refresh(test_run)

                # Reload db_steps after generation using correct grouped ordering.
                db_steps = self._get_ordered_test_steps(db, test_run_id)
            else:
                logger.info(
                    f"Using existing {len(db_steps)} steps from database "
                    f"(imported or edited)"
                )

            # Convert database steps to execution format
            steps_with_ids = []

            for db_step in db_steps:
                step_data = {
                    "id": db_step.id,
                    "action": db_step.action,
                    "description": db_step.description,
                    "selector": db_step.selector,
                    "value": db_step.value,
                    "url": db_step.url,
                    "timeout": db_step.timeout,
                    "expected_result": db_step.expected_result,
                    "test_case_group": db_step.test_case_group,
                    "test_case_type": db_step.test_case_type,
                }

                # Restore extra parameters for special actions like gojs_drag, gojs_click, etc.
                if db_step.extra_params:
                    try:
                        extra = json.loads(db_step.extra_params)
                        step_data.update(extra)
                        logger.debug(
                            f"   Restored extra params for step "
                            f"{db_step.step_number}: {list(extra.keys())}"
                        )
                    except json.JSONDecodeError:
                        logger.warning(
                            f"   Failed to parse extra_params for step "
                            f"{db_step.step_number}"
                        )

                # For wait_for_text, map DB value back to text for execution.
                if db_step.action == "wait_for_text" and db_step.value:
                    step_data["text"] = db_step.value

                steps_with_ids.append(step_data)

            # Execute using new service
            result = await self.service.execute_test(
                test_run_id=test_run_id,
                steps=steps_with_ids,
                framework=test_run.automation_framework or "playwright",
                browser_type=test_run.browser_type or "chromium",
                headless=True,
                db=db,
            )

            # Update test run status and completed_at timestamp
            if result["success"]:
                test_run.status = "completed"
            else:
                test_run.status = "failed"
                test_run.error_message = f"{result['failed_steps']} step(s) failed"

            test_run.completed_at = datetime.now(UTC)
            db.commit()

            # Auto-trigger RCA for failed tests if enabled
            if test_run.status == "failed" and settings.AUTO_RCA_ENABLED:
                if result["failed_steps"] >= settings.AUTO_RCA_MIN_FAILED_STEPS:
                    logger.info(
                        f"Auto-triggering Root Cause Analysis for test run "
                        f"{test_run_id} ({result['failed_steps']} failed steps)"
                    )
                    await self._auto_trigger_rca(test_run_id, db)
                else:
                    logger.info(
                        f"Skipping auto-RCA: only {result['failed_steps']} "
                        f"failed step(s), minimum is "
                        f"{settings.AUTO_RCA_MIN_FAILED_STEPS}"
                    )

            # Auto-create baselines if enabled
            if test_run.auto_create_baselines and test_run.status == "completed":
                logger.info(f"Auto-creating baselines for test run {test_run_id}")
                await self._auto_create_baselines(test_run_id, test_run, db)

            # Send WebSocket status notification
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "status",
                    {"status": test_run.status},
                )
                logger.info(f"Sent status update via WebSocket: {test_run.status}")

            logger.info(
                f"Test run {test_run_id} completed: "
                f"{result['passed_steps']}/{result['total_steps']} passed"
            )

        except Exception as e:
            logger.error(f"Test execution failed: {e}")

            # Update status to failed and set completed_at timestamp
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()

            if test_run:
                test_run.status = "failed"
                test_run.error_message = str(e)
                test_run.completed_at = datetime.now(UTC)
                db.commit()

                # Send WebSocket status notification for failure
                if self.websocket_manager:
                    await self.websocket_manager.send_message(
                        test_run_id,
                        "status",
                        {"status": "failed"},
                    )
                    logger.info("Sent failure status update via WebSocket")

            raise
    
    async def generate_steps_only(self, test_run_id: int, db: Session) -> None:
        """
        Generate test steps without executing them.
        
        Maintains compatibility with old interface.
        
        Args:
            test_run_id: Test run ID
            db: Database session
        """
        try:
            logger.info(f"Generating steps for test run {test_run_id}")
            
            # Send initial progress notification
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "starting",
                        "stage": "initializing",
                        "progress": 0,
                        "message": "Starting test generation..."
                    }
                )
            
            # Get test run from database
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if not test_run:
                raise ValueError(f"Test run {test_run_id} not found")
            
            # If steps already exist, delete them (allow regeneration)
            existing_steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).all()
            if existing_steps:
                logger.info(f"Deleting {len(existing_steps)} existing steps for regeneration")
                for step in existing_steps:
                    db.delete(step)
                db.commit()
            
            # Progress: Starting page scraping
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "scraping_page",
                        "progress": 20,
                        "message": "Analyzing page elements..."
                    }
                )
            
            # Scrape page elements for accurate test generation
            # Use ADAPTIVE SCRAPING: detect form-revealing clicks and re-scrape after them
            page_elements = await self._adaptive_scrape_page_elements(
                test_run.target_url, 
                test_run.natural_language_prompt,
                test_run_id
            )
            
            # CRITICAL: Fail if DOM scraping failed - don't let LLM hallucinate
            if not page_elements or not page_elements.get("elements"):
                error_msg = (
                    f"DOM Scraping Failed for {test_run.target_url}\n\n"
                    f"Cannot generate accurate test steps without page structure.\n\n"
                    f"Possible reasons:\n"
                    f"  • Page failed to load (timeout, network error)\n"
                    f"  • Page requires authentication/login\n"
                    f"  • Anti-bot protection blocking headless browser\n"
                    f"  • Page takes too long to render (>30s)\n\n"
                    f"Please verify the URL is accessible and try again."
                )
                
                logger.error(error_msg)
                
                # Send error notification to user
                if self.websocket_manager:
                    await self.websocket_manager.send_message(
                        test_run_id,
                        "generation_progress",
                        {
                            "status": "failed",
                            "stage": "scraping_failed",
                            "progress": 0,
                            "message": error_msg
                        }
                    )
                
                # Update test run status
                test_run.status = "failed"
                test_run.error_message = error_msg
                db.commit()
                
                raise ValueError(error_msg)
            
            # Log successful scraping
            elements = page_elements.get("elements", {})
            input_count = len(elements.get("inputs", []))
            button_count = len(elements.get("buttons", []))
            logger.info(f"DOM scraping successful: {input_count} inputs, {button_count} buttons found")
            
            # Progress: Starting AI generation
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "generating",
                        "stage": "ai_generation",
                        "progress": 50,
                        "message": f"Generating test steps with AI ({input_count} inputs, {button_count} buttons found)..."
                    }
                )
            
            # Generate steps using new service with actual page elements
            steps = await self.service.generate_test_steps(
                prompt=test_run.natural_language_prompt,
                target_url=test_run.target_url,
                page_elements=page_elements,  # Now passing real DOM elements!
                framework=test_run.automation_framework or "playwright"
            )
            
            # Progress: Storing steps
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "storing",
                        "stage": "storing_steps",
                        "progress": 80,
                        "message": f"Storing {len(steps)} test steps..."
                    }
                )
            
            # Validate and fix steps before saving
            steps = self._validate_and_fix_steps(steps)
            
            # Store in database (old format)
            test_run.structured_steps = steps
            db.commit()
            
            # Create database records for each step
            # Track step numbers per test case group so each test case starts from 1
            group_step_counters = {}
            
            for i, step_data in enumerate(steps):
                action = step_data.get("action")
                test_case_group = step_data.get("test_case_group")
                
                # Determine step number: reset to 1 for each new test case group
                if test_case_group:
                    if test_case_group not in group_step_counters:
                        group_step_counters[test_case_group] = 0
                    group_step_counters[test_case_group] += 1
                    step_number = group_step_counters[test_case_group]
                else:
                    # For steps without a group, use global counter
                    step_number = i + 1
                
                # For wait_for_text, map 'text' parameter to 'value' for database storage
                value = step_data.get("value")
                if action == "wait_for_text" and not value:
                    value = step_data.get("text")  # wait_for_text uses 'text' parameter
                
                # For wait_time, the AI might generate 'duration' instead of 'timeout'
                # Also handle human-readable durations like "5 seconds" or "1 second"
                timeout = step_data.get("timeout")
                if action == "wait_time":
                    # Check for 'duration' parameter (AI might use this instead of 'timeout')
                    if not timeout:
                        timeout = step_data.get("duration")
                    
                    # Handle human-readable format from description (e.g., "Wait 5 seconds")
                    if not timeout and step_data.get("description"):
                        import re
                        desc = step_data.get("description", "").lower()
                        # Match patterns like "wait 5 seconds", "wait for 2 second", "wait 1000ms"
                        match = re.search(r'wait\s*(?:for\s+)?(\d+)\s*(second|seconds|s|ms|millisecond)?', desc)
                        if match:
                            num = int(match.group(1))
                            unit = match.group(2) or 'seconds'
                            if unit in ('ms', 'millisecond'):
                                timeout = num
                            else:  # seconds
                                timeout = num * 1000
                            logger.info(f"   Parsed timeout from description: {timeout}ms")
                    
                    # Default to 1 second if no timeout found
                    if not timeout:
                        timeout = 1000
                        logger.warning(f"   No timeout found for wait_time step, using default 1000ms")
                
                # Collect extra parameters that aren't stored in standard fields
                # These are needed for special actions like gojs_drag, gojs_click, etc.
                standard_fields = {'action', 'description', 'selector', 'value', 'url', 'timeout', 
                                   'text', 'test_case_group', 'test_case_type', 'expected_result', 'duration'}
                extra_params = {k: v for k, v in step_data.items() if k not in standard_fields and v is not None}
                extra_params_json = json.dumps(extra_params) if extra_params else None
                
                db_step = TestStep(
                    test_run_id=test_run_id,
                    step_number=step_number,
                    action=action,
                    description=step_data.get("description"),
                    selector=step_data.get("selector"),
                    value=value,  # Maps 'text' to 'value' for wait_for_text
                    url=step_data.get("url"),  # URL for goto/navigation actions
                    timeout=timeout,  # Timeout for wait actions (handles both 'timeout' and 'duration')
                    status="pending",
                    # Test case grouping information
                    test_case_group=test_case_group,
                    test_case_type=step_data.get("test_case_type"),
                    extra_params=extra_params_json  # Store extra params for gojs_drag etc.
                )
                db.add(db_step)
            
            db.commit()
            
            # Final progress: Complete
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "complete",
                        "stage": "complete",
                        "progress": 100,
                        "message": f"Successfully generated {len(steps)} test steps!"
                    }
                )
            
            logger.info(f"Generated {len(steps)} steps for test run {test_run_id}")
            
        except Exception as e:
            logger.error(f"Step generation failed: {e}")
            
            # Send error notification via WebSocket
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "error",
                        "stage": "error",
                        "progress": 0,
                        "message": f"Generation failed: {str(e)}"
                    }
                )
            raise
    
    async def _scrape_page_elements(self, target_url: str, test_run_id: int = None) -> dict:
        """
        Scrape page elements from target URL with timeout and progress updates.
        
        Args:
            target_url: URL to scrape
            test_run_id: Optional test run ID for progress notifications
            
        Returns:
            Dictionary with page elements
        """
        driver = None
        try:
            logger.info(f"Scraping page elements from: {target_url}")
            
            # Import here to avoid circular dependency
            from src.iqap.infrastructure.automation.playwright import PlaywrightDriver
            import asyncio
            
            # Send progress notification - Browser starting
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "browser_launch",
                        "progress": 25,
                        "message": "Launching browser..."
                    }
                )
            
            # Create temporary driver for scraping with optimized settings
            driver = PlaywrightDriver(headless=True)
            
            # Start browser with timeout
            await asyncio.wait_for(driver.start_browser(), timeout=20.0)  # Increased for Windows/slower systems
            
            # Send progress notification - Navigating
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "navigation",
                        "progress": 35,
                        "message": f"Loading page: {target_url[:50]}..."
                    }
                )
            
            # Navigate to target URL with timeout (increased from 15s to 30s for slow pages)
            result = await asyncio.wait_for(
                driver.execute_action("goto", url=target_url),
                timeout=30.0
            )
            
            if not result.success:
                logger.warning(f"Failed to navigate to {target_url}: {result.message}")
                
                # Send navigation failure notification
                if self.websocket_manager and test_run_id:
                    await self.websocket_manager.send_message(
                        test_run_id,
                        "generation_progress",
                        {
                            "status": "scraping",
                            "stage": "navigation_failed",
                            "progress": 35,
                            "message": f"Failed to load page - will generate generic test steps"
                        }
                    )
                
                return {}
            
            # Send progress notification - Scraping DOM
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "dom_analysis",
                        "progress": 45,
                        "message": "Extracting page elements..."
                    }
                )
            
            # Scrape page elements with timeout (increased from 10s to 15s for complex pages)
            page_elements = await asyncio.wait_for(
                driver.scrape_page_elements(),
                timeout=15.0
            )
            
            # Log what we found
            if page_elements and page_elements.get("elements"):
                elements = page_elements["elements"]
                input_count = len(elements.get("inputs", []))
                button_count = len(elements.get("buttons", []))
                logger.info(f"Successfully scraped page elements: {input_count} inputs, {button_count} buttons")
                
                # Log first few inputs to verify
                if input_count > 0:
                    logger.info(f"   Sample inputs: {[inp.get('selector', 'N/A') for inp in elements.get('inputs', [])[:3]]}")
            else:
                logger.warning(f"Scraping returned empty or malformed data - LLM will have to guess selectors!")
            
            return page_elements
            
        except asyncio.TimeoutError:
            logger.error(f"Timeout while scraping page elements from {target_url}")
            
            # Send timeout notification
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "timeout_warning",
                        "progress": 45,
                        "message": "Page scraping timed out, continuing with generic generation..."
                    }
                )
            
            return {}  # Return empty dict to allow generation without page elements
            
        except Exception as e:
            logger.error(f"Failed to scrape page elements: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {}  # Return empty dict if scraping fails
            
        finally:
            # Always close the browser
            if driver:
                try:
                    await driver.stop_browser()
                except Exception as e:
                    logger.warning(f"Error closing scraping browser: {e}")
    
    async def _adaptive_scrape_page_elements(
        self, 
        target_url: str, 
        user_prompt: str, 
        test_run_id: int = None
    ) -> dict:
        """
        Adaptive DOM scraping that detects form-revealing clicks and re-scrapes.
        
        This solves the "LLM hallucination" problem where login forms are hidden
        until you click "Sign In" or "Login" buttons.
        
        Strategy:
        1. Scrape initial page state
        2. Detect if user instructions mention login/register/sign-in
        3. Execute form-revealing clicks in a real browser
        4. Re-scrape to capture newly visible form fields
        5. Merge all elements and return
        
        Args:
            target_url: URL to scrape
            user_prompt: User's test instructions (to detect form-revealing needs)
            test_run_id: Optional test run ID for progress notifications
            
        Returns:
            Dictionary with comprehensive page elements (initial + revealed)
        """
        driver = None
        try:
            logger.info(f"Starting ADAPTIVE DOM scraping for: {target_url}")
            
            # Import here to avoid circular dependency
            from src.iqap.infrastructure.automation.playwright import PlaywrightDriver
            import asyncio
            
            # Send progress notification
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "browser_launch",
                        "progress": 25,
                        "message": "Launching browser for adaptive scraping..."
                    }
                )
            
            # Create temporary driver for scraping
            driver = PlaywrightDriver(headless=True)
            await asyncio.wait_for(driver.start_browser(), timeout=20.0)  # Increased for Windows/slower systems
            
            # Step 1: Navigate and scrape initial state
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "navigation",
                        "progress": 30,
                        "message": f"Loading page: {target_url[:50]}..."
                    }
                )
            
            result = await asyncio.wait_for(
                driver.execute_action("goto", url=target_url),
                timeout=30.0
            )
            
            if not result.success:
                logger.warning(f"Failed to navigate to {target_url}")
                return {}
            
            # Scrape initial page state
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "initial_scraping",
                        "progress": 40,
                        "message": "Scraping initial page state..."
                    }
                )
            
            initial_elements = await asyncio.wait_for(
                driver.scrape_page_elements(),
                timeout=15.0
            )
            
            if not initial_elements or not initial_elements.get("elements"):
                logger.warning("Initial scraping returned empty data")
                return {}
            
            elements = initial_elements["elements"]
            initial_input_count = len(elements.get("inputs", []))
            logger.info(f"Initial scrape: {initial_input_count} inputs found")
            
            # Step 2: Detect if we need to reveal hidden forms
            needs_form_reveal = self._detect_form_revealing_action(user_prompt)
            
            if not needs_form_reveal:
                logger.info("No form-revealing action detected, using initial scrape only")
                return initial_elements
            
            # Step 3: Reveal hidden forms to get correct selectors
            logger.info(f"Form-revealing action detected: {needs_form_reveal['reason']}")
            logger.info(f"Will click '{needs_form_reveal['reason']}' button to scrape hidden form fields")
            
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "revealing_forms",
                        "progress": 50,
                        "message": f"Revealing '{needs_form_reveal['reason']}' form to capture field selectors..."
                    }
                )
            
            # For multi-step login flows (SAP, Microsoft, Google), enter credentials BEFORE clicking Continue
            if needs_form_reveal.get('is_multi_step'):
                logger.info("Multi-step login detected - entering username before clicking Continue")
                
                # Extract username/email from user prompt
                username_value = self._extract_credential_from_prompt(user_prompt, 'username')
                if username_value:
                    # Find the username field in initial elements
                    username_selector = self._find_username_field(initial_elements)
                    if username_selector:
                        logger.info(f"Entering username '{username_value[:3]}...' into {username_selector}")
                        result = await driver.execute_action("type", selector=username_selector, value=username_value)
                        if result.success:
                            logger.info(f"Username entered successfully")
                            await asyncio.sleep(0.5)  # Brief pause after typing
                        else:
                            logger.warning(f"Failed to enter username: {result.message}")
                    else:
                        logger.warning("Could not find username field for multi-step login")
            
            # Try to find and click the form-revealing button
            clicked_button_selector = await self._try_click_form_revealing_button(
                driver, 
                needs_form_reveal['keywords'],
                initial_elements
            )
            
            if not clicked_button_selector:
                logger.warning("Could not find form-revealing button, using initial scrape")
                logger.warning("This may result in incorrect selectors for hidden form fields!")
                return initial_elements
            
            logger.info(f"Clicked form-revealing button: {clicked_button_selector}")
            
            # Wait for form to appear (dynamic content)
            logger.info("Waiting for dynamic forms to load...")
            await asyncio.sleep(2)  # Give forms time to appear
            
            # Step 4: Re-scrape to capture revealed form fields
            if self.websocket_manager and test_run_id:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "generation_progress",
                    {
                        "status": "scraping",
                        "stage": "revealed_scraping",
                        "progress": 60,
                        "message": "Scraping revealed form fields..."
                    }
                )
            
            revealed_elements = await asyncio.wait_for(
                driver.scrape_page_elements(),
                timeout=15.0
            )
            
            # Step 5: Merge elements and mark which button revealed the forms
            merged_elements = self._merge_page_elements(initial_elements, revealed_elements)
            
            # KEY FIX: Store metadata about which button revealed the forms
            # This will be passed to the LLM so it knows NOT to click it again
            merged_elements["_scraping_metadata"] = {
                "form_revealed_by_clicking": clicked_button_selector,
                "form_reveal_action": needs_form_reveal['reason'],
                "initial_input_count": initial_input_count,
                "revealed_input_count": len(merged_elements.get("elements", {}).get("inputs", []))
            }
            
            # Log the improvement
            final_input_count = len(merged_elements.get("elements", {}).get("inputs", []))
            new_inputs_found = final_input_count - initial_input_count
            
            logger.info(f"ADAPTIVE SCRAPING COMPLETE:")
            logger.info(f"   Initial inputs: {initial_input_count}")
            logger.info(f"   Final inputs: {final_input_count}")
            logger.info(f"   New inputs revealed: {new_inputs_found}")
            logger.info(f"   Form revealed by clicking: {clicked_button_selector}")
            
            if new_inputs_found > 0:
                revealed_inputs = merged_elements["elements"]["inputs"][initial_input_count:]
                logger.info(f"   Revealed input selectors: {[inp.get('selector') for inp in revealed_inputs[:5]]}")
            
            # ============================================================================
            # POST-LOGIN SCRAPING: If user has post-login actions, complete login & rescrape
            # ============================================================================
            if self._has_post_login_actions(user_prompt):
                logger.info("POST-LOGIN SCRAPING: Detected actions after login, completing login flow...")
                
                if self.websocket_manager and test_run_id:
                    await self.websocket_manager.send_message(
                        test_run_id,
                        "generation_progress",
                        {
                            "status": "scraping",
                            "stage": "post_login_scraping",
                            "progress": 70,
                            "message": "Completing login to scrape post-login elements..."
                        }
                    )
                
                post_login_elements = await self._complete_login_and_scrape(
                    driver, 
                    user_prompt, 
                    merged_elements
                )
                
                if post_login_elements:
                    # Merge post-login elements with login page elements
                    final_elements = self._merge_page_elements(merged_elements, post_login_elements)
                    
                    # Add metadata about post-login scraping
                    final_elements["_scraping_metadata"] = merged_elements.get("_scraping_metadata", {})
                    final_elements["_scraping_metadata"]["post_login_scraped"] = True
                    final_elements["_scraping_metadata"]["post_login_url"] = post_login_elements.get("url", "")
                    
                    post_login_buttons = len(post_login_elements.get("elements", {}).get("buttons", []))
                    logger.info(f"POST-LOGIN SCRAPING COMPLETE: Found {post_login_buttons} buttons on application page")
                    
                    return final_elements
                else:
                    logger.warning("Post-login scraping failed, using login page elements only")
            
            return merged_elements
            
            # ============================================================================
            # REMOVED: Automatic form-revealing button clicking (caused duplicate clicks)
            # The code below has been disabled to fix duplicate login button click issue
            # ============================================================================
            # 
            # if not needs_form_reveal:
            #     logger.info("No form-revealing action detected, using initial scrape only")
            #     return initial_elements
            # 
            # # Step 3: Find and click form-revealing buttons
            # logger.info(f"Form-revealing action detected: {needs_form_reveal['reason']}")
            # 
            # if self.websocket_manager and test_run_id:
            #     await self.websocket_manager.send_message(
            #         test_run_id,
            #         "generation_progress",
            #         {
            #             "status": "scraping",
            #             "stage": "revealing_forms",
            #             "progress": 50,
            #             "message": f"Clicking '{needs_form_reveal['reason']}' to reveal hidden forms..."
            #         }
            #     )
            # 
            # # Try to find and click the form-revealing button
            # clicked = await self._try_click_form_revealing_button(
            #     driver, 
            #     needs_form_reveal['keywords'],
            #     initial_elements
            # )
            # 
            # if not clicked:
            #     logger.warning("Could not find form-revealing button, using initial scrape")
            #     return initial_elements
            # 
            # # Wait for form to appear (dynamic content)
            # logger.info("Waiting for dynamic forms to load...")
            # await asyncio.sleep(2)  # Give forms time to appear
            # 
            # # Step 4: Re-scrape to capture revealed form fields
            # if self.websocket_manager and test_run_id:
            #     await self.websocket_manager.send_message(
            #         test_run_id,
            #         "generation_progress",
            #         {
            #             "status": "scraping",
            #             "stage": "revealed_scraping",
            #             "progress": 60,
            #             "message": "Scraping revealed form fields..."
            #         }
            #     )
            # 
            # revealed_elements = await asyncio.wait_for(
            #     driver.scrape_page_elements(),
            #     timeout=15.0
            # )
            # 
            # # Step 5: Merge elements (revealed state has priority for duplicates)
            # merged_elements = self._merge_page_elements(initial_elements, revealed_elements)
            # 
            # # Log the improvement
            # final_input_count = len(merged_elements.get("elements", {}).get("inputs", []))
            # new_inputs_found = final_input_count - initial_input_count
            # 
            # logger.info(f"ADAPTIVE SCRAPING COMPLETE:")
            # logger.info(f"   Initial inputs: {initial_input_count}")
            # logger.info(f"   Final inputs: {final_input_count}")
            # logger.info(f"   New inputs revealed: {new_inputs_found}")
            # 
            # if new_inputs_found > 0:
            #     revealed_inputs = merged_elements["elements"]["inputs"][initial_input_count:]
            #     logger.info(f"   Revealed input selectors: {[inp.get('selector') for inp in revealed_inputs[:3]]}")
            # 
            # return merged_elements
            
        except asyncio.TimeoutError:
            logger.error(f"Timeout during adaptive scraping of {target_url}")
            return {}
            
        except Exception as e:
            logger.error(f"Adaptive scraping failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {}
            
        finally:
            # Always close the browser
            if driver:
                try:
                    await driver.stop_browser()
                except Exception as e:
                    logger.warning(f"Error closing adaptive scraping browser: {e}")
    
    def _detect_form_revealing_action(self, user_prompt: str) -> dict:
        """
        Detect if user instructions mention actions that reveal hidden forms.
        
        Common patterns:
        - "click sign in"
        - "click login"
        - "click register"
        - "open account menu"
        - Multi-step login flows (SAP, Microsoft, Google)
        
        Args:
            user_prompt: User's test instructions
            
        Returns:
            Dict with 'needs_reveal' bool, 'reason' string, and 'keywords' list
        """
        if not user_prompt:
            return None
        
        prompt_lower = user_prompt.lower()
        
        # PRIORITY 1: Multi-step login flows (SAP, Microsoft, Google)
        # MUST be checked FIRST because they also contain "sign in"/"login" keywords
        # Pattern: "enter username/email... click continue/next... enter password"
        has_credential_entry = any(kw in prompt_lower for kw in ['username', 'email', 'user name', 'password'])
        has_continue_step = any(kw in prompt_lower for kw in ['continue', 'next', 'proceed'])
        has_password_step = 'password' in prompt_lower
        
        # Multi-step login: has credentials AND continue/next step
        if has_credential_entry and has_continue_step and has_password_step:
            logger.info(f"Detected MULTI-STEP login flow (username → continue → password)")
            # For multi-step, we need to use 'continue'/'next' as keywords to click AFTER entering username
            return {
                'needs_reveal': True,
                'reason': 'Multi-Step Login (e.g., SAP/Microsoft/Google)',
                'keywords': ['continue', 'next', 'proceed'],
                'is_multi_step': True
            }
        
        # PRIORITY 2: Regular login/signup patterns
        # Patterns that indicate form-revealing actions
        patterns = [
            {
                'keywords': ['sign in', 'signin', 'log in', 'login'],
                'reason': 'Sign In/Login'
            },
            {
                'keywords': ['register', 'sign up', 'signup', 'create account'],
                'reason': 'Register/Sign Up'
            },
            {
                'keywords': ['account', 'profile', 'user menu'],
                'reason': 'Account Menu'
            }
        ]
        
        for pattern in patterns:
            if any(keyword in prompt_lower for keyword in pattern['keywords']):
                logger.info(f"Detected form-revealing action: {pattern['reason']}")
                return {
                    'needs_reveal': True,
                    'reason': pattern['reason'],
                    'keywords': pattern['keywords']
                }
        
        return None
    
    async def _try_click_form_revealing_button(
        self, 
        driver: 'PlaywrightDriver',
        keywords: list,
        page_elements: dict
    ) -> str:
        """
        Try to find and click a form-revealing button.
        
        Args:
            driver: Playwright driver instance
            keywords: Keywords to search for in buttons/links (e.g. ['sign in', 'login'])
            page_elements: Scraped page elements to search through
            
        Returns:
            Selector of clicked button if successful, None otherwise
        """
        try:
            elements = page_elements.get("elements", {})
            
            # Search buttons first
            buttons = elements.get("buttons", [])
            for btn in buttons:
                btn_text = (btn.get("text") or "").lower()
                if any(keyword in btn_text for keyword in keywords):
                    selector = btn.get("selector")
                    if selector:
                        logger.info(f"Found form-revealing button: '{btn_text}' → {selector}")
                        result = await driver.execute_action("click", selector=selector)
                        if result.success:
                            logger.info(f"Successfully clicked: {selector}")
                            return selector  # Return the selector that was clicked
                        else:
                            logger.warning(f"Click failed: {result.message}")
            
            # Search links as fallback
            links = elements.get("links", [])
            for link in links:
                link_text = (link.get("text") or "").lower()
                if any(keyword in link_text for keyword in keywords):
                    selector = link.get("selector")
                    if selector:
                        logger.info(f"Found form-revealing link: '{link_text}' → {selector}")
                        result = await driver.execute_action("click", selector=selector)
                        if result.success:
                            logger.info(f"Successfully clicked: {selector}")
                            return selector  # Return the selector that was clicked
                        else:
                            logger.warning(f"Click failed: {result.message}")
            
            logger.warning(f"No clickable element found matching keywords: {keywords}")
            return None
            
        except Exception as e:
            logger.error(f"Error clicking form-revealing button: {e}")
            return None
    
    def _merge_page_elements(self, initial: dict, revealed: dict) -> dict:
        """
        Merge initial and revealed page elements, prioritizing revealed state.
        
        Args:
            initial: Initial page elements
            revealed: Elements after form reveal
            
        Returns:
            Merged elements dictionary
        """
        if not revealed or not revealed.get("elements"):
            return initial
        
        if not initial or not initial.get("elements"):
            return revealed
        
        # Start with revealed state (has priority)
        merged = {
            "page_name": revealed.get("page_name", initial.get("page_name", "Unknown")),
            "url": revealed.get("url", initial.get("url", "")),
            "elements": {}
        }
        
        # Merge each element type
        for elem_type in ["inputs", "buttons", "links", "selects", "forms", "interactive", "errorContainers"]:
            initial_items = initial.get("elements", {}).get(elem_type, [])
            revealed_items = revealed.get("elements", {}).get(elem_type, [])
            
            # Use revealed items + any unique initial items
            # Track by selector to avoid duplicates
            seen_selectors = set()
            merged_items = []
            
            # Add revealed items first (they're more up-to-date)
            for item in revealed_items:
                selector = item.get("selector")
                if selector and selector not in seen_selectors:
                    merged_items.append(item)
                    seen_selectors.add(selector)
                elif not selector:
                    merged_items.append(item)  # Keep items without selectors
            
            # Add unique initial items
            for item in initial_items:
                selector = item.get("selector")
                if selector and selector not in seen_selectors:
                    merged_items.append(item)
                    seen_selectors.add(selector)
            
            merged["elements"][elem_type] = merged_items
        
        return merged
    
    def _extract_credential_from_prompt(self, user_prompt: str, credential_type: str) -> str:
        """
        Extract username/email/password value from user's natural language prompt.
        
        Args:
            user_prompt: User's test instructions
            credential_type: 'username' or 'password'
            
        Returns:
            Extracted value or None
        """
        if not user_prompt:
            return None
        
        prompt_lower = user_prompt.lower()
        
        if credential_type == 'username':
            # Patterns to match username/email values
            # "enter username as john@example.com" or "username: john@example.com"
            patterns = [
                r'(?:username|user name|email|user id|login name)\s*(?:as|:|\=|is)?\s*["\']?([^\s"\']+@[^\s"\']+)["\']?',  # Email pattern
                r'(?:username|user name|user id|login name)\s*(?:as|:|\=|is)?\s*["\']?([a-zA-Z0-9._-]+)["\']?',  # Username pattern
                r'enter\s+(?:username|email|user)\s+(?:as\s+)?["\']?([^\s"\']+)["\']?',  # "enter username john"
            ]
            
            for pattern in patterns:
                match = re.search(pattern, user_prompt, re.IGNORECASE)
                if match:
                    value = match.group(1)
                    # Clean up the value
                    value = value.strip('"\'.,;:')
                    if value and len(value) > 2:
                        logger.info(f"Extracted username from prompt: {value[:3]}...")
                        return value
        
        elif credential_type == 'password':
            # Patterns to match password values
            patterns = [
                r'(?:password|passwd|pwd)\s*(?:as|:|\=|is)?\s*["\']?([^\s"\']+)["\']?',
                r'enter\s+password\s+(?:as\s+)?["\']?([^\s"\']+)["\']?',
            ]
            
            for pattern in patterns:
                match = re.search(pattern, user_prompt, re.IGNORECASE)
                if match:
                    value = match.group(1)
                    value = value.strip('"\'.,;:')
                    if value and len(value) > 2:
                        logger.info(f"Extracted password from prompt: ***")
                        return value
        
        return None
    
    def _find_username_field(self, page_elements: dict) -> str:
        """
        Find the username/email input field from scraped page elements.
        
        Args:
            page_elements: Scraped page elements
            
        Returns:
            Selector for the username field or None
        """
        elements = page_elements.get("elements", {})
        inputs = elements.get("inputs", [])
        
        # Priority 1: Look for common username/email field identifiers
        username_keywords = ['username', 'user_name', 'user-name', 'email', 'e-mail', 'login', 'j_username', 'userid']
        
        for inp in inputs:
            inp_type = inp.get("type", "").lower()
            inp_id = (inp.get("id") or "").lower()
            inp_name = (inp.get("name") or "").lower()
            inp_placeholder = (inp.get("placeholder") or "").lower()
            selector = inp.get("selector")
            
            # Skip hidden fields
            if inp_type == "hidden":
                continue
            
            # Check if any username keyword matches
            for keyword in username_keywords:
                if keyword in inp_id or keyword in inp_name or keyword in inp_placeholder:
                    logger.info(f"Found username field: {selector}")
                    return selector
        
        # Priority 2: Look for email type input
        for inp in inputs:
            if inp.get("type") == "email":
                selector = inp.get("selector")
                logger.info(f"Found email field: {selector}")
                return selector
        
        # Priority 3: First visible text input
        for inp in inputs:
            inp_type = inp.get("type", "text").lower()
            if inp_type in ["text", "email"] and inp_type != "hidden":
                selector = inp.get("selector")
                logger.info(f"Using first text field as username: {selector}")
                return selector
        
        return None
    
    def _has_post_login_actions(self, user_prompt: str) -> bool:
        """
        Detect if user instructions contain actions AFTER the login flow.
        
        Examples:
        - "login then click Add button" → True (has post-login action)
        - "enter username and password" → False (just login steps)
        - "login and click Node" → True
        
        Args:
            user_prompt: User's test instructions
            
        Returns:
            True if there are post-login actions
        """
        if not user_prompt:
            return False
        
        prompt_lower = user_prompt.lower()
        
        # Login indicators (must be present first)
        login_indicators = [
            'login', 'log in', 'sign in', 'signin',
            'password', 'username', 'credential'
        ]
        
        has_login = any(indicator in prompt_lower for indicator in login_indicators)
        
        if not has_login:
            return False
        
        # Post-login action indicators (actions that come AFTER login)
        post_login_keywords = [
            'add', 'node', 'create', 'new', 'edit', 'delete', 'save',
            'dashboard', 'home', 'menu', 'settings', 'profile',
            'search', 'filter', 'export', 'import', 'upload', 'download',
            'submit', 'navigate to', 'go to', 'open',
            'then click', 'and click', 'after that',
            # Application-specific post-login actions
            'environment', 'modelling', 'modeling', 'select', 'dropdown',
            'click add', 'click the', 'fill', 'enter'
        ]
        
        # Check if any post-login keyword appears after a login indicator
        for login_word in login_indicators:
            if login_word in prompt_lower:
                login_pos = prompt_lower.find(login_word)
                remaining_text = prompt_lower[login_pos:]
                
                for post_keyword in post_login_keywords:
                    if post_keyword in remaining_text:
                        logger.info(f"Detected post-login action: '{post_keyword}' after '{login_word}'")
                        return True
        
        return False
    
    async def _complete_login_and_scrape(
        self, 
        driver: 'PlaywrightDriver', 
        user_prompt: str,
        current_elements: dict
    ) -> dict:
        """
        Complete the login flow and scrape the post-login page.
        
        This method:
        1. Extracts password from user prompt
        2. Enters password into the password field
        3. Clicks the submit button
        4. Waits for login to complete
        5. Scrapes the post-login page
        
        Args:
            driver: Playwright driver instance
            user_prompt: User's test instructions
            current_elements: Currently scraped elements (with password field visible)
            
        Returns:
            Dict with post-login page elements or None if login failed
        """
        try:
            import asyncio
            
            logger.info("Starting post-login scraping - completing login flow...")
            
            # Step 1: Find and fill password field
            password_value = self._extract_credential_from_prompt(user_prompt, 'password')
            if not password_value:
                logger.warning("Could not extract password from prompt for post-login scraping")
                return None
            
            # Find password field
            password_selector = self._find_password_field(current_elements)
            if not password_selector:
                logger.warning("Could not find password field for post-login scraping")
                return None
            
            # Enter password
            logger.info(f"Entering password into {password_selector}")
            result = await driver.execute_action("type", selector=password_selector, value=password_value)
            if not result.success:
                logger.warning(f"Failed to enter password: {result.message}")
                return None
            
            await asyncio.sleep(0.5)
            
            # Step 2: Find and click submit button
            submit_selector = self._find_submit_button(current_elements)
            if not submit_selector:
                logger.warning("Could not find submit button for post-login scraping")
                return None
            
            # Click submit
            logger.info(f"Clicking submit button: {submit_selector}")
            result = await driver.execute_action("click", selector=submit_selector)
            if not result.success:
                logger.warning(f"Failed to click submit: {result.message}")
                return None
            
            # Step 3: Wait for login to complete (page navigation)
            logger.info("Waiting for login to complete...")
            await asyncio.sleep(5)  # Give time for authentication and redirect
            
            # Additional wait for SPA apps that load dynamically
            try:
                await asyncio.sleep(3)  # Extra time for dynamic content
            except Exception:
                pass
            
            # Step 4: Scrape the post-login page
            logger.info("Scraping post-login page elements...")
            post_login_elements = await asyncio.wait_for(
                driver.scrape_page_elements(),
                timeout=15.0
            )
            
            if post_login_elements:
                post_login_url = post_login_elements.get("url", "")
                buttons_count = len(post_login_elements.get("elements", {}).get("buttons", []))
                logger.info(f"Post-login scraping complete!")
                logger.info(f"   URL: {post_login_url}")
                logger.info(f"   Buttons found: {buttons_count}")
                
                # Log some button details for debugging
                buttons = post_login_elements.get("elements", {}).get("buttons", [])
                for btn in buttons[:5]:  # First 5 buttons
                    logger.info(f"   - Button: {btn.get('title') or btn.get('text', 'N/A')[:20]} → {btn.get('selector')}")
                
                # ============================================================================
                # DIALOG SCRAPING: If user wants to open a dialog, do it and scrape
                # ============================================================================
                dialog_config = self._detect_dialog_actions(user_prompt)
                if dialog_config:
                    logger.info(f"DIALOG SCRAPING: Opening {dialog_config.get('name', 'dialog')}...")
                    
                    dialog_elements = await self._open_dialog_and_scrape(driver, dialog_config)
                    
                    if dialog_elements:
                        # Merge dialog elements with post-login elements
                        merged = self._merge_page_elements(post_login_elements, dialog_elements)
                        merged["_scraping_metadata"] = post_login_elements.get("_scraping_metadata", {})
                        merged["_scraping_metadata"]["dialog_scraped"] = True
                        merged["_scraping_metadata"]["dialog_name"] = dialog_config.get('name', '')
                        
                        # Log dialog inputs (the key elements we need!)
                        dialog_inputs = dialog_elements.get("elements", {}).get("inputs", [])
                        logger.info(f"DIALOG SCRAPING COMPLETE: Found {len(dialog_inputs)} input fields in dialog")
                        for inp in dialog_inputs:
                            logger.info(f"   Dialog input: name='{inp.get('name', 'N/A')}' → {inp.get('selector', 'N/A')}")
                        
                        return merged
                    else:
                        logger.warning("Dialog scraping failed, using post-login elements only")
                
                return post_login_elements
            else:
                logger.warning("Post-login scraping returned empty results")
                return None
            
        except asyncio.TimeoutError:
            logger.error("Timeout during post-login scraping")
            return None
        except Exception as e:
            logger.error(f"Error during post-login scraping: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None
    
    def _detect_dialog_actions(self, user_prompt: str) -> dict:
        """
        Detect if user instructions require opening a dialog/popup.
        
        Examples:
        - "click Add and then Environment" → opens Environment dialog
        - "add new environment" → opens Environment dialog
        - "create a node" → opens Node dialog
        
        Returns:
            Dict with dialog info or None if no dialog detected
        """
        if not user_prompt:
            return None
        
        prompt_lower = user_prompt.lower()
        
        # Dialog patterns: trigger button + menu item
        dialog_patterns = [
            {
                'trigger_button': '[title="Add"]',
                'menu_item': '[data-test-id="create-env-option"]',
                'menu_text': 'environment',
                'dialog_selector': '[data-test-id="create-env-dialog"]',
                'keywords': ['add environment', 'new environment', 'create environment', 
                            'environment id', 'add.*environment', 'click add.*environment'],
                'name': 'Add Environment Dialog'
            },
            {
                'trigger_button': '[title="Add"]',
                'menu_item': '[data-test-id="create-node-option"]',
                'menu_text': 'node',
                'dialog_selector': '[data-test-id="create-node-dialog"]',
                'keywords': ['add node', 'new node', 'create node'],
                'name': 'Add Node Dialog'
            }
        ]
        
        for pattern in dialog_patterns:
            for keyword in pattern['keywords']:
                import re
                if re.search(keyword, prompt_lower):
                    logger.info(f"Detected dialog action: {pattern['name']} (keyword: '{keyword}')")
                    return pattern
        
        return None
    
    async def _open_dialog_and_scrape(
        self, 
        driver: 'PlaywrightDriver', 
        dialog_config: dict
    ) -> dict:
        """
        Open a dialog by clicking trigger buttons and scrape its elements.
        
        Args:
            driver: Playwright driver instance
            dialog_config: Config with trigger_button, menu_item, dialog_selector
            
        Returns:
            Dict with dialog elements or None
        """
        try:
            import asyncio
            
            logger.info(f"Opening dialog: {dialog_config.get('name', 'Unknown')}")
            
            # Step 1: Click the trigger button (e.g., [title="Add"])
            trigger_selector = dialog_config['trigger_button']
            logger.info(f"Clicking trigger button: {trigger_selector}")
            
            result = await driver.execute_action("click", selector=trigger_selector)
            if not result.success:
                logger.warning(f"Failed to click trigger button: {result.message}")
                return None
            
            await asyncio.sleep(0.5)  # Wait for menu to appear
            
            # Step 2: Click the menu item (e.g., [data-test-id="create-env-option"])
            menu_selector = dialog_config['menu_item']
            logger.info(f"Clicking menu item: {menu_selector}")
            
            result = await driver.execute_action("click", selector=menu_selector)
            if not result.success:
                # Try fallback with text selector
                menu_text = dialog_config.get('menu_text', '')
                fallback_selector = f'text="{menu_text.title()}"'
                logger.info(f"Trying fallback selector: {fallback_selector}")
                result = await driver.execute_action("click", selector=fallback_selector)
                if not result.success:
                    logger.warning(f"Failed to click menu item: {result.message}")
                    return None
            
            await asyncio.sleep(1)  # Wait for dialog to appear
            
            # Step 3: Wait for dialog to be visible
            dialog_selector = dialog_config.get('dialog_selector', '[role="dialog"]')
            logger.info(f"Waiting for dialog: {dialog_selector}")
            
            try:
                await asyncio.wait_for(
                    driver.execute_action("wait", selector=dialog_selector, timeout=5000),
                    timeout=10.0
                )
            except asyncio.TimeoutError:
                logger.warning("Dialog didn't appear in time")
            
            await asyncio.sleep(0.5)
            
            # Step 4: Scrape the page with dialog visible
            logger.info("Scraping dialog elements...")
            dialog_elements = await asyncio.wait_for(
                driver.scrape_page_elements(),
                timeout=15.0
            )
            
            if dialog_elements:
                inputs = dialog_elements.get("elements", {}).get("inputs", [])
                buttons = dialog_elements.get("elements", {}).get("buttons", [])
                logger.info(f"Dialog scraping complete!")
                logger.info(f"   Inputs found: {len(inputs)}")
                logger.info(f"   Buttons found: {len(buttons)}")
                
                # Log input details for debugging
                for inp in inputs[:5]:
                    inp_name = inp.get('name', 'N/A')
                    inp_selector = inp.get('selector', 'N/A')
                    logger.info(f"   Input: name='{inp_name}' → {inp_selector}")
                
                return dialog_elements
            
            return None
            
        except Exception as e:
            logger.error(f"Error opening dialog: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None
    
    def _find_password_field(self, page_elements: dict) -> str:
        """Find password input field from scraped elements."""
        elements = page_elements.get("elements", {})
        inputs = elements.get("inputs", [])
        
        for inp in inputs:
            inp_type = inp.get("type", "").lower()
            inp_id = (inp.get("id") or "").lower()
            inp_name = (inp.get("name") or "").lower()
            selector = inp.get("selector")
            
            # Look for password type or password-related keywords
            if inp_type == "password":
                logger.info(f"Found password field: {selector}")
                return selector
            
            if "password" in inp_id or "password" in inp_name or "passwd" in inp_id:
                logger.info(f"Found password field by name: {selector}")
                return selector
        
        return None
    
    def _find_submit_button(self, page_elements: dict) -> str:
        """Find login/submit button from scraped elements."""
        elements = page_elements.get("elements", {})
        buttons = elements.get("buttons", [])
        
        # Keywords for login/submit buttons
        submit_keywords = [
            'submit', 'login', 'log in', 'sign in', 'signin', 'continue',
            'logonformsubmit', 'loginbutton', 'submitbutton'
        ]
        
        for btn in buttons:
            btn_text = (btn.get("text") or "").lower()
            btn_id = (btn.get("id") or "").lower()
            btn_type = (btn.get("type") or "").lower()
            selector = btn.get("selector")
            
            # Check button type
            if btn_type == "submit":
                logger.info(f"Found submit button: {selector}")
                return selector
            
            # Check keywords in text or id
            for keyword in submit_keywords:
                if keyword in btn_text or keyword in btn_id:
                    logger.info(f"Found submit button by keyword '{keyword}': {selector}")
                    return selector
        
        return None
    
    # async def execute_test_run(
    #     self,
    #     test_run_id: int,
    #     db: Session,
    #     background_tasks: Optional[any] = None
    # ) -> None:
    #     """
    #     Execute a complete test run.
        
    #     Maintains compatibility with old interface.
        
    #     Args:
    #         test_run_id: Test run ID
    #         db: Database session
    #         background_tasks: Optional background tasks
    #     """
    #     try:
    #         logger.info(f"Executing test run {test_run_id}")
            
    #         # Get test run from database
    #         test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
    #         if not test_run:
    #             raise ValueError(f"Test run {test_run_id} not found")
            
    #         # Update status and set started_at timestamp
    #         test_run.status = "running"
    #         test_run.started_at = datetime.now(UTC)
    #         db.commit()
            
    #         # Check if steps exist in database (for imported or edited tests)
    #         db_steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
            
    #         # Generate steps if not already done (only if BOTH structured_steps and db_steps are missing)
    #         if not test_run.structured_steps and len(db_steps) == 0:
    #             logger.info(f"No steps found, generating them now...")
    #             await self.generate_steps_only(test_run_id, db)
    #             db.refresh(test_run)
    #             # Reload db_steps after generation
    #             db_steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
    #         else:
    #             logger.info(f"Using existing {len(db_steps)} steps from database (imported or edited)")
            
    #         # Convert database steps to execution format (use edited descriptions!)
    #         steps_with_ids = []
    #         for db_step in db_steps:
    #             step_data = {
    #                 'id': db_step.id,
    #                 'action': db_step.action,
    #                 'description': db_step.description,  # Use edited description
    #                 'selector': db_step.selector,
    #                 'value': db_step.value,
    #                 'url': db_step.url,  # URL for goto/navigation actions
    #                 'timeout': db_step.timeout,  # Timeout for wait actions
    #                 'expected_result': db_step.expected_result,
    #                 'test_case_group': db_step.test_case_group,
    #                 'test_case_type': db_step.test_case_type,
    #             }
                
    #             # Restore extra parameters (for gojs_drag, gojs_click, etc.)
    #             if db_step.extra_params:
    #                 try:
    #                     extra = json.loads(db_step.extra_params)
    #                     step_data.update(extra)
    #                     logger.debug(f"   Restored extra params for step {db_step.step_number}: {list(extra.keys())}")
    #                 except json.JSONDecodeError:
    #                     logger.warning(f"   Failed to parse extra_params for step {db_step.step_number}")
                
    #             # For wait_for_text, map 'value' back to 'text' for execution
    #             if db_step.action == "wait_for_text" and db_step.value:
    #                 step_data['text'] = db_step.value  # Map value → text for wait_for_text
                
    #             steps_with_ids.append(step_data)
            
    #         # Execute using new service
    #         result = await self.service.execute_test(
    #             test_run_id=test_run_id,
    #             steps=steps_with_ids,
    #             framework=test_run.automation_framework or "playwright",
    #             browser_type=test_run.browser_type or "chromium",
    #             headless=True,  # Run in headless mode with screenshot capture
    #             db=db  # Pass database session for execution logging
    #         )
            
    #         # Update test run status and completed_at timestamp
    #         if result["success"]:
    #             test_run.status = "completed"
    #         else:
    #             test_run.status = "failed"
    #             test_run.error_message = f"{result['failed_steps']} step(s) failed"
            
    #         test_run.completed_at = datetime.now(UTC)
    #         db.commit()
            
    #         # Auto-trigger RCA for failed tests if enabled
    #         if test_run.status == "failed" and settings.AUTO_RCA_ENABLED:
    #             if result['failed_steps'] >= settings.AUTO_RCA_MIN_FAILED_STEPS:
    #                 logger.info(f"Auto-triggering Root Cause Analysis for test run {test_run_id} ({result['failed_steps']} failed steps)")
    #                 await self._auto_trigger_rca(test_run_id, db)
    #             else:
    #                 logger.info(f"Skipping auto-RCA: only {result['failed_steps']} failed step(s), minimum is {settings.AUTO_RCA_MIN_FAILED_STEPS}")
            
    #         # Auto-create baselines if enabled
    #         if test_run.auto_create_baselines and test_run.status == "completed":
    #             logger.info(f"Auto-creating baselines for test run {test_run_id}")
    #             await self._auto_create_baselines(test_run_id, test_run, db)
            
    #         # Send WebSocket status notification
    #         if self.websocket_manager:
    #             await self.websocket_manager.send_message(
    #                 test_run_id,
    #                 "status",
    #                 {"status": test_run.status}
    #             )
    #             logger.info(f"Sent status update via WebSocket: {test_run.status}")
            
    #         logger.info(f"Test run {test_run_id} completed: {result['passed_steps']}/{result['total_steps']} passed")
            
    #     except Exception as e:
    #         logger.error(f"Test execution failed: {e}")
            
    #         # Update status to failed and set completed_at timestamp
    #         test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
    #         if test_run:
    #             test_run.status = "failed"
    #             test_run.error_message = str(e)
    #             test_run.completed_at = datetime.now(UTC)
    #             db.commit()
                
    #             # Send WebSocket status notification for failure
    #             if self.websocket_manager:
    #                 await self.websocket_manager.send_message(
    #                     test_run_id,
    #                     "status",
    #                     {"status": "failed"}
    #                 )
    #                 logger.info(f"Sent failure status update via WebSocket")
            
    #         raise
    async def execute_test_run(self,test_run_id: int,db: Session,background_tasks: Optional[any] = None) -> None:
        """
    Execute a complete test run.

    Maintains compatibility with old interface.

    Args:
        test_run_id: Test run ID
        db: Database session
        background_tasks: Optional background tasks
        """
        try:
            logger.info(f"Executing test run {test_run_id}")

        # Get test run from database
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if not test_run:
                raise ValueError(f"Test run {test_run_id} not found")

        # Update status and set started_at timestamp
            test_run.status = "running"
            test_run.started_at = datetime.now(UTC)
            db.commit()

        # CRITICAL FIX:
        # Do NOT order only by TestStep.step_number.
        # Since step_number resets per test_case_group, ordering only by step_number
        # causes all step 1s to execute first, then all step 2s, etc.
            db_steps = self._get_ordered_test_steps(db, test_run_id)

        # Generate steps if not already done
        # Only generate if BOTH structured_steps and db_steps are missing.
            if not test_run.structured_steps and len(db_steps) == 0:
                logger.info("No steps found, generating them now...")

                await self.generate_steps_only(test_run_id, db)
                db.refresh(test_run)

            # Reload db_steps after generation using correct grouped ordering.
                db_steps = self._get_ordered_test_steps(db, test_run_id)
            else:
                logger.info(f"Using existing {len(db_steps)} steps from database (imported or edited)")

        # Convert database steps to execution format
            steps_with_ids = []

            for db_step in db_steps:
                step_data = {
                    "id": db_step.id,
                    "action": db_step.action,
                    "description": db_step.description,
                    "selector": db_step.selector,
                    "value": db_step.value,
                    "url": db_step.url,
                    "timeout": db_step.timeout,
                    "expected_result": db_step.expected_result,
                    "test_case_group": db_step.test_case_group,
                    "test_case_type": db_step.test_case_type,
                }

            # Restore extra parameters for special actions like gojs_drag, gojs_click, etc.
                if db_step.extra_params:
                    try:
                        extra = json.loads(db_step.extra_params)
                        step_data.update(extra)
                        logger.debug(
                            f"   Restored extra params for step {db_step.step_number}: {list(extra.keys())}"
                        )
                    except json.JSONDecodeError:
                        logger.warning(
                            f"   Failed to parse extra_params for step {db_step.step_number}"
                        )

            # For wait_for_text, map DB value back to text for execution.
                if db_step.action == "wait_for_text" and db_step.value:
                    step_data["text"] = db_step.value

                steps_with_ids.append(step_data)

        # Execute using new service
            result = await self.service.execute_test(
                test_run_id=test_run_id,
                steps=steps_with_ids,
                framework=test_run.automation_framework or "playwright",
                browser_type=test_run.browser_type or "chromium",
                headless=True,
                db=db,
            )

        # Update test run status and completed_at timestamp
            if result["success"]:
                test_run.status = "completed"
            else:
                test_run.status = "failed"
                test_run.error_message = f"{result['failed_steps']} step(s) failed"

            test_run.completed_at = datetime.now(UTC)
            db.commit()

        # Auto-trigger RCA for failed tests if enabled
            if test_run.status == "failed" and settings.AUTO_RCA_ENABLED:
                if result["failed_steps"] >= settings.AUTO_RCA_MIN_FAILED_STEPS:
                    logger.info(
                        f"Auto-triggering Root Cause Analysis for test run {test_run_id} "
                        f"({result['failed_steps']} failed steps)"
                    )
                    await self._auto_trigger_rca(test_run_id, db)
                else:
                    logger.info(
                        f"Skipping auto-RCA: only {result['failed_steps']} failed step(s), "
                        f"minimum is {settings.AUTO_RCA_MIN_FAILED_STEPS}"
                    )

        # Auto-create baselines if enabled
            if test_run.auto_create_baselines and test_run.status == "completed":
                logger.info(f"Auto-creating baselines for test run {test_run_id}")
                await self._auto_create_baselines(test_run_id, test_run, db)

        # Send WebSocket status notification
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "status",
                    {"status": test_run.status},
                )
                logger.info(f"Sent status update via WebSocket: {test_run.status}")

            logger.info(
                f"Test run {test_run_id} completed: "
                f"{result['passed_steps']}/{result['total_steps']} passed"
            )

        except Exception as e:
            logger.error(f"Test execution failed: {e}")

            # Update status to failed and set completed_at timestamp
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()

            if test_run:
                test_run.status = "failed"
                test_run.error_message = str(e)
                test_run.completed_at = datetime.now(UTC)
                db.commit()

            # Send WebSocket status notification for failure
                if self.websocket_manager:
                    await self.websocket_manager.send_message(
                        test_run_id,
                        "status",
                        {"status": "failed"},
                    )
                    logger.info("Sent failure status update via WebSocket")

            raise
    
    def is_test_running(self, test_run_id: int) -> bool:
        """
        Check if test is currently running.
        
        Args:
            test_run_id: Test run ID
            
        Returns:
            True if running, False otherwise
        """
        return self.service.is_test_running(test_run_id)
    
    def cancel_test(self, test_run_id: int) -> bool:
        """
        Cancel running test.
        
        Args:
            test_run_id: Test run ID
            
        Returns:
            True if cancelled, False if not running
        """
        return self.service.cancel_test(test_run_id)
    
    async def cancel_test_run(self, test_run_id: int) -> bool:
        """
        Cancel running test (async version for API endpoint).
        
        Args:
            test_run_id: Test run ID
            
        Returns:
            True if cancelled, False if not running
        """
        logger.info(f"Cancelling test run {test_run_id}")
        return self.service.cancel_test(test_run_id)
#-----------------------------------------------------------------------------------------------------------
#-----------------------------------------------------------------------------------------------------------
#-----------------------------------------------------------------------------------------------------------    
    async def _auto_create_baselines(self, test_run_id: int, test_run: TestRun, db: Session) -> None:
        """
        Automatically create baselines from all screenshots in a test run.
        
        Args:
            test_run_id: Test run ID
            test_run: TestRun object
            db: Database session
        """
        try:
            from app.models.models import Screenshot, VisualBaseline
            from datetime import datetime
            from urllib.parse import urlparse
            
            # Get all screenshots from the test run
            screenshots = db.query(Screenshot).filter(Screenshot.test_run_id == test_run_id).all()
            
            if not screenshots:
                logger.warning(f"No screenshots found for test run {test_run_id}, skipping baseline creation")
                return
            
            created_baselines = []
            baseline_prefix = test_run.baseline_name_prefix or f"test_{test_run_id}"
            
            # Extract domain from URL for target_domain field
            try:
                parsed_url = urlparse(test_run.target_url)
                target_domain = parsed_url.netloc or test_run.target_url
            except Exception as e:
                logger.warning(f"Failed to parse URL, using full URL as domain: {e}")
                target_domain = test_run.target_url
            
            logger.info(f"Creating baselines from {len(screenshots)} screenshots...")
            
            # Import visual regression service for hash generation
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
            from iqap.infrastructure.imaging import VisualRegressionService
            
            vr_service = VisualRegressionService()
            
            for i, screenshot in enumerate(screenshots):
                if screenshot.base64_data:
                    # Get the test step to extract action and selector
                    test_step = None
                    if screenshot.test_step_id:
                        test_step = db.query(TestStep).filter(TestStep.id == screenshot.test_step_id).first()
                    
                    # Use test step description/action instead of just step number
                    step_identifier = self._get_step_identifier(screenshot, i+1, db)
                    baseline_name = f"{baseline_prefix}_{step_identifier}"
                    
                    # Extract action and selector from test step for semantic matching
                    step_action = test_step.action if test_step else None
                    step_selector = test_step.selector if test_step else None
                    
                    # Convert screenshot data to raw bytes for baseline storage
                    # Screenshots are stored as base64 UTF-8 bytes, need to decode to raw image bytes
                    try:
                        import base64
                        if isinstance(screenshot.base64_data, bytes):
                            # Decode UTF-8 bytes to base64 string, then decode base64 to raw bytes
                            base64_string = screenshot.base64_data.decode('utf-8')
                            raw_screenshot_bytes = base64.b64decode(base64_string)
                        else:
                            # It's already a string, just decode base64 to raw bytes
                            raw_screenshot_bytes = base64.b64decode(screenshot.base64_data)
                        
                        # Generate hash for the raw image bytes
                        screenshot_hash = vr_service.generate_image_hash(raw_screenshot_bytes)
                        
                    except Exception as decode_error:
                        logger.error(f"Failed to decode screenshot {screenshot.id}: {decode_error}")
                        continue  # Skip this screenshot
                    
                    # Get the actual URL where this screenshot was captured
                    url_for_baseline = screenshot.current_url if screenshot.current_url else test_run.target_url
                    
                    # CRITICAL FIX: Store action and selector for semantic matching
                    # This enables matching by URL + ACTION + SELECTOR instead of just URL
                    # Creates baseline record in database with raw image bytes
                    baseline = VisualBaseline(
                        baseline_name=baseline_name,
                        url_pattern=url_for_baseline,
                        target_domain=target_domain,
                        action=step_action,  # NEW: Store action for matching
                        selector=step_selector,  # Store selector for matching
                        baseline_screenshot=raw_screenshot_bytes,  # Store raw image bytes
                        screenshot_hash=screenshot_hash,
                        viewport_width=screenshot.width or 1280,
                        viewport_height=screenshot.height or 720,
                        test_suite_id=None,
                        is_active=True,
                        created_at=datetime.now(UTC),
                        created_by="auto_create"
                    )
                    
                    db.add(baseline)
                    created_baselines.append(f"{baseline_name} ({step_action or 'N/A'})")
                    logger.info(f"  Creating baseline: {baseline_name} [action={step_action}, selector={step_selector}]")
            
            db.commit()
            
            logger.info(f"Created {len(created_baselines)} baselines: {', '.join(created_baselines)}")
            
            # Send WebSocket notification about baseline creation
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "info",
                    f"Created {len(created_baselines)} visual baselines",
                    db=db
                )
            
        except Exception as e:
            logger.error(f"Failed to auto-create baselines: {e}")
            # Don't fail the entire test run if baseline creation fails
            # Just log the error and continue
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "warning",
                    f"Failed to auto-create baselines: {str(e)}",
                    db=db
                )
    
    def _get_step_identifier(self, screenshot, step_number: int, db: Session) -> str:
        """
        Get a meaningful step identifier from the test step.
        
        Uses step description/action if available, otherwise falls back to step number.
        Converts to a URL-safe format (lowercase, underscores).
        
        Args:
            screenshot: Screenshot object
            step_number: Fallback step number
            db: Database session
            
        Returns:
            Step identifier string (e.g., "navigate_to_login", "enter_username", or "step_1")
        """
        try:
            from app.models.models import TestStep
            
            # Try to get the test step associated with this screenshot
            if screenshot.test_step_id:
                test_step = db.query(TestStep).filter(TestStep.id == screenshot.test_step_id).first()
                if test_step:
                    # Try to use description first (most descriptive)
                    if test_step.description:
                        identifier = test_step.description
                    # Fall back to action + selector
                    elif test_step.action and test_step.selector:
                        identifier = f"{test_step.action}_{test_step.selector}"
                    # Fall back to just action
                    elif test_step.action:
                        identifier = test_step.action
                    else:
                        identifier = f"step_{step_number}"
                    
                    # Clean up the identifier: make it URL-safe
                    # Remove special characters, convert to lowercase, replace spaces with underscores
                    import re
                    identifier = identifier.lower()
                    identifier = re.sub(r'[^\w\s-]', '', identifier)  # Remove special chars
                    identifier = re.sub(r'[-\s]+', '_', identifier)  # Replace spaces/hyphens with underscores
                    identifier = identifier[:50]  # Limit length
                    identifier = identifier.strip('_')  # Remove leading/trailing underscores
                    
                    return identifier if identifier else f"step_{step_number}"
        except Exception as e:
            logger.warning(f"Failed to get step identifier: {e}")
        
        # Fallback to step number
        return f"step_{step_number}"
    
    async def _auto_trigger_rca(self, test_run_id: int, db: Session) -> None:
        """
        Automatically trigger Root Cause Analysis for a failed test run.
        
        This method:
        - Checks if RCA is already in progress to prevent duplicates
        - Triggers RCA in the background to avoid blocking test completion
        - Logs the RCA trigger for visibility
        
        Args:
            test_run_id: Test run ID that failed
            db: Database session
        """
        try:
            from app.services.root_cause_analysis_service import RootCauseAnalysisService
            from app.models.models import RootCauseAnalysis
            
            # Check if RCA already exists and is in progress
            existing_rca = db.query(RootCauseAnalysis).filter(
                RootCauseAnalysis.test_run_id == test_run_id,
                RootCauseAnalysis.status.in_(["pending", "analyzing"])
            ).first()
            
            if existing_rca:
                logger.info(f"RCA already in progress for test run {test_run_id} (RCA ID: {existing_rca.id})")
                return
            
            # Check if RCA already completed (avoid re-running on retries)
            completed_rca = db.query(RootCauseAnalysis).filter(
                RootCauseAnalysis.test_run_id == test_run_id,
                RootCauseAnalysis.status == "completed"
            ).first()
            
            if completed_rca:
                logger.info(f"RCA already completed for test run {test_run_id} (RCA ID: {completed_rca.id})")
                return
            
            # Initialize RCA service and trigger analysis
            rca_service = RootCauseAnalysisService()
            rca_id = await rca_service.trigger_analysis(
                db=db,
                test_run_id=test_run_id,
                test_step_id=None,  # Analyze all failed steps
                trigger_reason="automatic_trigger_on_failure",
                automation_service=self
            )
            
            logger.info(f"Auto-triggered RCA for test run {test_run_id} (RCA ID: {rca_id})")
            
            # Send WebSocket notification to frontend
            if self.websocket_manager:
                await self.websocket_manager.send_message(
                    test_run_id,
                    "rca_auto_triggered",
                    {
                        "rca_id": rca_id,
                        "message": "Root Cause Analysis automatically started",
                        "status": "pending"
                    }
                )
                logger.info(f"Sent auto-RCA notification via WebSocket")
            
        except Exception as e:
            # Don't fail the test run if auto-RCA fails
            # Just log the error and continue
            logger.error(f"Failed to auto-trigger RCA for test run {test_run_id}: {e}")
            import traceback
            logger.error(traceback.format_exc())
            
            # Notify user via WebSocket
            if self.websocket_manager:
                try:
                    await self.websocket_manager.send_log(
                        test_run_id,
                        "warning",
                        f"Could not auto-start Root Cause Analysis: {str(e)}",
                        db=db
                    )
                except Exception as ws_error:
                    logger.error(f"Failed to send WebSocket notification: {ws_error}")

