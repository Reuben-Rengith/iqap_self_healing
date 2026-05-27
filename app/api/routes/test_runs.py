from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Body, Request, Query
from sqlalchemy import or_, update
from sqlalchemy.orm import Session, load_only
from typing import List, Dict, Optional
from pydantic import BaseModel
import logging
import json

from app.core.database import get_db
from app.models.models import TestRun, TestStep, Screenshot, ExecutionLog
from app.schemas.schemas import (
    TestRunCreate, TestRunResponse, TestRunUpdate, 
    TestSummary, ScreenshotResponse, TestStepResponse, ExecutionLogResponse,
    TestStepEdit, TestStepCreateNew, TestStepReorder
)
from app.services.websocket_manager import WebSocketManager
from app.services.test_run_deletion_service import delete_test_run_cascade

# NEW: Use adapter for gradual migration to new architecture
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
from adapters import TestExecutorAdapter

logger = logging.getLogger(__name__)

router = APIRouter()

# Import shared WebSocket manager
from app.api.routes.websocket import websocket_manager

# Helper function to parse is_prerequisite from extra_params JSON
def parse_is_prerequisite(extra_params_str: str) -> bool:
    """Parse is_prerequisite flag from extra_params JSON string"""
    if extra_params_str:
        try:
            extra = json.loads(extra_params_str)
            return extra.get('is_prerequisite', False)
        except (json.JSONDecodeError, TypeError):
            return False
    return False


def parse_extra_params(extra_params_str: str) -> dict:
    """Parse stored extra params JSON safely."""
    if not extra_params_str:
        return {}
    try:
        extra = json.loads(extra_params_str)
        return extra if isinstance(extra, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def step_to_list_response(step: TestStep) -> TestStepResponse:
    """Lightweight step payload for history/list views (no selenium_code blobs)."""
    extra = parse_extra_params(step.extra_params)
    return TestStepResponse(
        id=step.id,
        step_number=step.step_number,
        action=step.action,
        description=None,
        node_identifier=extra.get("node_identifier"),
        source_identifier=extra.get("source_identifier"),
        target_identifier=extra.get("target_identifier"),
        selector=None,
        key=extra.get("key"),
        keys=extra.get("keys"),
        value=None,
        url=None,
        selection_mode=extra.get("selection_mode"),
        expected_result=None,
        actual_result=None,
        status=step.status,
        error_message=None,
        execution_time_ms=step.execution_time_ms,
        executed_at=None,
        test_case_group=None,
        test_case_type=None,
        selenium_code=None,
        language=None,
        framework=None,
        browser_type=None,
        is_prerequisite=False,
        extra_params=step.extra_params,
    )


def step_to_response(step: TestStep) -> TestStepResponse:
    """Build API response for a single test step."""
    extra = parse_extra_params(step.extra_params)
    return TestStepResponse(
        id=step.id,
        step_number=step.step_number,
        action=step.action,
        description=step.description,
        node_identifier=extra.get("node_identifier"),
        source_identifier=extra.get("source_identifier"),
        target_identifier=extra.get("target_identifier"),
        selector=step.selector,
        key=extra.get("key"),
        keys=extra.get("keys"),
        value=step.value,
        url=step.url,
        selection_mode=extra.get("selection_mode"),
        expected_result=step.expected_result,
        actual_result=step.actual_result,
        status=step.status,
        error_message=step.error_message,
        execution_time_ms=step.execution_time_ms,
        executed_at=step.executed_at,
        test_case_group=step.test_case_group,
        test_case_type=step.test_case_type,
        selenium_code=step.selenium_code,
        language=step.language,
        framework=step.framework,
        browser_type=step.browser_type,
        is_prerequisite=parse_is_prerequisite(step.extra_params),
        extra_params=step.extra_params,
    )


def fetch_step_responses(db: Session, test_run_id: int) -> list[TestStepResponse]:
    """Load ordered steps for a test run."""
    steps = (
        db.query(TestStep)
        .filter(TestStep.test_run_id == test_run_id)
        .order_by(TestStep.step_number)
        .all()
    )
    return [step_to_response(step) for step in steps]

# Initialize services using new architecture
# The adapter provides the same interface as TestExecutor but uses the refactored services
test_executor = TestExecutorAdapter(websocket_manager)

logger.info("Test runs route initialized with new architecture (via adapter)")

@router.post("/test-runs", response_model=TestRunResponse)
async def create_test_run(
    test_run_data: TestRunCreate,
    db: Session = Depends(get_db)
):
    """Create a new test run"""
    try:
        # Debug: Log exactly what backend receives
        logger.info(f"Backend Debug - Received test run data:")
        logger.info(f"  - target_url: {test_run_data.target_url}")
        logger.info(f"  - automation_framework: {test_run_data.automation_framework}")
        logger.info(f"  - browser_type: {test_run_data.browser_type}")
        logger.info(f"  - test_source: {test_run_data.test_source}")
        logger.info(f"  - uploaded_test_file_id: {test_run_data.uploaded_test_file_id}")
        logger.info(f"  - enable_visual_regression: {test_run_data.enable_visual_regression}")
        logger.info(f"  - auto_create_baselines: {test_run_data.auto_create_baselines}")
        logger.info(f"  - baseline_name_prefix: {test_run_data.baseline_name_prefix}")
        logger.info(f"  - enable_self_healing: {test_run_data.enable_self_healing}")
        
        # Create test run in database
        db_test_run = TestRun(
            target_url=test_run_data.target_url,
            natural_language_prompt=test_run_data.natural_language_prompt,
            status="pending",
            # Automation framework settings
            automation_framework=test_run_data.automation_framework,
            browser_type=test_run_data.browser_type,
            test_source=test_run_data.test_source,
            uploaded_test_file_id=test_run_data.uploaded_test_file_id,
            # Visual regression settings
            enable_visual_regression=test_run_data.enable_visual_regression,
            visual_regression_config_id=test_run_data.visual_regression_config_id,
            auto_create_baselines=test_run_data.auto_create_baselines,
            baseline_name_prefix=test_run_data.baseline_name_prefix,
            # API testing settings
            enable_api_testing=test_run_data.enable_api_testing,
            # Self-healing settings
            enable_self_healing=test_run_data.enable_self_healing,
            self_healing_config_id=test_run_data.self_healing_config_id,
        )
        
        db.add(db_test_run)
        db.commit()
        db.refresh(db_test_run)
        
        # Debug: Log what was actually saved to database
        logger.info(f"Backend Debug - Saved to database:")
        logger.info(f"  - test_run_id: {db_test_run.id}")
        logger.info(f"  - target_url: {db_test_run.target_url}")
        logger.info(f"  - automation_framework: {db_test_run.automation_framework}")
        logger.info(f"  - browser_type: {db_test_run.browser_type}")
        logger.info(f"  - test_source: {db_test_run.test_source}")
        logger.info(f"  - uploaded_test_file_id: {db_test_run.uploaded_test_file_id}")
        logger.info(f"  - enable_visual_regression: {db_test_run.enable_visual_regression}")
        logger.info(f"  - auto_create_baselines: {db_test_run.auto_create_baselines}")
        
        logger.info(f"Created test run {db_test_run.id}")
        
        return TestRunResponse(
            id=db_test_run.id,
            target_url=db_test_run.target_url,
            natural_language_prompt=db_test_run.natural_language_prompt,
            structured_steps=db_test_run.structured_steps,
            status=db_test_run.status,
            created_at=db_test_run.created_at,
            started_at=db_test_run.started_at,
            completed_at=db_test_run.completed_at,
            error_message=db_test_run.error_message,
            steps=[]
        )
        
    except Exception as e:
        logger.error(f"Failed to create test run: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-runs", response_model=List[TestRunResponse])
async def get_test_runs(
    skip: int = 0,
    limit: int = 100,
    summary: bool = Query(
        True,
        description="Lightweight list: step status/counts only (recommended for history)",
    ),
    status: Optional[str] = Query(
        None,
        description="Filter by status (e.g. running) for lightweight polling",
    ),
    db: Session = Depends(get_db),
):
    """Get list of test runs"""
    try:
        query = db.query(TestRun).order_by(TestRun.created_at.desc())
        if status:
            query = query.filter(TestRun.status == status)
        test_runs = query.offset(skip).limit(limit).all()
        if not test_runs:
            return []

        run_ids = [tr.id for tr in test_runs]
        steps_by_run: dict[int, list[TestStepResponse]] = defaultdict(list)

        if summary:
            all_steps = (
                db.query(TestStep)
                .filter(TestStep.test_run_id.in_(run_ids))
                .options(
                    load_only(
                        TestStep.id,
                        TestStep.test_run_id,
                        TestStep.step_number,
                        TestStep.action,
                        TestStep.status,
                        TestStep.execution_time_ms,
                    )
                )
                .order_by(TestStep.test_run_id, TestStep.step_number)
                .all()
            )
            for step in all_steps:
                steps_by_run[step.test_run_id].append(step_to_list_response(step))
        else:
            for test_run in test_runs:
                steps = (
                    db.query(TestStep)
                    .filter(TestStep.test_run_id == test_run.id)
                    .order_by(TestStep.step_number)
                    .all()
                )
                steps_by_run[test_run.id] = [step_to_response(s) for s in steps]

        return [
            TestRunResponse(
                id=test_run.id,
                target_url=test_run.target_url,
                natural_language_prompt=test_run.natural_language_prompt,
                structured_steps=None if summary else test_run.structured_steps,
                status=test_run.status,
                created_at=test_run.created_at,
                started_at=test_run.started_at,
                completed_at=test_run.completed_at,
                error_message=test_run.error_message,
                steps=steps_by_run.get(test_run.id, []),
                automation_framework=test_run.automation_framework,
                browser_type=test_run.browser_type,
                test_source=test_run.test_source,
                uploaded_test_file_id=test_run.uploaded_test_file_id,
            )
            for test_run in test_runs
        ]
        
    except Exception as e:
        logger.error(f"Failed to get test runs: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-runs/{test_run_id}", response_model=TestRunResponse)
async def get_test_run(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Get specific test run"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
        step_responses = [
            TestStepResponse(
                id=step.id,
                step_number=step.step_number,
                action=step.action,
                description=step.description,
                selector=step.selector,
                value=step.value,
                url=step.url,  # URL for goto/navigation actions
                expected_result=step.expected_result,
                actual_result=step.actual_result,
                status=step.status,
                error_message=step.error_message,
                execution_time_ms=step.execution_time_ms,
                executed_at=step.executed_at,
                # Test case grouping fields
                test_case_group=step.test_case_group,
                test_case_type=step.test_case_type,
                # Selenium-specific fields
                selenium_code=step.selenium_code,
                language=step.language,
                framework=step.framework,
                browser_type=step.browser_type,
                # Prerequisite marker (to prevent duplication when saving back to suite)
                is_prerequisite=parse_is_prerequisite(step.extra_params),
            )
            for step in steps
        ]
        
        return TestRunResponse(
            id=test_run.id,
            target_url=test_run.target_url,
            natural_language_prompt=test_run.natural_language_prompt,
            structured_steps=test_run.structured_steps,
            status=test_run.status,
            created_at=test_run.created_at,
            started_at=test_run.started_at,
            completed_at=test_run.completed_at,
            error_message=test_run.error_message,
            steps=step_responses,
            automation_framework=test_run.automation_framework,
            browser_type=test_run.browser_type,
            test_source=test_run.test_source,
            uploaded_test_file_id=test_run.uploaded_test_file_id,
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/test-runs/{test_run_id}", response_model=TestRunResponse)
async def update_test_run(
    test_run_id: int,
    test_run_update: TestRunUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing test run"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Don't allow updates to running tests (except for status updates from the system)
        if test_run.status == "running" and test_run_update.status != "completed" and test_run_update.status != "failed" and test_run_update.status != "cancelled":
            raise HTTPException(status_code=400, detail="Cannot update running test run")
        
        # Update only provided fields
        update_data = test_run_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(test_run, field, value)
        
        db.commit()
        db.refresh(test_run)
        
        logger.info(f"Updated test run {test_run_id} with fields: {list(update_data.keys())}")
        
        return TestRunResponse.from_orm(test_run)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-runs/{test_run_id}/generate-steps")
async def generate_test_steps(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Generate test steps without executing them (allows regeneration)"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Allow regeneration - no check for existing steps
        # The adapter will handle deleting existing steps
        
        # Generate steps using test executor
        await test_executor.generate_steps_only(test_run_id, db)
        
        # Return updated test run with steps
        db.refresh(test_run)
        steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
        step_responses = [
            TestStepResponse(
                id=step.id,
                step_number=step.step_number,
                action=step.action,
                description=step.description,
                    selector=step.selector,
                    value=step.value,
                    url=step.url,  # URL for goto/navigation actions
                    expected_result=step.expected_result,
                actual_result=step.actual_result,
                status=step.status,
                error_message=step.error_message,
                execution_time_ms=step.execution_time_ms,
                executed_at=step.executed_at,
                # Test case grouping fields
                test_case_group=step.test_case_group,
                test_case_type=step.test_case_type,
                # Selenium-specific fields
                selenium_code=step.selenium_code,
                language=step.language,
                framework=step.framework,
                browser_type=step.browser_type,
            )
            for step in steps
        ]
        
        return {
            "message": "Test steps generated successfully", 
            "test_run_id": test_run_id,
            "steps": step_responses,
            "structured_steps": test_run.structured_steps
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate test steps: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def _execute_test_in_background(test_run_id: int):
    """Execute test in background with its own database session"""
    from app.core.database import get_session_local
    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        await test_executor.execute_test_run(test_run_id, db)
    finally:
        db.close()

@router.post("/test-runs/{test_run_id}/execute")
async def start_test_execution(
    test_run_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Start test execution in background"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        if test_run.status == "running":
            raise HTTPException(status_code=400, detail="Test run is already running")

        # Check if test run has steps (either structured_steps for AI-generated or database steps for uploaded tests)
        steps_count = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).count()
        if not test_run.structured_steps and steps_count == 0:
            raise HTTPException(status_code=400, detail="No test steps generated. Generate steps first.")
        
        # Immediately update status to running and send WebSocket notification
        test_run.status = "running"
        db.commit()
        
        # Send immediate status update via WebSocket
        await websocket_manager.send_status_update(test_run_id, "running")
        
        # Start execution in background with its own DB session
        background_tasks.add_task(_execute_test_in_background, test_run_id)
        
        return {"message": "Test execution started", "test_run_id": test_run_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to start test execution: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-runs/{test_run_id}/cancel")
async def cancel_test_execution(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Cancel running test execution"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        await test_executor.cancel_test_run(test_run_id)
        
        return {"message": "Test execution cancelled", "test_run_id": test_run_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to cancel test execution: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-runs/{test_run_id}/reset-steps")
async def reset_steps_for_rerun(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Reset all step statuses to 'pending' for re-running without regeneration"""
    try:
        from datetime import datetime, timezone
        
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Get all steps for this test run
        steps = (
            db.query(TestStep)
            .filter(TestStep.test_run_id == test_run_id)
            .order_by(TestStep.step_number)
            .all()
        )
        
        if not steps:
            raise HTTPException(status_code=400, detail="No steps to reset")
        
        # Reset all steps to pending
        for step in steps:
            step.status = "pending"
            step.actual_result = None
            step.error_message = None
            step.execution_time_ms = None
            step.executed_at = None
        
        # Reset test run status
        test_run.status = "pending"
        test_run.started_at = None
        test_run.completed_at = None
        test_run.error_message = None
        
        db.commit()
        
        logger.info(f"Reset {len(steps)} steps for test run {test_run_id} - ready for re-execution")
        
        # Return the reset steps
        step_responses = [
            TestStepResponse(
                id=step.id,
                step_number=step.step_number,
                action=step.action,
                description=step.description,
                selector=step.selector,
                value=step.value,
                url=step.url,
                expected_result=step.expected_result,
                actual_result=step.actual_result,
                status=step.status,
                error_message=step.error_message,
                execution_time_ms=step.execution_time_ms,
                executed_at=step.executed_at,
                test_case_group=step.test_case_group,
                test_case_type=step.test_case_type,
                selenium_code=step.selenium_code,
                language=step.language,
                framework=step.framework,
                browser_type=step.browser_type,
                is_prerequisite=parse_is_prerequisite(step.extra_params),
            )
            for step in steps
        ]
        
        return {
            "message": f"Reset {len(steps)} steps for re-execution",
            "test_run_id": test_run_id,
            "steps_count": len(steps),
            "steps": step_responses
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to reset steps for test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-runs/{test_run_id}/fix-wait-timeouts")
async def fix_wait_timeouts(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Fix wait_time steps that have missing timeout values"""
    import re
    
    try:
        # Get all wait_time steps for this test run
        steps = (
            db.query(TestStep)
            .filter(TestStep.test_run_id == test_run_id)
            .filter(TestStep.action == "wait_time")
            .all()
        )
        
        if not steps:
            return {"message": "No wait_time steps found", "steps_fixed": 0}
        
        steps_fixed = 0
        for step in steps:
            if step.timeout is None:
                # Try to parse timeout from description
                desc = (step.description or "").lower()
                match = re.search(r'wait\s*(?:for\s+)?(\d+)\s*(second|seconds|s|ms|millisecond)?', desc)
                if match:
                    num = int(match.group(1))
                    unit = match.group(2) or 'seconds'
                    if unit in ('ms', 'millisecond'):
                        step.timeout = num
                    else:  # seconds
                        step.timeout = num * 1000
                else:
                    # Default to 1 second
                    step.timeout = 1000
                
                steps_fixed += 1
                logger.info(f"Fixed wait_time step {step.id}: set timeout to {step.timeout}ms")
        
        if steps_fixed > 0:
            db.commit()
        
        return {
            "message": f"Fixed {steps_fixed} wait_time steps with missing timeouts",
            "steps_fixed": steps_fixed,
            "total_wait_steps": len(steps)
        }
        
    except Exception as e:
        logger.error(f"Failed to fix wait timeouts for test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-runs/{test_run_id}/fix-step-statuses")
async def fix_step_statuses(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Fix any steps that are stuck in 'running' status"""
    try:
        from datetime import datetime, timezone
        
        # Get all steps for this test run
        steps = (
            db.query(TestStep)
            .filter(TestStep.test_run_id == test_run_id)
            .order_by(TestStep.step_number)
            .all()
        )
        
        if not steps:
            raise HTTPException(status_code=404, detail="Test run not found or has no steps")
        
        # Fix any steps that are still in "running" status
        steps_updated = 0
        for step in steps:
            if step.status == "running":
                step.status = "failed"
                step.error_message = "Step was interrupted and never completed"
                step.executed_at = datetime.now(timezone.utc)
                steps_updated += 1
        
        if steps_updated > 0:
            db.commit()
            
        return {
            "message": f"Fixed {steps_updated} steps that were stuck in 'running' status",
            "steps_updated": steps_updated,
            "total_steps": len(steps)
        }
        
    except Exception as e:
        logger.error(f"Failed to fix step statuses for test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/test-runs/{test_run_id}")
async def delete_test_run(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Delete a test run and all associated data"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Check if test is currently running
        if test_run.status == "running":
            raise HTTPException(status_code=400, detail="Cannot delete running test. Cancel it first.")

        delete_test_run_cascade(db, test_run_id)
        return {"message": "Test run deleted successfully", "test_run_id": test_run_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete test run: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-runs/{test_run_id}/summary", response_model=TestSummary)
async def get_test_summary(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Get test run summary with results"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
        screenshots = db.query(Screenshot).filter(Screenshot.test_run_id == test_run_id).all()
        
        # Convert steps to response format
        step_responses = [
            TestStepResponse(
                id=step.id,
                step_number=step.step_number,
                action=step.action,
                description=step.description,
                    selector=step.selector,
                    value=step.value,
                    url=step.url,  # URL for goto/navigation actions
                    expected_result=step.expected_result,
                actual_result=step.actual_result,
                status=step.status,
                error_message=step.error_message,
                execution_time_ms=step.execution_time_ms,
                executed_at=step.executed_at,
                # Test case grouping fields
                test_case_group=step.test_case_group,
                test_case_type=step.test_case_type,
                # Selenium-specific fields
                selenium_code=step.selenium_code,
                language=step.language,
                framework=step.framework,
                browser_type=step.browser_type,
            )
            for step in steps
        ]
        
        # Convert screenshots to response format
        screenshot_responses = [
            ScreenshotResponse(
                id=screenshot.id,
                filename=screenshot.filename,
                base64_data=screenshot.base64_data.decode() if screenshot.base64_data else None,
                capture_type=screenshot.capture_type,
                width=screenshot.width,
                height=screenshot.height,
                created_at=screenshot.created_at
            ) for screenshot in screenshots
        ]
        
        # Calculate summary statistics
        total_steps = len(steps)
        passed_steps = len([s for s in steps if s.status == "passed"])
        failed_steps = len([s for s in steps if s.status == "failed"])
        skipped_steps = len([s for s in steps if s.status == "skipped"])
        
        execution_time = 0
        if test_run.started_at and test_run.completed_at:
            execution_time = int((test_run.completed_at - test_run.started_at).total_seconds() * 1000)
        
        success_rate = (passed_steps / total_steps * 100) if total_steps > 0 else 0
        
        test_run_response = TestRunResponse(
            id=test_run.id,
            target_url=test_run.target_url,
            natural_language_prompt=test_run.natural_language_prompt,
            structured_steps=test_run.structured_steps,
            status=test_run.status,
            created_at=test_run.created_at,
            started_at=test_run.started_at,
            completed_at=test_run.completed_at,
            error_message=test_run.error_message,
            steps=step_responses
        )
        
        return TestSummary(
            test_run=test_run_response,
            total_steps=total_steps,
            passed_steps=passed_steps,
            failed_steps=failed_steps,
            skipped_steps=skipped_steps,
            execution_time_ms=execution_time,
            success_rate=round(success_rate, 2),
            screenshots=screenshot_responses
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get test summary: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-runs/{test_run_id}/execution-logs", response_model=List[ExecutionLogResponse])
async def get_test_run_execution_logs(
    test_run_id: int, 
    log_level: str = None,
    step_id: int = None,
    limit: int = 1000,
    db: Session = Depends(get_db)
):
    """Get execution logs for a test run"""
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        query = db.query(ExecutionLog).filter(ExecutionLog.test_run_id == test_run_id)
        
        if log_level:
            query = query.filter(ExecutionLog.log_level == log_level)
        
        if step_id:
            query = query.filter(ExecutionLog.test_step_id == step_id)
        
        logs = query.order_by(ExecutionLog.timestamp.asc()).limit(limit).all()
        return [ExecutionLogResponse.from_orm(log) for log in logs]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get execution logs for test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Reorder endpoint MUST come before /{step_id} endpoint to avoid route conflict
class ReorderRequest(BaseModel):
    step_orders: List[TestStepReorder]


@router.put("/test-runs/{test_run_id}/reorder-steps")
async def reorder_test_steps(
    test_run_id: int,
    payload: ReorderRequest,
    db: Session = Depends(get_db)
):
    """Reorder test steps by updating their step_number"""
    logger.info("========== REORDER ENDPOINT CALLED ==========")
    logger.info(f"test_run_id: {test_run_id}")
    
    try:
        # Body validated by FastAPI/Pydantic
        request_data = payload
        logger.info(f"Pydantic validation successful")
        
        step_orders = request_data.step_orders
        logger.info(f"step_orders: {step_orders}")
        logger.info(f"Number of steps to reorder: {len(step_orders)}")
        
        for i, order in enumerate(step_orders):
            logger.info(f"  Step {i}: step_id={order.step_id}, step_number={order.step_number}")
    
    except Exception as e:
        logger.error(f"Failed to parse request: {e}")
        logger.error(f"Error type: {type(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=400, detail=f"Failed to parse request: {str(e)}")
    
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Update step numbers
        for order_data in step_orders:
            step_id = order_data.step_id
            new_step_number = order_data.step_number
            
            step = db.query(TestStep).filter(
                TestStep.id == step_id,
                TestStep.test_run_id == test_run_id
            ).first()
            
            if step:
                step.step_number = new_step_number
        
        db.commit()
        
        # Return updated steps
        steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
        step_responses = [
            TestStepResponse(
                id=step.id,
                step_number=step.step_number,
                action=step.action,
                description=step.description,
                    selector=step.selector,
                    value=step.value,
                    url=step.url,  # URL for goto/navigation actions
                    expected_result=step.expected_result,
                actual_result=step.actual_result,
                status=step.status,
                error_message=step.error_message,
                execution_time_ms=step.execution_time_ms,
                executed_at=step.executed_at,
                test_case_group=step.test_case_group,
                test_case_type=step.test_case_type,
                selenium_code=step.selenium_code,
                language=step.language,
                framework=step.framework,
                browser_type=step.browser_type,
            )
            for step in steps
        ]
        
        return {"message": "Test steps reordered successfully", "steps": step_responses}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to reorder test steps: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/test-runs/{test_run_id}/steps/{step_id}")
async def update_test_step(
    test_run_id: int,
    step_id: int,
    step_update: TestStepEdit,
    db: Session = Depends(get_db)
):
    """Update a specific test step"""
    logger.debug("update_test_step called: test_run_id=%s step_id=%s", test_run_id, step_id)
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Verify step exists and belongs to this test run
        step = db.query(TestStep).filter(
            TestStep.id == step_id,
            TestStep.test_run_id == test_run_id
        ).first()
        if not step:
            raise HTTPException(status_code=404, detail="Test step not found")
        
        # Update step fields
        update_data = step_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(step, field, value)
        
        db.commit()
        db.refresh(step)
        
        # Return updated step
        return TestStepResponse(
            id=step.id,
            step_number=step.step_number,
            action=step.action,
            description=step.description,
            selector=step.selector,
            value=step.value,
            url=step.url,  # URL for goto/navigation actions
            expected_result=step.expected_result,
            actual_result=step.actual_result,
            status=step.status,
            error_message=step.error_message,
            execution_time_ms=step.execution_time_ms,
            executed_at=step.executed_at,
            test_case_group=step.test_case_group,
            test_case_type=step.test_case_type,
            selenium_code=step.selenium_code,
            language=step.language,
            framework=step.framework,
            browser_type=step.browser_type,
            extra_params=step.extra_params,  # Extra params for gojs_drag, gojs_click, etc.
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update test step: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-runs/{test_run_id}/steps")
async def create_test_step(
    test_run_id: int,
    step_data: TestStepCreateNew,
    db: Session = Depends(get_db)
):
    """Create a new test step"""
    try:
        logger.info(f"Creating new step for test run {test_run_id}: step_number={step_data.step_number}, action={step_data.action}")
        
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Check if step_number is already used - if so, shift all subsequent steps
        existing_step = db.query(TestStep).filter(
            TestStep.test_run_id == test_run_id,
            TestStep.step_number == step_data.step_number
        ).first()
        
        if existing_step:
            logger.info(f"Step number {step_data.step_number} exists, shifting subsequent steps")
            # Shift all steps at or after this step_number (within the same group if applicable)
            steps_to_shift = db.query(TestStep).filter(
                TestStep.test_run_id == test_run_id,
                TestStep.step_number >= step_data.step_number
            ).order_by(TestStep.id.desc()).all()
            
            for step in steps_to_shift:
                step.step_number += 1
            
            db.flush()  # Apply the shifts before creating the new step
        
        # Create new step
        new_step = TestStep(
            test_run_id=test_run_id,
            step_number=step_data.step_number,
            action=step_data.action,
            description=step_data.description,
            selector=step_data.selector,
            value=step_data.value,
            url=step_data.url,  # URL for goto/navigation actions
            timeout=step_data.timeout,  # Timeout for wait actions
            expected_result=step_data.expected_result,
            test_case_group=step_data.test_case_group,
            test_case_type=step_data.test_case_type,
            selenium_code=step_data.selenium_code,
            language=step_data.language,
            framework=step_data.framework,
            browser_type=step_data.browser_type,
            extra_params=step_data.extra_params,  # Extra params for gojs_drag, gojs_click, etc.
            status="pending"
        )
        
        db.add(new_step)
        db.commit()
        db.refresh(new_step)
        
        # Return created step
        return TestStepResponse(
            id=new_step.id,
            step_number=new_step.step_number,
            action=new_step.action,
            description=new_step.description,
            selector=new_step.selector,
            value=new_step.value,
            expected_result=new_step.expected_result,
            actual_result=new_step.actual_result,
            status=new_step.status,
            error_message=new_step.error_message,
            execution_time_ms=new_step.execution_time_ms,
            executed_at=new_step.executed_at,
            test_case_group=new_step.test_case_group,
            test_case_type=new_step.test_case_type,
            selenium_code=new_step.selenium_code,
            language=new_step.language,
            framework=new_step.framework,
            browser_type=new_step.browser_type,
            extra_params=new_step.extra_params,  # Extra params for gojs_drag, gojs_click, etc.
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create test step: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/test-runs/{test_run_id}/steps/{step_id}")
async def delete_test_step(
    test_run_id: int,
    step_id: int,
    db: Session = Depends(get_db)
):
    """Delete a specific test step and renumber remaining steps in one transaction."""
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Verify step exists and belongs to this test run
        step = db.query(TestStep).filter(
            TestStep.id == step_id,
            TestStep.test_run_id == test_run_id
        ).first()
        if not step:
            raise HTTPException(status_code=404, detail="Test step not found")

        deleted_step_number = step.step_number
        raw_group = step.test_case_group
        grouped = bool(raw_group and str(raw_group).strip())

        db.delete(step)
        db.flush()

        # Match frontend semantics: grouped steps only renumber within the same group;
        # ungrouped (null/empty) only renumber other ungrouped steps.
        renumber_filters = [
            TestStep.test_run_id == test_run_id,
            TestStep.step_number > deleted_step_number,
        ]
        if grouped:
            renumber_filters.append(TestStep.test_case_group == raw_group)
        else:
            renumber_filters.append(
                or_(
                    TestStep.test_case_group.is_(None),
                    TestStep.test_case_group == "",
                )
            )

        db.execute(
            update(TestStep)
            .where(*renumber_filters)
            .values(step_number=TestStep.step_number - 1)
        )

        db.commit()

        step_responses = fetch_step_responses(db, test_run_id)
        return {
            "message": "Test step deleted successfully",
            "steps": step_responses,
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete test step: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/test-runs/enable-self-healing-all")
async def enable_self_healing_for_all_runs(
    db: Session = Depends(get_db)
):
    """
    Enable self-healing for ALL existing test runs.
    
    This is a one-time utility endpoint to fix test runs that were created
    before self-healing was enabled by default.
    """
    try:
        # Count runs with self-healing disabled
        disabled_count = db.query(TestRun).filter(
            TestRun.enable_self_healing == False
        ).count()
        
        # Update all test runs to enable self-healing
        updated = db.query(TestRun).filter(
            TestRun.enable_self_healing == False
        ).update({"enable_self_healing": True})
        
        db.commit()
        
        logger.info(f"Enabled self-healing for {updated} test runs")
        
        return {
            "message": f"Self-healing enabled for {updated} test runs",
            "updated_count": updated,
            "previously_disabled": disabled_count
        }
        
    except Exception as e:
        logger.error(f"Failed to enable self-healing: {e}")
        raise HTTPException(status_code=500, detail=str(e))