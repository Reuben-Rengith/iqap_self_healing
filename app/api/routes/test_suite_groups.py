"""
Test Suite Groups API Routes

Group multiple test suites for organization and batch execution.
Use cases:
- "Login Tests" group: All login-related test suites
- "Purchase Flow" group: All suites related to purchase functionality
- "Regression Suite" group: All critical tests to run on each release
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import List, Optional
import logging
from datetime import datetime, UTC
import sys
from pathlib import Path

from app.core.database import get_db
from app.models.models import (
    TestSuiteGroup, TestSuite, TestRun, TestStep, 
    GroupExecutionRun, TestModule
)
from app.schemas.schemas import (
    TestSuiteGroupCreate, TestSuiteGroupUpdate, TestSuiteGroupResponse,
    TestSuiteBrief, GroupSuiteMembershipAdd, GroupSuiteMembershipRemove,
    GroupExecutionRequest, GroupExecutionRunResponse, TestStepStructured
)

# Use new architecture via adapter
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
from adapters import TestExecutorAdapter as TestExecutor
from app.api.routes.websocket import websocket_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/test-suite-groups", tags=["Test Suite Groups"])

test_executor = TestExecutor(websocket_manager)


@router.post("", response_model=TestSuiteGroupResponse)
async def create_test_suite_group(
    group_data: TestSuiteGroupCreate,
    db: Session = Depends(get_db)
):
    """
    Create a new test suite group for organizing and batch-executing test suites.
    
    Group types:
    - feature: Group by feature area
    - regression: Critical tests to run on releases
    - smoke: Basic sanity tests
    - sprint: Tests for a specific sprint
    - release: Tests for a release cycle
    """
    try:
        db_group = TestSuiteGroup(
            name=group_data.name,
            description=group_data.description,
            group_type=group_data.group_type,
            priority=group_data.priority,
            tags=group_data.tags,
            execution_order=group_data.execution_order,
            stop_on_failure=group_data.stop_on_failure,
            default_target_url=group_data.default_target_url,
            shared_module_ids=group_data.shared_module_ids,
            shared_browser_type=group_data.shared_browser_type,
            shared_automation_framework=group_data.shared_automation_framework,
            is_active=True,
            created_by="system",
        )
        
        db.add(db_group)
        db.commit()
        db.refresh(db_group)
        
        # Add initial suites if provided
        if group_data.suite_ids:
            suites = db.query(TestSuite).filter(TestSuite.id.in_(group_data.suite_ids)).all()
            db_group.suites = suites
            db_group.total_suites = len(suites)
            db.commit()
            db.refresh(db_group)
        
        logger.info(f"Created test suite group '{db_group.name}' with ID {db_group.id}")
        
        return _group_to_response(db_group)
        
    except Exception as e:
        logger.error(f"Failed to create test suite group: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("", response_model=List[TestSuiteGroupResponse])
async def get_test_suite_groups(
    skip: int = 0,
    limit: int = 100,
    group_type: Optional[str] = None,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Get all test suite groups with optional filtering"""
    try:
        query = db.query(TestSuiteGroup)
        
        if group_type and group_type != "all":
            query = query.filter(TestSuiteGroup.group_type == group_type)
        
        if is_active is not None:
            query = query.filter(TestSuiteGroup.is_active == is_active)
        
        if search:
            search_term = f"%{search}%"
            query = query.filter(
                or_(
                    TestSuiteGroup.name.ilike(search_term),
                    TestSuiteGroup.description.ilike(search_term)
                )
            )
        
        groups = query.order_by(TestSuiteGroup.priority, TestSuiteGroup.name).offset(skip).limit(limit).all()
        
        return [_group_to_response(group) for group in groups]
        
    except Exception as e:
        logger.error(f"Failed to get test suite groups: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/types")
async def get_group_types():
    """Get all available group types"""
    return {
        "group_types": [
            {"value": "feature", "label": "Feature Group", "description": "Group by feature area (e.g., Login, Purchase)"},
            {"value": "regression", "label": "Regression Group", "description": "Critical tests to run on every release"},
            {"value": "smoke", "label": "Smoke Group", "description": "Basic sanity tests for quick validation"},
            {"value": "sprint", "label": "Sprint Group", "description": "Tests for a specific sprint"},
            {"value": "release", "label": "Release Group", "description": "Tests for a release cycle"}
        ]
    }


@router.get("/{group_id}", response_model=TestSuiteGroupResponse)
async def get_test_suite_group(
    group_id: int,
    db: Session = Depends(get_db)
):
    """Get a single test suite group by ID, including its suites"""
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        return _group_to_response(group, include_suites=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get test suite group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{group_id}", response_model=TestSuiteGroupResponse)
async def update_test_suite_group(
    group_id: int,
    group_update: TestSuiteGroupUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing test suite group"""
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        update_data = group_update.dict(exclude_unset=True)
        
        for field, value in update_data.items():
            setattr(group, field, value)
        
        group.updated_at = datetime.now(UTC)
        
        db.commit()
        db.refresh(group)
        
        logger.info(f"Updated test suite group {group_id}")
        
        return _group_to_response(group, include_suites=True)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update test suite group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{group_id}")
async def delete_test_suite_group(
    group_id: int,
    db: Session = Depends(get_db)
):
    """Delete a test suite group (does not delete the suites themselves)"""
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        db.delete(group)
        db.commit()
        
        logger.info(f"Deleted test suite group {group_id}")
        
        return {"message": "Test suite group deleted successfully", "id": group_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete test suite group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{group_id}/suites")
async def add_suites_to_group(
    group_id: int,
    membership: GroupSuiteMembershipAdd,
    db: Session = Depends(get_db)
):
    """Add test suites to a group"""
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        # Get suites to add
        suites = db.query(TestSuite).filter(TestSuite.id.in_(membership.suite_ids)).all()
        found_ids = [s.id for s in suites]
        
        # Check for missing suites
        missing_ids = set(membership.suite_ids) - set(found_ids)
        if missing_ids:
            raise HTTPException(
                status_code=404, 
                detail=f"Test suites not found: {list(missing_ids)}"
            )
        
        # Add suites to group
        existing_ids = [s.id for s in group.suites]
        added_count = 0
        for suite in suites:
            if suite.id not in existing_ids:
                group.suites.append(suite)
                added_count += 1
        
        group.total_suites = len(group.suites)
        db.commit()
        
        logger.info(f"Added {added_count} suites to group {group_id}")
        
        return {
            "message": f"Added {added_count} suites to group",
            "group_id": group_id,
            "total_suites": group.total_suites
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add suites to group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{group_id}/suites")
async def remove_suites_from_group(
    group_id: int,
    membership: GroupSuiteMembershipRemove,
    db: Session = Depends(get_db)
):
    """Remove test suites from a group"""
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        # Remove suites from group
        removed_count = 0
        for suite in list(group.suites):
            if suite.id in membership.suite_ids:
                group.suites.remove(suite)
                removed_count += 1
        
        group.total_suites = len(group.suites)
        db.commit()
        
        logger.info(f"Removed {removed_count} suites from group {group_id}")
        
        return {
            "message": f"Removed {removed_count} suites from group",
            "group_id": group_id,
            "total_suites": group.total_suites
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to remove suites from group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{group_id}/execute", response_model=GroupExecutionRunResponse)
async def execute_test_suite_group(
    group_id: int,
    execution_request: GroupExecutionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Execute all test suites in a group sequentially.
    
    This creates a group execution run that tracks the execution of all suites.
    Each suite is executed as a separate test run.
    
    If stop_on_failure is True, execution stops when any suite fails.
    """
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        if not group.suites:
            raise HTTPException(status_code=400, detail="No test suites in this group")
        
        # Determine which suites to run
        suites_to_run = group.suites
        if execution_request.suite_ids_to_run:
            suites_to_run = [s for s in group.suites if s.id in execution_request.suite_ids_to_run]
            if not suites_to_run:
                raise HTTPException(status_code=400, detail="None of the specified suites are in this group")
        
        # Create group execution run record
        execution_run = GroupExecutionRun(
            group_id=group_id,
            target_url=execution_request.target_url,
            status="pending",
            total_suites=len(suites_to_run),
            browser_type=execution_request.browser_type or group.shared_browser_type or "chromium",
            automation_framework=execution_request.automation_framework or group.shared_automation_framework or "playwright",
            stop_on_failure=execution_request.stop_on_failure if execution_request.stop_on_failure is not None else group.stop_on_failure,
            triggered_by="system",
            test_run_ids=[]
        )
        
        db.add(execution_run)
        db.commit()
        db.refresh(execution_run)
        
        # Start background task for execution
        background_tasks.add_task(
            _execute_group_in_background,
            execution_run.id,
            [s.id for s in suites_to_run],
            execution_request.target_url,
            execution_run.browser_type,
            execution_run.automation_framework,
            execution_run.stop_on_failure,
            group.shared_module_ids
        )
        
        logger.info(f"Started group execution {execution_run.id} for group {group_id} with {len(suites_to_run)} suites")
        
        # Update group stats
        group.execution_count = (group.execution_count or 0) + 1
        group.last_executed_at = datetime.now(UTC)
        db.commit()
        
        return GroupExecutionRunResponse(
            id=execution_run.id,
            group_id=execution_run.group_id,
            target_url=execution_run.target_url,
            status="pending",
            started_at=None,
            completed_at=None,
            total_suites=execution_run.total_suites,
            passed_suites=0,
            failed_suites=0,
            skipped_suites=0,
            test_run_ids=[],
            browser_type=execution_run.browser_type,
            automation_framework=execution_run.automation_framework,
            stop_on_failure=execution_run.stop_on_failure,
            created_at=execution_run.created_at,
            triggered_by=execution_run.triggered_by
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to execute test suite group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{group_id}/executions", response_model=List[GroupExecutionRunResponse])
async def get_group_execution_history(
    group_id: int,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db)
):
    """Get execution history for a test suite group"""
    try:
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Test suite group not found")
        
        executions = db.query(GroupExecutionRun).filter(
            GroupExecutionRun.group_id == group_id
        ).order_by(GroupExecutionRun.created_at.desc()).offset(skip).limit(limit).all()
        
        return [_execution_to_response(execution) for execution in executions]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get execution history for group {group_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/executions/{execution_id}", response_model=GroupExecutionRunResponse)
async def get_group_execution_run(
    execution_id: int,
    db: Session = Depends(get_db)
):
    """Get details of a specific group execution run"""
    try:
        execution = db.query(GroupExecutionRun).filter(GroupExecutionRun.id == execution_id).first()
        if not execution:
            raise HTTPException(status_code=404, detail="Execution run not found")
        
        return _execution_to_response(execution)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get execution run {execution_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def _execute_group_in_background(
    execution_run_id: int,
    suite_ids: List[int],
    target_url: str,
    browser_type: str,
    automation_framework: str,
    stop_on_failure: bool,
    shared_module_ids: Optional[List[int]]
):
    """Background task to execute all suites in a group sequentially"""
    from app.core.database import SessionLocal
    
    db = SessionLocal()
    try:
        execution_run = db.query(GroupExecutionRun).filter(GroupExecutionRun.id == execution_run_id).first()
        if not execution_run:
            logger.error(f"Execution run {execution_run_id} not found")
            return
        
        execution_run.status = "running"
        execution_run.started_at = datetime.now(UTC)
        db.commit()
        
        test_run_results = []
        passed = 0
        failed = 0
        skipped = 0
        
        # Get shared modules if any
        shared_steps = []
        shared_prompts = []
        if shared_module_ids:
            modules = db.query(TestModule).filter(TestModule.id.in_(shared_module_ids)).all()
            for module in modules:
                if module.structured_steps:
                    # Module has pre-generated steps - use them
                    shared_steps.extend(module.structured_steps)
                elif module.natural_language_prompt:
                    # Module only has instructions - will be combined with suite prompt
                    shared_prompts.append(f"[PREREQUISITE - {module.name}]: {module.natural_language_prompt}")
        
        for suite_id in suite_ids:
            suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
            if not suite:
                logger.warning(f"Suite {suite_id} not found, skipping")
                skipped += 1
                test_run_results.append({
                    "suite_id": suite_id,
                    "test_run_id": None,
                    "status": "skipped",
                    "error": "Suite not found"
                })
                continue
            
            # Combine steps: shared modules + suite prerequisites + suite steps
            all_steps = []
            combined_prompts = list(shared_prompts)  # Start with shared module prompts
            
            # Add shared module steps
            all_steps.extend(shared_steps)
            
            # Add suite-specific prerequisite module steps/prompts
            if suite.prerequisite_module_ids:
                prereq_modules = db.query(TestModule).filter(
                    TestModule.id.in_(suite.prerequisite_module_ids)
                ).all()
                for prereq in prereq_modules:
                    if prereq.structured_steps:
                        # Module has pre-generated steps - use them
                        all_steps.extend(prereq.structured_steps)
                    elif prereq.natural_language_prompt:
                        # Module only has instructions - combine with suite prompt
                        combined_prompts.append(f"[PREREQUISITE - {prereq.name}]: {prereq.natural_language_prompt}")
            
            # Add suite's own steps
            if suite.structured_steps:
                all_steps.extend(suite.structured_steps)
            
            # Build the final prompt:
            # If there are prerequisite prompts without steps, combine them with suite prompt
            # This way AI will generate steps for: login first, then the main test
            final_prompt = suite.natural_language_prompt
            if combined_prompts:
                prerequisite_instructions = "\n\n".join(combined_prompts)
                final_prompt = f"""IMPORTANT: Execute the following prerequisite steps FIRST, then the main test.

{prerequisite_instructions}

[MAIN TEST - {suite.name}]: {suite.natural_language_prompt}"""
                logger.info(f"Combined prompt with {len(combined_prompts)} prerequisite module(s)")
            
            # Create test run for this suite
            test_run = TestRun(
                target_url=target_url,
                natural_language_prompt=final_prompt,
                structured_steps=all_steps if all_steps else None,  # Only set if we have pre-generated steps
                status="pending",
                automation_framework=automation_framework,
                browser_type=browser_type
            )
            db.add(test_run)
            db.commit()
            db.refresh(test_run)
            
            # Create test steps
            import json
            for i, step_data in enumerate(all_steps):
                step = TestStepStructured(**step_data) if isinstance(step_data, dict) else step_data
                
                # Collect extra parameters that aren't stored in standard fields
                # This preserves source_identifier, target_identifier, source_type, target_type for gojs_drag, etc.
                standard_fields = {'action', 'description', 'selector', 'value', 'url', 'timeout', 
                                   'text', 'test_case_group', 'test_case_type', 'expected_result', 'duration'}
                if isinstance(step_data, dict):
                    extra_params = {k: v for k, v in step_data.items() if k not in standard_fields and v is not None}
                else:
                    extra_params = {}
                
                db_step = TestStep(
                    test_run_id=test_run.id,
                    step_number=i + 1,
                    action=step.action if hasattr(step, 'action') else step_data.get('action'),
                    description=step.description if hasattr(step, 'description') else step_data.get('description'),
                    selector=step.selector if hasattr(step, 'selector') else step_data.get('selector'),
                    value=step.value if hasattr(step, 'value') else step_data.get('value'),
                    url=step.url if hasattr(step, 'url') else step_data.get('url'),
                    timeout=step.timeout if hasattr(step, 'timeout') else step_data.get('timeout'),
                    extra_params=json.dumps(extra_params) if extra_params else None,  # Store all extra params
                    status="pending"
                )
                db.add(db_step)
            db.commit()
            
            # Update suite usage
            suite.usage_count = (suite.usage_count or 0) + 1
            suite.last_used_at = datetime.now(UTC)
            db.commit()
            
            # Execute the test run
            try:
                await test_executor.execute_test_run(test_run.id, db)
                
                # Refresh to get updated status
                db.refresh(test_run)
                
                if test_run.status == "completed":
                    passed += 1
                    test_run_results.append({
                        "suite_id": suite_id,
                        "suite_name": suite.name,
                        "test_run_id": test_run.id,
                        "status": "passed"
                    })
                else:
                    failed += 1
                    test_run_results.append({
                        "suite_id": suite_id,
                        "suite_name": suite.name,
                        "test_run_id": test_run.id,
                        "status": "failed",
                        "error": test_run.error_message
                    })
                    
                    if stop_on_failure:
                        # Skip remaining suites
                        remaining = len(suite_ids) - len(test_run_results)
                        skipped += remaining
                        for remaining_id in suite_ids[len(test_run_results):]:
                            test_run_results.append({
                                "suite_id": remaining_id,
                                "test_run_id": None,
                                "status": "skipped",
                                "error": "Skipped due to previous failure"
                            })
                        break
                        
            except Exception as e:
                failed += 1
                test_run_results.append({
                    "suite_id": suite_id,
                    "suite_name": suite.name,
                    "test_run_id": test_run.id,
                    "status": "failed",
                    "error": str(e)
                })
                
                if stop_on_failure:
                    remaining = len(suite_ids) - len(test_run_results)
                    skipped += remaining
                    break
        
        # Update execution run with results
        execution_run.status = "completed" if failed == 0 else "failed"
        execution_run.completed_at = datetime.now(UTC)
        execution_run.passed_suites = passed
        execution_run.failed_suites = failed
        execution_run.skipped_suites = skipped
        execution_run.test_run_ids = test_run_results
        
        # Update group status
        group = db.query(TestSuiteGroup).filter(TestSuiteGroup.id == execution_run.group_id).first()
        if group:
            group.last_execution_status = "passed" if failed == 0 else ("partial" if passed > 0 else "failed")
        
        db.commit()
        
        logger.info(f"Completed group execution {execution_run_id}: {passed} passed, {failed} failed, {skipped} skipped")
        
    except Exception as e:
        logger.error(f"Error executing group {execution_run_id}: {e}")
        execution_run = db.query(GroupExecutionRun).filter(GroupExecutionRun.id == execution_run_id).first()
        if execution_run:
            execution_run.status = "failed"
            execution_run.completed_at = datetime.now(UTC)
            db.commit()
    finally:
        db.close()


def _group_to_response(group: TestSuiteGroup, include_suites: bool = False) -> TestSuiteGroupResponse:
    """Convert TestSuiteGroup model to response schema"""
    suites_brief = None
    if include_suites and group.suites:
        suites_brief = [
            TestSuiteBrief(
                id=s.id,
                name=s.name,
                description=s.description,
                suite_type=s.suite_type,
                category=s.category,
                usage_count=s.usage_count or 0
            ) for s in group.suites
        ]
    
    return TestSuiteGroupResponse(
        id=group.id,
        name=group.name,
        description=group.description,
        group_type=group.group_type,
        priority=group.priority,
        tags=group.tags,
        execution_order=group.execution_order,
        stop_on_failure=group.stop_on_failure,
        default_target_url=group.default_target_url,
        shared_module_ids=group.shared_module_ids,
        shared_browser_type=group.shared_browser_type,
        shared_automation_framework=group.shared_automation_framework,
        is_active=group.is_active,
        created_by=group.created_by,
        created_at=group.created_at,
        updated_at=group.updated_at,
        total_suites=group.total_suites or len(group.suites) if group.suites else 0,
        last_executed_at=group.last_executed_at,
        last_execution_status=group.last_execution_status,
        execution_count=group.execution_count or 0,
        suites=suites_brief
    )


def _execution_to_response(execution: GroupExecutionRun) -> GroupExecutionRunResponse:
    """Convert GroupExecutionRun model to response schema"""
    return GroupExecutionRunResponse(
        id=execution.id,
        group_id=execution.group_id,
        target_url=execution.target_url,
        status=execution.status,
        started_at=execution.started_at,
        completed_at=execution.completed_at,
        total_suites=execution.total_suites,
        passed_suites=execution.passed_suites or 0,
        failed_suites=execution.failed_suites or 0,
        skipped_suites=execution.skipped_suites or 0,
        test_run_ids=execution.test_run_ids,
        browser_type=execution.browser_type,
        automation_framework=execution.automation_framework,
        stop_on_failure=execution.stop_on_failure,
        created_at=execution.created_at,
        triggered_by=execution.triggered_by
    )
