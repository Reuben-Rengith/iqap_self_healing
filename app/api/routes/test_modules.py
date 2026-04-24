"""
Test Modules API Routes

Reusable test modules that can be referenced by multiple test suites as prerequisites.
Use cases:
- Login module: Shared login steps that multiple tests need
- Setup module: Common setup steps
- Teardown module: Common cleanup steps
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import List, Optional
import logging
from datetime import datetime, UTC

from app.core.database import get_db
from app.models.models import TestModule, TestSuite
from app.schemas.schemas import (
    TestModuleCreate, TestModuleUpdate, TestModuleResponse, TestModuleBrief
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/test-modules", tags=["Test Modules"])


@router.post("", response_model=TestModuleResponse)
async def create_test_module(
    module_data: TestModuleCreate,
    db: Session = Depends(get_db)
):
    """
    Create a new reusable test module.
    
    Modules can be used as prerequisites for test suites. For example, create a
    "Login Module" that can be referenced by multiple test suites that require
    the user to be logged in.
    
    Module types:
    - prerequisite: Run before test suite steps (e.g., login)
    - setup: Initial setup (e.g., navigate to starting page)
    - teardown: Cleanup after test (e.g., logout, reset data)
    - utility: General purpose reusable steps
    """
    try:
        db_module = TestModule(
            name=module_data.name,
            description=module_data.description,
            module_type=module_data.module_type,
            target_url_pattern=module_data.target_url_pattern,
            natural_language_prompt=module_data.natural_language_prompt,
            structured_steps=[step.dict() for step in module_data.structured_steps] if module_data.structured_steps else None,
            parameters=[param.dict() for param in module_data.parameters] if module_data.parameters else None,
            prerequisite_module_ids=module_data.prerequisite_module_ids,  # Module dependencies
            is_active=module_data.is_active,
            is_public=module_data.is_public,
            created_by="system",
        )
        
        db.add(db_module)
        db.commit()
        db.refresh(db_module)
        
        logger.info(f"Created test module '{db_module.name}' with ID {db_module.id}, prerequisites: {module_data.prerequisite_module_ids}")
        
        return _module_to_response(db_module)
        
    except Exception as e:
        logger.error(f"Failed to create test module: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("", response_model=List[TestModuleResponse])
async def get_test_modules(
    skip: int = 0,
    limit: int = 100,
    module_type: Optional[str] = None,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all test modules with optional filtering.
    
    Filter by:
    - module_type: prerequisite, setup, teardown, utility
    - search: Search in name, description, or prompt
    - is_active: Filter by active status
    """
    try:
        query = db.query(TestModule)
        
        # Filter by module type
        if module_type and module_type != "all":
            query = query.filter(TestModule.module_type == module_type)
        
        # Filter by active status
        if is_active is not None:
            query = query.filter(TestModule.is_active == is_active)
        
        # Search in name, description, or prompt
        if search:
            search_term = f"%{search}%"
            query = query.filter(
                or_(
                    TestModule.name.ilike(search_term),
                    TestModule.description.ilike(search_term),
                    TestModule.natural_language_prompt.ilike(search_term)
                )
            )
        
        modules = query.order_by(TestModule.usage_count.desc(), TestModule.name).offset(skip).limit(limit).all()
        
        return [_module_to_response(module) for module in modules]
        
    except Exception as e:
        logger.error(f"Failed to get test modules: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/brief", response_model=List[TestModuleBrief])
async def get_test_modules_brief(
    is_active: Optional[bool] = True,
    db: Session = Depends(get_db)
):
    """
    Get brief list of test modules for selection in UI.
    Returns only essential fields for faster loading.
    """
    try:
        query = db.query(TestModule)
        
        if is_active is not None:
            query = query.filter(TestModule.is_active == is_active)
        
        modules = query.order_by(TestModule.usage_count.desc(), TestModule.name).all()
        
        return [
            TestModuleBrief(
                id=m.id,
                name=m.name,
                description=m.description,
                module_type=m.module_type,
                usage_count=m.usage_count or 0,
                is_active=m.is_active
            ) for m in modules
        ]
        
    except Exception as e:
        logger.error(f"Failed to get test modules brief: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/types")
async def get_module_types():
    """Get all available module types"""
    return {
        "module_types": [
            {"value": "prerequisite", "label": "Prerequisite", "description": "Run before test suite steps (e.g., login, setup user)"},
            {"value": "setup", "label": "Setup", "description": "Initial setup steps (e.g., navigate to page, set preferences)"},
            {"value": "teardown", "label": "Teardown", "description": "Cleanup after test (e.g., logout, reset data)"},
            {"value": "utility", "label": "Utility", "description": "General purpose reusable steps"}
        ]
    }


@router.get("/{module_id}", response_model=TestModuleResponse)
async def get_test_module(
    module_id: int,
    db: Session = Depends(get_db)
):
    """Get a single test module by ID"""
    try:
        module = db.query(TestModule).filter(TestModule.id == module_id).first()
        if not module:
            raise HTTPException(status_code=404, detail="Test module not found")
        
        return _module_to_response(module)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get test module {module_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{module_id}", response_model=TestModuleResponse)
async def update_test_module(
    module_id: int,
    module_update: TestModuleUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing test module"""
    try:
        module = db.query(TestModule).filter(TestModule.id == module_id).first()
        if not module:
            raise HTTPException(status_code=404, detail="Test module not found")
        
        # Update only provided fields
        update_data = module_update.dict(exclude_unset=True)
        
        # Handle structured_steps specially
        if "structured_steps" in update_data and update_data["structured_steps"] is not None:
            update_data["structured_steps"] = [
                step.dict() if hasattr(step, 'dict') else step 
                for step in update_data["structured_steps"]
            ]
        
        # Handle parameters specially
        if "parameters" in update_data and update_data["parameters"] is not None:
            update_data["parameters"] = [
                param.dict() if hasattr(param, 'dict') else param 
                for param in update_data["parameters"]
            ]
        
        for field, value in update_data.items():
            setattr(module, field, value)
        
        module.updated_at = datetime.now(UTC)
        
        db.commit()
        db.refresh(module)
        
        logger.info(f"Updated test module {module_id}")
        
        return _module_to_response(module)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update test module {module_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{module_id}")
async def delete_test_module(
    module_id: int,
    db: Session = Depends(get_db)
):
    """
    Delete a test module.
    
    Warning: This will affect test suites that reference this module as a prerequisite.
    Those suites will no longer have this module as a prerequisite.
    """
    try:
        module = db.query(TestModule).filter(TestModule.id == module_id).first()
        if not module:
            raise HTTPException(status_code=404, detail="Test module not found")
        
        # Find all suites that have any prerequisite_module_ids and check if they use this module
        # We query all suites with non-null prerequisite_module_ids and filter in Python
        # because JSON column queries are database-specific
        all_suites_with_prereqs = db.query(TestSuite).filter(
            TestSuite.prerequisite_module_ids.isnot(None)
        ).all()
        
        suites_using_module = [
            suite for suite in all_suites_with_prereqs 
            if suite.prerequisite_module_ids and module_id in suite.prerequisite_module_ids
        ]
        
        # Remove module reference from all suites that use it
        if suites_using_module:
            for suite in suites_using_module:
                suite.prerequisite_module_ids = [
                    mid for mid in suite.prerequisite_module_ids if mid != module_id
                ]
            db.commit()
        
        db.delete(module)
        db.commit()
        
        logger.info(f"Deleted test module {module_id}")
        
        return {
            "message": "Test module deleted successfully", 
            "id": module_id,
            "suites_affected": suites_using_module
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete test module {module_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{module_id}/usage")
async def get_module_usage(
    module_id: int,
    db: Session = Depends(get_db)
):
    """Get list of test suites that use this module as a prerequisite"""
    try:
        module = db.query(TestModule).filter(TestModule.id == module_id).first()
        if not module:
            raise HTTPException(status_code=404, detail="Test module not found")
        
        # Find suites that have this module in their prerequisites
        # Query all suites with prerequisite_module_ids and filter in Python
        all_suites_with_prereqs = db.query(TestSuite).filter(
            TestSuite.prerequisite_module_ids.isnot(None)
        ).all()
        
        suites = [
            suite for suite in all_suites_with_prereqs 
            if suite.prerequisite_module_ids and module_id in suite.prerequisite_module_ids
        ]
        
        return {
            "module_id": module_id,
            "module_name": module.name,
            "usage_count": module.usage_count or 0,
            "suites_using_module": [
                {
                    "id": suite.id,
                    "name": suite.name,
                    "suite_type": suite.suite_type,
                    "category": suite.category
                } for suite in suites
            ]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get module usage {module_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/from-suite/{suite_id}", response_model=TestModuleResponse)
async def create_module_from_suite(
    suite_id: int,
    module_name: Optional[str] = None,
    module_type: str = "prerequisite",
    db: Session = Depends(get_db)
):
    """
    Create a new test module from an existing test suite.
    
    This allows you to:
    1. Create a test suite (e.g., "Login Test")
    2. Run it to generate steps
    3. Convert it to a reusable module that other suites can use as prerequisite
    
    The module will inherit the suite's:
    - natural_language_prompt (instructions)
    - structured_steps (pre-generated steps)
    - target_url_pattern
    """
    try:
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        # Check if suite has structured steps
        if not suite.structured_steps:
            raise HTTPException(
                status_code=400, 
                detail="Test suite has no generated steps. Run the test first to generate steps, then convert to module."
            )
        
        # Create module from suite
        # IMPORTANT: Copy prerequisite_module_ids so the module knows its dependencies!
        # This prevents duplicate steps when a test suite uses this module along with its prerequisites
        db_module = TestModule(
            name=module_name or f"{suite.name} Module",
            description=f"Created from test suite: {suite.name}",
            module_type=module_type,
            target_url_pattern=suite.target_url_pattern,
            natural_language_prompt=suite.natural_language_prompt,
            structured_steps=suite.structured_steps,  # Copy the pre-generated steps (does NOT include prereq steps)
            prerequisite_module_ids=suite.prerequisite_module_ids,  # Preserve the dependency chain!
            is_active=True,
            is_public=True,
            created_by="system",
        )
        
        db.add(db_module)
        db.commit()
        db.refresh(db_module)
        
        prereq_info = f", with prerequisites: {suite.prerequisite_module_ids}" if suite.prerequisite_module_ids else ""
        logger.info(f"Created module '{db_module.name}' from suite '{suite.name}' with {len(suite.structured_steps)} steps{prereq_info}")
        
        return _module_to_response(db_module)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create module from suite {suite_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{module_id}/sync-from-suite/{suite_id}", response_model=TestModuleResponse)
async def sync_module_from_suite(
    module_id: int,
    suite_id: int,
    db: Session = Depends(get_db)
):
    """
    Sync/update an existing module with the latest steps from a test suite.
    
    Use this when:
    1. You created a module from a test suite
    2. You updated the original test suite with new instructions
    3. You want the module to reflect those changes
    
    This will:
    - Update the module's structured_steps with the suite's latest steps
    - Update the module's natural_language_prompt with the suite's latest prompt
    - Preserve the module's name, type, and other metadata
    """
    try:
        # Get the module
        module = db.query(TestModule).filter(TestModule.id == module_id).first()
        if not module:
            raise HTTPException(status_code=404, detail="Test module not found")
        
        # Get the source suite
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        # Check if suite has structured steps
        if not suite.structured_steps:
            raise HTTPException(
                status_code=400, 
                detail="Test suite has no generated steps. Run the test first to generate steps, then sync to module."
            )
        
        # Track what changed
        old_step_count = len(module.structured_steps) if module.structured_steps else 0
        new_step_count = len(suite.structured_steps)
        
        # Sync the module with suite's latest data
        module.structured_steps = suite.structured_steps
        module.natural_language_prompt = suite.natural_language_prompt
        module.target_url_pattern = suite.target_url_pattern
        module.prerequisite_module_ids = suite.prerequisite_module_ids
        
        db.commit()
        db.refresh(module)
        
        logger.info(
            f"Synced module '{module.name}' (ID: {module_id}) from suite '{suite.name}' (ID: {suite_id}). "
            f"Steps: {old_step_count} → {new_step_count}"
        )
        
        return _module_to_response(module)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to sync module {module_id} from suite {suite_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{module_id}/sync-steps-from-suite/{suite_id}")
async def sync_module_steps_only(
    module_id: int,
    suite_id: int,
    db: Session = Depends(get_db)
):
    """
    Quick sync - only update the module's steps from a suite (not the prompt).
    
    Useful when you've updated the test suite steps but want to keep 
    the module's description and other metadata unchanged.
    """
    try:
        module = db.query(TestModule).filter(TestModule.id == module_id).first()
        if not module:
            raise HTTPException(status_code=404, detail="Test module not found")
        
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        if not suite.structured_steps:
            raise HTTPException(
                status_code=400, 
                detail="Test suite has no generated steps."
            )
        
        old_step_count = len(module.structured_steps) if module.structured_steps else 0
        new_step_count = len(suite.structured_steps)
        
        # Only sync steps
        module.structured_steps = suite.structured_steps
        
        db.commit()
        db.refresh(module)
        
        logger.info(f"Synced steps only for module '{module.name}': {old_step_count} → {new_step_count} steps")
        
        return {
            "success": True,
            "message": f"Module '{module.name}' synced with {new_step_count} steps from suite '{suite.name}'",
            "module_id": module_id,
            "suite_id": suite_id,
            "old_step_count": old_step_count,
            "new_step_count": new_step_count
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to sync module steps: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/from-test-run/{test_run_id}", response_model=TestModuleResponse)
async def create_module_from_test_run(
    test_run_id: int,
    module_name: str,
    module_type: str = "prerequisite",
    db: Session = Depends(get_db)
):
    """
    Create a new test module directly from a test run's generated steps.
    
    This allows you to:
    1. Run a test in Test Runner
    2. Once steps are generated, save them directly as a module
    """
    from app.models.models import TestRun, TestStep
    
    try:
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Get steps from database
        db_steps = db.query(TestStep).filter(
            TestStep.test_run_id == test_run_id
        ).order_by(TestStep.step_number).all()
        
        if not db_steps and not test_run.structured_steps:
            raise HTTPException(
                status_code=400, 
                detail="Test run has no steps. Generate steps first."
            )
        
        # Convert database steps to structured format
        structured_steps = []
        if db_steps:
            for step in db_steps:
                structured_steps.append({
                    "action": step.action,
                    "description": step.description,
                    "selector": step.selector,
                    "value": step.value,
                    "url": step.url,
                    "timeout": step.timeout
                })
        elif test_run.structured_steps:
            structured_steps = test_run.structured_steps
        
        # Create module
        db_module = TestModule(
            name=module_name,
            description=f"Created from test run #{test_run_id}",
            module_type=module_type,
            target_url_pattern=test_run.target_url,
            natural_language_prompt=test_run.natural_language_prompt,
            structured_steps=structured_steps,
            is_active=True,
            is_public=True,
            created_by="system",
        )
        
        db.add(db_module)
        db.commit()
        db.refresh(db_module)
        
        logger.info(f"Created module '{db_module.name}' from test run {test_run_id} with {len(structured_steps)} steps")
        
        return _module_to_response(db_module)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create module from test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _module_to_response(module: TestModule) -> TestModuleResponse:
    """Convert TestModule model to response schema"""
    return TestModuleResponse(
        id=module.id,
        name=module.name,
        description=module.description,
        module_type=module.module_type,
        target_url_pattern=module.target_url_pattern,
        natural_language_prompt=module.natural_language_prompt,
        structured_steps=module.structured_steps,
        parameters=module.parameters,
        prerequisite_module_ids=module.prerequisite_module_ids,  # Include module prerequisites
        is_active=module.is_active,
        is_public=module.is_public,
        created_by=module.created_by,
        usage_count=module.usage_count or 0,
        last_used_at=module.last_used_at,
        created_at=module.created_at,
        updated_at=module.updated_at,
        avg_execution_time_ms=module.avg_execution_time_ms,
        success_rate=module.success_rate or 100
    )
