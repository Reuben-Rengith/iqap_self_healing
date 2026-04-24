"""
AI-Driven Root Cause Analysis Service

This service provides comprehensive root cause analysis for test failures by:
1. Automatically collecting evidence (screenshots, videos, logs, network traffic)
2. Using AI to analyze all evidence and identify root causes
3. Generating actionable insights and recommendations
4. Providing real-time updates via WebSocket
"""

import os
import json
import asyncio
import logging
from datetime import datetime, timedelta, UTC
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
import base64
import mimetypes

from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.models import (
    RootCauseAnalysis, RCAEvidence, RCAInsight, 
    TestRun, TestStep, Screenshot
)
from app.services.websocket_manager import WebSocketManager

# Import new LLM infrastructure
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
from iqap.infrastructure.ai import LLMProviderFactory
from app.core.config import settings

def get_llm_provider():
    """Get LLM provider using new infrastructure"""
    provider = settings.LLM_PROVIDER.lower()
    
    llm_config = {
        "provider": provider,
    }
    
    # Provider-specific API keys and models
    if provider == "groq":
        llm_config["api_key"] = settings.GROQ_API_KEY
        llm_config["model"] = settings.GROQ_MODEL
    elif provider == "openai":
        llm_config["api_key"] = settings.OPENAI_API_KEY
        llm_config["model"] = settings.OPENAI_MODEL
    elif provider == "claude":
        llm_config["api_key"] = settings.CLAUDE_API_KEY
        llm_config["model"] = settings.CLAUDE_MODEL
    elif provider == "gemini":
        llm_config["api_key"] = settings.GEMINI_API_KEY
        llm_config["model"] = settings.GEMINI_MODEL
    
    # Add SSL/proxy configuration (for corporate networks)
    if settings.HTTP_PROXY:
        llm_config["http_proxy"] = settings.HTTP_PROXY
    if settings.HTTPS_PROXY:
        llm_config["https_proxy"] = settings.HTTPS_PROXY
    if settings.NO_PROXY:
        llm_config["no_proxy"] = settings.NO_PROXY
    if settings.SSL_CERT_FILE:
        llm_config["ssl_cert_file"] = settings.SSL_CERT_FILE
    
    # Handle SSL verification (convert string "true"/"false" to boolean)
    ssl_verify_str = settings.SSL_VERIFY.lower()
    llm_config["ssl_verify"] = ssl_verify_str != "false"
    
    return LLMProviderFactory.create_from_config(llm_config)

logger = logging.getLogger(__name__)

class RootCauseAnalysisService:
    """
    AI-Driven Root Cause Analysis Service
    
    Automatically analyzes test failures and provides comprehensive insights
    """
    
    def __init__(self):
        try:
            self.llm_provider = get_llm_provider()
            logger.info("RCA Service: LLM provider initialized successfully")
        except Exception as e:
            logger.error(f"RCA Service: Failed to initialize LLM provider: {e}")
            self.llm_provider = None
        
        self.websocket_manager = WebSocketManager()
        self.evidence_storage_path = Path("uploads/rca_evidence")
        self.evidence_storage_path.mkdir(parents=True, exist_ok=True)
        
        # Evidence collection configuration
        self.evidence_types = {
            "screenshot": {"enabled": True, "priority": 1},
            "video": {"enabled": True, "priority": 2},
            "console_log": {"enabled": True, "priority": 1},
            "network_traffic": {"enabled": True, "priority": 2},
            "page_source": {"enabled": True, "priority": 3},
            "browser_state": {"enabled": True, "priority": 3}
        }
    
    async def trigger_analysis(
        self, 
        db: Session, 
        test_run_id: int, 
        test_step_id: Optional[int] = None,
        trigger_reason: str = "test_failure",
        automation_service = None
    ) -> int:
        """
        Trigger a new root cause analysis
        
        Args:
            db: Database session
            test_run_id: ID of the test run that failed
            test_step_id: ID of the specific step that failed (optional)
            trigger_reason: Reason for triggering analysis
            
        Returns:
            RCA ID
        """
        try:
            logger.info(f"Triggering RCA for test_run_id={test_run_id}, step_id={test_step_id}")
            
            # Verify test run exists
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if not test_run:
                raise ValueError(f"Test run {test_run_id} not found")
            
            # Check if there are any failed steps
            test_steps = db.query(TestStep).filter(
                TestStep.test_run_id == test_run_id
            ).all()
            failed_steps = [step for step in test_steps if step.status == "failed"]
            
            if not failed_steps:
                logger.warning(f"No failed steps found for test_run_id={test_run_id}. Cannot perform RCA on passing tests.")
                raise ValueError(f"Cannot perform root cause analysis: All test steps passed. RCA is only available for failed tests.")
            
            # Check if there's already an RCA in progress (pending or analyzing)
            # Allow multiple completed RCAs, but don't start a new one if one is already running
            existing_in_progress = db.query(RootCauseAnalysis).filter(
                RootCauseAnalysis.test_run_id == test_run_id,
                RootCauseAnalysis.status.in_(["pending", "analyzing"])
            ).first()
            
            if existing_in_progress:
                logger.warning(f"RCA already in progress for test_run_id={test_run_id} (RCA ID: {existing_in_progress.id})")
                return existing_in_progress.id
            
            # Create new RCA record (allow multiple analyses per test run)
            logger.info(f"Creating new RCA analysis for test_run_id={test_run_id} (multiple analyses allowed)")
            rca = RootCauseAnalysis(
                test_run_id=test_run_id,
                test_step_id=test_step_id,
                status="pending",
                analysis_started_at=datetime.now(UTC)
            )
            
            db.add(rca)
            db.commit()
            db.refresh(rca)
            
            # Attach automation service for evidence collection
            if automation_service:
                # Store reference to automation service for evidence collection
                test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
                if test_run:
                    setattr(test_run, '_automation_service', automation_service)
            
            # Send initial WebSocket update
            await self.websocket_manager.send_rca_update(
                test_run_id, 
                {
                    "rca_id": rca.id,
                    "status": "pending",
                    "stage": "initializing",
                    "progress": 0,
                    "message": "Starting root cause analysis..."
                }
            )
            
            # Start analysis in background with fresh DB session
            asyncio.create_task(self._perform_analysis_with_fresh_session(rca.id))
            
            return rca.id
            
        except Exception as e:
            logger.error(f"Failed to trigger RCA: {e}")
            raise
    
    async def _perform_analysis_with_fresh_session(self, rca_id: int):
        """
        Wrapper to perform analysis with a fresh database session
        """
        from app.core.database import get_db
        
        # Create a fresh database session for the background task
        db_gen = get_db()
        db = next(db_gen)
        
        try:
            logger.info(f"Starting background RCA analysis for {rca_id}")
            await self._perform_analysis(db, rca_id)
        except Exception as e:
            logger.error(f"Background RCA analysis failed for {rca_id}: {e}", exc_info=True)
        finally:
            db.close()
    
    async def _perform_analysis(self, db: Session, rca_id: int):
        """
        Perform the complete root cause analysis process
        """
        try:
            rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
            if not rca:
                logger.error(f"RCA {rca_id} not found")
                return
            
            start_time = datetime.now(UTC)
            
            # Update status to analyzing
            rca.status = "analyzing"
            db.commit()
            
            await self.websocket_manager.send_rca_update(
                rca.test_run_id,
                {
                    "rca_id": rca_id,
                    "status": "analyzing",
                    "stage": "collecting_evidence",
                    "progress": 10,
                    "message": "Collecting evidence..."
                }
            )
            
            # Step 1: Collect Evidence
            evidence_items = await self._collect_evidence(db, rca)
            
            await self.websocket_manager.send_rca_update(
                rca.test_run_id,
                {
                    "rca_id": rca_id,
                    "status": "analyzing",
                    "stage": "analyzing_evidence",
                    "progress": 40,
                    "message": f"Analyzing {len(evidence_items)} pieces of evidence..."
                }
            )
            
            # Step 2: Analyze Evidence with AI
            analysis_results = await self._analyze_evidence_with_ai(db, rca, evidence_items)
            
            await self.websocket_manager.send_rca_update(
                rca.test_run_id,
                {
                    "rca_id": rca_id,
                    "status": "analyzing",
                    "stage": "generating_insights",
                    "progress": 70,
                    "message": "Generating insights and recommendations..."
                }
            )
            
            # Step 3: Generate Insights and Recommendations
            await self._generate_insights(db, rca, analysis_results)
            
            # Step 4: Finalize Analysis
            end_time = datetime.now(UTC)
            duration_ms = int((end_time - start_time).total_seconds() * 1000)
            
            rca.status = "completed"
            rca.analysis_completed_at = end_time
            rca.analysis_duration_ms = duration_ms
            # Get model name from provider
            model_name = "unknown"
            if self.llm_provider:
                if hasattr(self.llm_provider, 'model_name'):
                    model_name = self.llm_provider.model_name
                elif hasattr(self.llm_provider, 'model'):
                    model_name = self.llm_provider.model
                else:
                    # Fallback based on provider type
                    from app.core.config import settings
                    provider = settings.LLM_PROVIDER.lower()
                    if provider == "groq":
                        model_name = settings.GROQ_MODEL
                    elif provider == "openai":
                        model_name = settings.OPENAI_MODEL
                    elif provider == "claude":
                        model_name = settings.CLAUDE_MODEL
                    elif provider == "gemini":
                        model_name = settings.GEMINI_MODEL
            rca.ai_model_used = model_name
            rca.evidence_processed = [item.evidence_type for item in evidence_items]
            
            db.commit()
            
            await self.websocket_manager.send_rca_update(
                rca.test_run_id,
                {
                    "rca_id": rca_id,
                    "status": "completed",
                    "stage": "completed",
                    "progress": 100,
                    "message": "Root cause analysis completed!",
                    "summary": rca.root_cause_summary,
                    "classification": rca.error_classification,
                    "confidence": rca.confidence_score
                }
            )
            
            logger.info(f"RCA {rca_id} completed in {duration_ms}ms")
            
        except Exception as e:
            logger.error(f"RCA analysis failed for {rca_id}: {e}")
            
            # Update RCA status to failed
            rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
            if rca:
                rca.status = "failed"
                rca.analysis_completed_at = datetime.now(UTC)
                db.commit()
                
                await self.websocket_manager.send_rca_update(
                    rca.test_run_id,
                    {
                        "rca_id": rca_id,
                        "status": "failed",
                        "stage": "failed",
                        "progress": 0,
                        "message": f"Analysis failed: {str(e)}"
                    }
                )
    
    async def _collect_evidence(self, db: Session, rca: RootCauseAnalysis) -> List[RCAEvidence]:
        """
        Collect all available evidence for the failed test
        """
        evidence_items = []
        
        try:
            # First, check if evidence already exists for this RCA (collected during test execution)
            existing_evidence = db.query(RCAEvidence).filter(RCAEvidence.rca_id == rca.id).all()
            
            if existing_evidence:
                logger.info(f"Found {len(existing_evidence)} existing evidence items from test execution")
                return existing_evidence
            
            logger.info("No existing evidence found, collecting from test run data...")
            
            # Get test run and step information
            test_run = db.query(TestRun).filter(TestRun.id == rca.test_run_id).first()
            test_step = None
            if rca.test_step_id:
                test_step = db.query(TestStep).filter(TestStep.id == rca.test_step_id).first()
            
            # 1. Collect Screenshots (only if no evidence exists)
            screenshots = db.query(Screenshot).filter(
                Screenshot.test_run_id == rca.test_run_id
            ).order_by(desc(Screenshot.created_at)).all()
            
            for screenshot in screenshots[:5]:  # Limit to last 5 screenshots
                evidence = await self._create_evidence_record(
                    db, rca.id, "screenshot", 
                    content=screenshot.base64_data.decode('utf-8') if screenshot.base64_data else None,
                    metadata={
                        "screenshot_id": screenshot.id,
                        "step_id": screenshot.test_step_id,
                        "timestamp": screenshot.created_at.isoformat(),
                        "description": "Test execution screenshot",
                        "filename": screenshot.filename,
                        "capture_type": screenshot.capture_type,
                        "width": screenshot.width,
                        "height": screenshot.height
                    }
                )
                evidence_items.append(evidence)
            
            # 2. Collect Console Logs (simulated - would come from browser)
            console_logs = await self._collect_console_logs(test_run, test_step)
            if console_logs:
                evidence = await self._create_evidence_record(
                    db, rca.id, "console_log",
                    content=json.dumps(console_logs, indent=2),
                    metadata={
                        "log_count": len(console_logs),
                        "error_count": len([log for log in console_logs if log.get("level") == "error"]),
                        "warning_count": len([log for log in console_logs if log.get("level") == "warning"])
                    }
                )
                evidence_items.append(evidence)
            
            # 3. Collect Network Traffic (simulated)
            network_data = await self._collect_network_traffic(test_run, test_step)
            if network_data:
                evidence = await self._create_evidence_record(
                    db, rca.id, "network_traffic",
                    content=json.dumps(network_data, indent=2),
                    metadata={
                        "request_count": len(network_data.get("requests", [])),
                        "failed_requests": len([r for r in network_data.get("requests", []) if r.get("status", 200) >= 400]),
                        "total_size": sum(r.get("response_size", 0) for r in network_data.get("requests", []))
                    }
                )
                evidence_items.append(evidence)
            
            # 4. Collect Page Source (simulated)
            page_source = await self._collect_page_source(test_run, test_step)
            if page_source:
                evidence = await self._create_evidence_record(
                    db, rca.id, "page_source",
                    content=page_source,
                    metadata={
                        "source_length": len(page_source),
                        "contains_errors": "error" in page_source.lower() or "exception" in page_source.lower()
                    }
                )
                evidence_items.append(evidence)
            
            # 5. Collect Browser State
            browser_state = await self._collect_browser_state(test_run, test_step)
            if browser_state:
                evidence = await self._create_evidence_record(
                    db, rca.id, "browser_state",
                    content=json.dumps(browser_state, indent=2),
                    metadata={
                        "url": browser_state.get("url"),
                        "viewport": browser_state.get("viewport"),
                        "cookies_count": len(browser_state.get("cookies", []))
                    }
                )
                evidence_items.append(evidence)
            
            logger.info(f"Collected {len(evidence_items)} pieces of evidence for RCA {rca.id}")
            return evidence_items
            
        except Exception as e:
            logger.error(f"Failed to collect evidence for RCA {rca.id}: {e}")
            return evidence_items
    
    async def _create_evidence_record(
        self, 
        db: Session, 
        rca_id: int, 
        evidence_type: str,
        file_path: Optional[str] = None,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> RCAEvidence:
        """Create and save an evidence record"""
        
        evidence = RCAEvidence(
            rca_id=rca_id,
            evidence_type=evidence_type,
            file_path=file_path,
            content=content,
            evidence_metadata=metadata or {},
            collection_method="automatic",
            file_size_bytes=len(content.encode()) if content else None,
            mime_type=self._get_mime_type(evidence_type)
        )
        
        db.add(evidence)
        db.commit()
        db.refresh(evidence)
        
        return evidence
    
    def _get_mime_type(self, evidence_type: str) -> str:
        """Get MIME type for evidence type"""
        mime_types = {
            "screenshot": "image/png",
            "video": "video/webm",
            "console_log": "application/json",
            "network_traffic": "application/json",
            "page_source": "text/html",
            "browser_state": "application/json"
        }
        return mime_types.get(evidence_type, "text/plain")
    
    async def _collect_console_logs(self, test_run: TestRun, test_step: Optional[TestStep]) -> List[Dict[str, Any]]:
        """Collect browser console logs from stored test execution data"""
        try:
            # Read console logs from file system storage
            from pathlib import Path
            import json
            
            storage_path = Path("uploads/test_execution_data")
            console_file = storage_path / f"console_logs_{test_run.id}.json"
            
            if console_file.exists():
                try:
                    with open(console_file, 'r', encoding='utf-8') as f:
                        console_logs = json.load(f)
                    
                    if console_logs:
                        logger.info(f"Loaded {len(console_logs)} real console log entries from file")
                        return console_logs
                except json.JSONDecodeError as json_err:
                    logger.error(f"Failed to parse console logs JSON: {json_err}")
                    logger.error(f"File: {console_file}")
                    # Try to read and log the problematic content
                    try:
                        with open(console_file, 'r', encoding='utf-8') as f:
                            content = f.read()
                            logger.error(f"File content length: {len(content)} characters")
                            logger.error(f"First 500 chars: {content[:500]}")
                    except:
                        pass
            else:
                logger.info(f"No console log file found for test run {test_run.id}")
            
        except Exception as e:
            logger.error(f"Failed to load console logs from file: {e}")
            import traceback
            logger.error(traceback.format_exc())
        
        # Return empty list if no logs found (don't use fake data)
        logger.info("No console logs available for this test run")
        return []
    
    async def _collect_network_traffic(self, test_run: TestRun, test_step: Optional[TestStep]) -> Dict[str, Any]:
        """Collect network traffic data from stored test execution data"""
        try:
            # Read network requests from file system storage
            from pathlib import Path
            import json
            
            storage_path = Path("uploads/test_execution_data")
            network_file = storage_path / f"network_requests_{test_run.id}.json"
            
            if network_file.exists():
                try:
                    with open(network_file, 'r', encoding='utf-8') as f:
                        network_requests = json.load(f)
                except json.JSONDecodeError as json_err:
                    logger.error(f"Failed to parse network traffic JSON: {json_err}")
                    logger.error(f"File: {network_file}")
                    network_requests = None
                
                if network_requests:
                    # Process and format network data
                    processed_requests = []
                    failed_requests = 0
                    total_time = 0
                    
                    for req_data in network_requests:
                        request = req_data.get("request", {})
                        response = req_data.get("response", {})
                        
                        processed_req = {
                            "method": request.get("method", "GET"),
                            "url": request.get("url", ""),
                            "status": response.get("status", 0) if response else 0,
                            "response_time": 0,  # Would need timing data
                            "response_size": 0,
                            "headers": request.get("headers", {}),
                            "timestamp": request.get("timestamp", ""),
                            "resource_type": request.get("resource_type", ""),
                            "ok": response.get("ok", False) if response else False
                        }
                        
                        if response and not response.get("ok", False):
                            failed_requests += 1
                            processed_req["error"] = response.get("status_text", "Request failed")
                        
                        processed_requests.append(processed_req)
                    
                    logger.info(f"Loaded {len(processed_requests)} real network requests from file, {failed_requests} failed")
                    
                    return {
                        "requests": processed_requests,
                        "total_requests": len(processed_requests),
                        "failed_requests": failed_requests,
                        "total_time": total_time,
                        "collection_method": "real_playwright"
                    }
            else:
                logger.info(f"No network traffic file found for test run {test_run.id}")
            
        except Exception as e:
            logger.error(f"Failed to load network traffic from file: {e}")
            import traceback
            logger.error(traceback.format_exc())
        
        # Return empty data if no network traffic found (don't use fake data)
        logger.info("No network traffic available for this test run")
        return {
            "requests": [],
            "total_requests": 0,
            "failed_requests": 0,
            "total_time": 0,
            "collection_method": "none"
        }
    
    async def _collect_page_source(self, test_run: TestRun, test_step: Optional[TestStep]) -> str:
        """Collect page source HTML from stored test execution data"""
        try:
            # Read page source from file system storage
            from pathlib import Path
            
            storage_path = Path("uploads/test_execution_data")
            page_source_file = storage_path / f"page_source_{test_run.id}.html"
            
            if page_source_file.exists():
                try:
                    with open(page_source_file, 'r', encoding='utf-8') as f:
                        page_source = f.read()
                    
                    if page_source:
                        logger.info(f"Loaded real page source ({len(page_source)} characters) from file")
                        return page_source
                except Exception as read_err:
                    logger.error(f"Failed to read page source file: {read_err}")
            else:
                logger.info(f"No page source file found for test run {test_run.id}")
            
        except Exception as e:
            logger.error(f"Failed to load page source from file: {e}")
            import traceback
            logger.error(traceback.format_exc())
        
        # Return empty string if no page source found (don't use fake data)
        logger.info("No page source available for this test run")
        return ""
    
    async def _collect_browser_state(self, test_run: TestRun, test_step: Optional[TestStep]) -> Dict[str, Any]:
        """Collect browser state information from stored test execution data"""
        try:
            # Read browser state from file system storage
            from pathlib import Path
            import json
            
            storage_path = Path("uploads/test_execution_data")
            browser_state_file = storage_path / f"browser_state_{test_run.id}.json"
            
            if browser_state_file.exists():
                try:
                    with open(browser_state_file, 'r', encoding='utf-8') as f:
                        browser_state = json.load(f)
                    
                    if browser_state:
                        logger.info(f"Loaded real browser state with {len(browser_state.get('cookies', []))} cookies from file")
                        return browser_state
                except json.JSONDecodeError as json_err:
                    logger.error(f"Failed to parse browser state JSON: {json_err}")
                except Exception as read_err:
                    logger.error(f"Failed to read browser state file: {read_err}")
            else:
                logger.info(f"No browser state file found for test run {test_run.id}")
            
        except Exception as e:
            logger.error(f"Failed to load browser state from file: {e}")
            import traceback
            logger.error(traceback.format_exc())
        
        # Return minimal data if no browser state found (don't use fake data)
        logger.info("No browser state available for this test run")
        return {
            "url": test_run.target_url,
            "viewport": None,
            "cookies": [],
            "localStorage": {},
            "sessionStorage": {},
            "userAgent": None,
            "collection_method": "none"
        }
    
    async def _analyze_evidence_with_ai(
        self, 
        db: Session, 
        rca: RootCauseAnalysis, 
        evidence_items: List[RCAEvidence]
    ) -> Dict[str, Any]:
        """
        Use AI to analyze all collected evidence and identify root causes
        """
        try:
            # Prepare evidence summary for AI analysis
            evidence_summary = self._prepare_evidence_summary(evidence_items)
            
            # Create AI analysis prompt
            prompt = self._create_analysis_prompt(rca, evidence_summary)
            
            # Get AI analysis
            ai_response = await self.llm_provider.generate_completion(prompt)
            
            # Parse AI response
            analysis_results = self._parse_ai_response(ai_response)
            
            return analysis_results
            
        except Exception as e:
            logger.error(f"AI analysis failed for RCA {rca.id}: {e}")
            return {"error": str(e)}
    
    def _prepare_evidence_summary(self, evidence_items: List[RCAEvidence]) -> Dict[str, Any]:
        """Prepare a summary of all evidence for AI analysis"""
        
        summary = {
            "evidence_count": len(evidence_items),
            "evidence_types": [],
            "key_findings": {}
        }
        
        for evidence in evidence_items:
            summary["evidence_types"].append(evidence.evidence_type)
            
            if evidence.evidence_type == "console_log" and evidence.content:
                logs = json.loads(evidence.content)
                errors = [log for log in logs if log.get("level") == "error"]
                summary["key_findings"]["console_errors"] = errors
            
            elif evidence.evidence_type == "network_traffic" and evidence.content:
                network_data = json.loads(evidence.content)
                failed_requests = [r for r in network_data.get("requests", []) if r.get("status", 200) >= 400]
                summary["key_findings"]["failed_requests"] = failed_requests
            
            elif evidence.evidence_type == "page_source" and evidence.content:
                has_errors = "error" in evidence.content.lower()
                summary["key_findings"]["page_has_errors"] = has_errors
        
        return summary
    
    def _create_enhanced_summary(self, raw_summary: str, failed_step_details: Dict[str, Any], likely_causes: List[Dict[str, Any]]) -> str:
        """Create an enhanced, well-formatted root cause summary"""
        
        # Extract key information
        step_number = failed_step_details.get("step_number")
        step_description = failed_step_details.get("step_description", "")
        failure_reason = failed_step_details.get("failure_reason", "")
        
        # Start with the step failure information
        enhanced_parts = []
        
        if step_number and step_description:
            enhanced_parts.append(f"**Step {step_number} Failed**: {step_description}")
        
        if failure_reason:
            enhanced_parts.append(f"**Root Cause**: {failure_reason}")
        elif raw_summary:
            enhanced_parts.append(f"**Root Cause**: {raw_summary}")
        
        # Add primary cause if available
        if likely_causes and len(likely_causes) > 0:
            primary_cause = likely_causes[0]
            if isinstance(primary_cause, dict) and primary_cause.get("cause"):
                confidence = primary_cause.get("confidence", 0)
                enhanced_parts.append(f"**Primary Issue**: {primary_cause['cause']} (Confidence: {confidence}%)")
        
        # Add expected vs actual if available
        expected_vs_actual = failed_step_details.get("expected_vs_actual", {})
        if expected_vs_actual and expected_vs_actual.get("expected") and expected_vs_actual.get("actual"):
            enhanced_parts.append(f"**Expected**: {expected_vs_actual['expected']}")
            enhanced_parts.append(f"**Actual**: {expected_vs_actual['actual']}")
        
        # Combine all parts
        if enhanced_parts:
            return " | ".join(enhanced_parts)
        else:
            # Fallback to raw summary if no structured data available
            return raw_summary or "Test failure detected - detailed analysis in progress"
    
    def _get_detailed_test_context(self, rca: RootCauseAnalysis) -> str:
        """Get detailed context about the failed test"""
        try:
            from app.core.database import get_db
            db = next(get_db())
            
            # Get test run details
            test_run = db.query(TestRun).filter(TestRun.id == rca.test_run_id).first()
            if not test_run:
                return "Test run not found"
            
            # Get all test steps
            test_steps = db.query(TestStep).filter(
                TestStep.test_run_id == rca.test_run_id
            ).order_by(TestStep.step_number).all()
            
            # Get failed steps
            failed_steps = [step for step in test_steps if step.status == "failed"]
            
            context = f"""
TEST RUN INFORMATION:
- Test Run ID: {test_run.id}
- Target URL: {test_run.target_url}
- Original Instructions: {test_run.natural_language_prompt}
- Test Status: {test_run.status}
- Error Message: {test_run.error_message or 'None'}

EXECUTED TEST STEPS:
"""
            
            for i, step in enumerate(test_steps, 1):
                status_emoji = "✅" if step.status == "completed" else "❌" if step.status == "failed" else "⏳"
                context += f"""
Step {i}: {status_emoji} {step.status.upper()}
- Action: {step.action}
- Description: {step.description}
- Selector: {step.selector or 'N/A'}
- Value: {step.value or 'N/A'}
- Expected: {step.expected_result or 'N/A'}
- Actual: {step.actual_result or 'N/A'}
- Error: {step.error_message or 'None'}
"""
            
            if failed_steps:
                context += f"\nFAILED STEPS SUMMARY:\n"
                for step in failed_steps:
                    context += f"- Step {step.step_number}: {step.description}\n"
                    context += f"  Error: {step.error_message}\n"
                    if step.expected_result and step.actual_result:
                        context += f"  Expected: {step.expected_result}\n"
                        context += f"  Actual: {step.actual_result}\n"
            
            db.close()
            return context
            
        except Exception as e:
            logger.error(f"Failed to get test context: {e}")
            return f"Failed to retrieve test context: {str(e)}"
    
    def _create_analysis_prompt(self, rca: RootCauseAnalysis, evidence_summary: Dict[str, Any]) -> str:
        """Create a comprehensive prompt for AI analysis"""
        
        # Get detailed test context
        test_context = self._get_detailed_test_context(rca)
        
        prompt = f"""
You are an expert software testing and debugging analyst. Analyze this SPECIFIC test failure and provide actionable insights.

FAILED TEST DETAILS:
{test_context}

EVIDENCE COLLECTED:
{json.dumps(evidence_summary, indent=2)}

ANALYSIS REQUIREMENTS:
1. Identify the EXACT step that failed and WHY
2. Provide SPECIFIC, actionable root causes (not generic ones)
3. Reference actual evidence (screenshots, error messages, logs)
4. Give precise fixes that developers can implement immediately
5. Focus on the specific failure, not general testing advice

AVOID GENERIC RESPONSES like:
- "Insufficient test data" (be specific about what data is missing)
- "Environment configuration issue" (specify which configuration)
- "Further investigation required" (provide the investigation steps)

PROVIDE SPECIFIC RESPONSES like:
- "Step 4 failed: URL assertion expected '/nonexistent-page' but found '/about' - the test navigated to wrong page"
- "Element selector 'a:has-text('Login')' not found - Login button may be missing or have different text"
- "Network request to /api/login returned 404 - API endpoint may be down or URL changed"

Please provide analysis in this JSON format:

{{
    "root_cause_summary": "SPECIFIC explanation of what failed in which step and why",
    "error_classification": "UI|Network|Logic|Data|Timeout|Authentication|Server|Client",
    "confidence_score": 85,
    "failed_step_details": {{
        "step_number": 4,
        "step_description": "Assert that the current URL contains '/nonexistent-page'",
        "failure_reason": "URL assertion failed - expected '/nonexistent-page' but current URL was '/about'",
        "expected_vs_actual": {{
            "expected": "/nonexistent-page",
            "actual": "/about"
        }}
    }},
    "likely_causes": [
        {{
            "cause": "SPECIFIC technical cause with exact details",
            "confidence": 90,
            "evidence": ["screenshot_showing_wrong_page", "console_log_with_error"],
            "technical_details": "Exact technical explanation of the failure"
        }}
    ],
    "suggested_fixes": [
        {{
            "fix": "EXACT steps to fix this specific issue",
            "priority": "high|medium|low",
            "effort": "low|medium|high",
            "code_example": "Specific code changes if applicable"
        }}
    ],
    "prevention_tips": [
        {{
            "tip": "Specific prevention measure for this exact type of failure",
            "category": "testing|monitoring|development",
            "implementation": "How to implement this prevention"
        }}
    ]
}}

Focus on being surgical, precise, and immediately actionable for this specific test failure.
"""
        
        return prompt
    
    def _parse_ai_response(self, ai_response: str) -> Dict[str, Any]:
        """Parse and validate AI response"""
        try:
            # Try to extract JSON from the response
            import re
            json_match = re.search(r'\{.*\}', ai_response, re.DOTALL)
            if json_match:
                json_str = json_match.group()
                return json.loads(json_str)
            else:
                # Fallback: create structured response from text
                return {
                    "root_cause_summary": "AI analysis completed but response format was unexpected",
                    "error_classification": "Unknown",
                    "confidence_score": 50,
                    "likely_causes": [{"cause": ai_response[:200], "confidence": 50, "evidence": []}],
                    "suggested_fixes": [{"fix": "Review logs and error messages", "priority": "medium", "effort": "medium"}],
                    "prevention_tips": [{"tip": "Implement better error handling", "category": "development"}],
                    "related_documentation": []
                }
        except Exception as e:
            logger.error(f"Failed to parse AI response: {e}")
            return {
                "root_cause_summary": f"Analysis failed: {str(e)}",
                "error_classification": "Unknown",
                "confidence_score": 0,
                "likely_causes": [],
                "suggested_fixes": [],
                "prevention_tips": [],
                "related_documentation": []
            }
    
    async def _generate_insights(
        self, 
        db: Session, 
        rca: RootCauseAnalysis, 
        analysis_results: Dict[str, Any]
    ):
        """Generate and save insights based on AI analysis"""
        
        try:
            # Create enhanced root cause summary
            raw_summary = analysis_results.get("root_cause_summary", "")
            failed_step_details = analysis_results.get("failed_step_details", {})
            likely_causes = analysis_results.get("likely_causes", [])
            
            # Create a more structured and informative summary
            enhanced_summary = self._create_enhanced_summary(raw_summary, failed_step_details, likely_causes)
            
            # Update RCA with main analysis results
            rca.root_cause_summary = enhanced_summary
            rca.error_classification = analysis_results.get("error_classification")
            rca.confidence_score = analysis_results.get("confidence_score", 0)
            rca.likely_causes = analysis_results.get("likely_causes", [])
            rca.suggested_fixes = analysis_results.get("suggested_fixes", [])
            rca.prevention_tips = analysis_results.get("prevention_tips", [])
            rca.related_documentation = analysis_results.get("related_documentation", [])
            
            # Store failed step details for better context
            failed_step_details = analysis_results.get("failed_step_details", {})
            if failed_step_details:
                # Add to related_documentation for now (could create a new field)
                rca.related_documentation = rca.related_documentation or []
                rca.related_documentation.append({
                    "title": f"Failed Step #{failed_step_details.get('step_number', 'Unknown')}",
                    "description": failed_step_details.get("step_description", ""),
                    "failure_reason": failed_step_details.get("failure_reason", ""),
                    "expected_vs_actual": failed_step_details.get("expected_vs_actual", {})
                })
            
            # Create individual insights
            for i, cause in enumerate(analysis_results.get("likely_causes", [])):
                # Create more descriptive title and action
                cause_title = cause.get("cause", "Unknown cause")[:50] + "..." if len(cause.get("cause", "")) > 50 else cause.get("cause", "Unknown cause")
                
                insight = RCAInsight(
                    rca_id=rca.id,
                    insight_type="root_cause",
                    title=f"Cause #{i+1}: {cause_title}",
                    description=f"{cause.get('cause', '')} | Technical Details: {cause.get('technical_details', 'N/A')}",
                    severity=self._determine_severity(cause.get("confidence", 0)),
                    confidence=cause.get("confidence", 0),
                    evidence_ids=cause.get("evidence", []),
                    suggested_action=cause.get("technical_details", f"Investigate: {cause.get('cause', '')}")
                )
                db.add(insight)
            
            for i, fix in enumerate(analysis_results.get("suggested_fixes", [])):
                # Create more descriptive fix title
                fix_title = fix.get("fix", "Unknown fix")[:50] + "..." if len(fix.get("fix", "")) > 50 else fix.get("fix", "Unknown fix")
                
                insight = RCAInsight(
                    rca_id=rca.id,
                    insight_type="suggested_fix",
                    title=f"Fix #{i+1}: {fix_title}",
                    description=f"{fix.get('fix', '')} | Priority: {fix.get('priority', 'medium')} | Effort: {fix.get('effort', 'unknown')}",
                    severity=fix.get("priority", "medium"),
                    confidence=80,  # Default confidence for fixes
                    suggested_action=fix.get("fix", ""),
                    code_snippet=fix.get("code_example", None)  # Include code examples if provided
                )
                db.add(insight)
            
            db.commit()
            
        except Exception as e:
            logger.error(f"Failed to generate insights for RCA {rca.id}: {e}")
    
    def _determine_severity(self, confidence: int) -> str:
        """Determine severity based on confidence score"""
        if confidence >= 90:
            return "critical"
        elif confidence >= 70:
            return "high"
        elif confidence >= 50:
            return "medium"
        else:
            return "low"
    
    async def get_analysis(self, db: Session, rca_id: int) -> Optional[RootCauseAnalysis]:
        """Get complete RCA with all related data"""
        return db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
    
    async def get_analyses_for_test_run(self, db: Session, test_run_id: int) -> List[RootCauseAnalysis]:
        """Get all RCA analyses for a test run"""
        return db.query(RootCauseAnalysis).filter(
            RootCauseAnalysis.test_run_id == test_run_id
        ).order_by(desc(RootCauseAnalysis.created_at)).all()
