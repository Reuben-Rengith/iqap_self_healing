from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from typing import List, Optional
import logging
from datetime import datetime, UTC
import sys
from pathlib import Path

from app.core.database import get_db
from app.models.models import TestSuite, TestRun, TestStep
from app.schemas.schemas import (
    TestSuiteCreate, TestSuiteResponse, TestSuiteUpdate, 
    TestSuiteUsage, TestRunCreate, TestRunResponse, TestStepResponse
)
# Use new architecture via adapter
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
from adapters import TestExecutorAdapter as TestExecutor
from app.services.websocket_manager import WebSocketManager

logger = logging.getLogger(__name__)

router = APIRouter()

# Import shared services
from app.api.routes.websocket import websocket_manager
test_executor = TestExecutor(websocket_manager)


def collect_prerequisite_steps_recursive(
    module_ids: List[int],
    db: Session,
    visited_module_ids: set = None,
    depth: int = 0
) -> tuple[List[dict], List[str]]:
    """
    Recursively collect steps from prerequisite modules, with deduplication.
    
    This function handles the case where:
    - Module A (login) has steps [L1, L2, L3]
    - Module B (env_selection) depends on Module A and has steps [E1, E2]
    - A test suite uses Module B as prerequisite
    
    The function will:
    1. First recursively collect Module A's steps (Module B's dependency)
    2. Then collect Module B's own steps
    3. Deduplicate to avoid running login twice if both A and B are prerequisites
    
    Returns:
        tuple: (list of steps, list of prompt parts for AI generation)
    """
    from app.models.models import TestModule
    
    if visited_module_ids is None:
        visited_module_ids = set()
    
    # No hard depth cap needed — circular dependency protection is handled by
    # the visited_module_ids set (a module is marked visited before its own
    # prerequisites are processed, so cycles can never cause infinite recursion).
    
    all_steps = []
    combined_prompts = []
    
    if not module_ids:
        return all_steps, combined_prompts
    
    # Fetch all requested modules
    modules = db.query(TestModule).filter(TestModule.id.in_(module_ids)).all()
    
    # Create a map for ordering
    module_map = {m.id: m for m in modules}
    
    # Process modules in the order they were specified
    for module_id in module_ids:
        if module_id in visited_module_ids:
            logger.info(f"{'  ' * depth}Skipping already-loaded module ID {module_id} (deduplication)")
            continue
        
        module = module_map.get(module_id)
        if not module:
            logger.warning(f"{'  ' * depth}Module ID {module_id} not found")
            continue
        
        # Mark as visited BEFORE processing to prevent circular dependencies
        visited_module_ids.add(module_id)
        
        logger.info(f"{'  ' * depth} Processing module '{module.name}' (ID: {module_id})")
        
        # First, recursively load this module's own prerequisites
        if module.prerequisite_module_ids:
            logger.info(f"{'  ' * depth}  Module has prerequisites: {module.prerequisite_module_ids}")
            nested_steps, nested_prompts = collect_prerequisite_steps_recursive(
                module.prerequisite_module_ids,
                db,
                visited_module_ids,
                depth + 1
            )
            all_steps.extend(nested_steps)
            combined_prompts.extend(nested_prompts)
        
        # Then add this module's own steps
        if module.structured_steps:
            all_steps.extend(module.structured_steps)
            logger.info(f"{'  ' * depth}  Added {len(module.structured_steps)} steps from module '{module.name}'")
        elif module.natural_language_prompt:
            # Module only has instructions - will need AI generation
            combined_prompts.append(f"[PREREQUISITE - {module.name}]: {module.natural_language_prompt}")
            logger.info(f"{'  ' * depth}  Added prompt from module '{module.name}' for AI generation")
        
        # Update module usage stats
        module.usage_count = (module.usage_count or 0) + 1
        from datetime import datetime, UTC
        module.last_used_at = datetime.now(UTC)
    
    return all_steps, combined_prompts

@router.post("/test-suites", response_model=TestSuiteResponse)
async def create_test_suite(
    suite_data: TestSuiteCreate,
    db: Session = Depends(get_db)
):
    """Create a new test suite with optional prerequisite modules"""
    try:
        db_suite = TestSuite(
            name=suite_data.name,
            description=suite_data.description,
            suite_type=suite_data.suite_type,
            category=suite_data.category,
            tags=suite_data.tags,
            target_url_pattern=suite_data.target_url_pattern,
            natural_language_prompt=suite_data.natural_language_prompt,
            structured_steps=[step.dict() for step in suite_data.structured_steps] if suite_data.structured_steps else None,
            is_public=suite_data.is_public,
            prerequisite_module_ids=suite_data.prerequisite_module_ids,
            stop_on_failure=suite_data.stop_on_failure,  # None = inherit from global
            created_by="system",  # TODO: Add user authentication
        )
        
        db.add(db_suite)
        db.commit()
        db.refresh(db_suite)
        
        logger.info(f"Created test suite '{db_suite.name}' with ID {db_suite.id}, prerequisites: {suite_data.prerequisite_module_ids}")
        
        return TestSuiteResponse(
            id=db_suite.id,
            name=db_suite.name,
            description=db_suite.description,
            suite_type=db_suite.suite_type,
            category=db_suite.category,
            tags=db_suite.tags or [],
            target_url_pattern=db_suite.target_url_pattern,
            natural_language_prompt=db_suite.natural_language_prompt,
            structured_steps=db_suite.structured_steps,
            is_public=db_suite.is_public,
            created_by=db_suite.created_by,
            usage_count=db_suite.usage_count,
            last_used_at=db_suite.last_used_at,
            created_at=db_suite.created_at,
            updated_at=db_suite.updated_at,
            prerequisite_module_ids=db_suite.prerequisite_module_ids,
            stop_on_failure=db_suite.stop_on_failure
        )
        
    except Exception as e:
        logger.error(f"Failed to create test suite: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-suites", response_model=List[TestSuiteResponse])
async def get_test_suites(
    skip: int = 0,
    limit: int = 100,
    suite_type: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    tags: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get all test suites with optional filtering"""
    try:
        query = db.query(TestSuite)
        
        # Filter by suite type
        if suite_type and suite_type != "all":
            query = query.filter(TestSuite.suite_type == suite_type)
        
        # Filter by category
        if category and category != "all":
            query = query.filter(TestSuite.category == category)
        
        # Search in name, description, or prompt
        if search:
            search_term = f"%{search}%"
            query = query.filter(
                or_(
                    TestSuite.name.ilike(search_term),
                    TestSuite.description.ilike(search_term),
                    TestSuite.natural_language_prompt.ilike(search_term)
                )
            )
        
        # Filter by tags
        if tags:
            tag_list = [tag.strip() for tag in tags.split(",")]
            for tag in tag_list:
                query = query.filter(TestSuite.tags.contains([tag]))
        
        suites = query.order_by(TestSuite.updated_at.desc()).offset(skip).limit(limit).all()
        
        return [
            TestSuiteResponse(
                id=suite.id,
                name=suite.name,
                description=suite.description,
                suite_type=suite.suite_type,
                category=suite.category,
                tags=suite.tags or [],
                target_url_pattern=suite.target_url_pattern,
                natural_language_prompt=suite.natural_language_prompt,
                structured_steps=suite.structured_steps,
                is_public=suite.is_public,
                created_by=suite.created_by,
                usage_count=suite.usage_count,
                last_used_at=suite.last_used_at,
                created_at=suite.created_at,
                updated_at=suite.updated_at,
                prerequisite_module_ids=suite.prerequisite_module_ids,
                stop_on_failure=suite.stop_on_failure
            ) for suite in suites
        ]
        
    except Exception as e:
        logger.error(f"Failed to get test suites: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-suites/types")
async def get_suite_types():
    """Get all available test suite types"""
    return {
        "suite_types": [
            {"value": "regression", "label": "Regression Suite", "description": "Tests to ensure existing functionality still works"},
            {"value": "feature", "label": "Feature Suite", "description": "Tests for new features and functionality"},
            {"value": "smoke", "label": "Smoke Suite", "description": "Basic tests to verify system stability"},
            {"value": "integration", "label": "Integration Suite", "description": "Tests for system integration and workflows"},
            {"value": "e2e", "label": "End-to-End Suite", "description": "Complete user journey tests"},
            {"value": "api", "label": "API Suite", "description": "Backend API testing scenarios"}
        ]
    }

@router.get("/test-suites/tags")
async def get_test_suite_tags(db: Session = Depends(get_db)):
    """Get all unique tags from test suites"""
    try:
        # Get all test suites
        suites = db.query(TestSuite).all()
        
        # Extract all tags from all suites
        all_tags = set()
        for suite in suites:
            if suite.tags:
                all_tags.update(suite.tags)
        
        # Convert to sorted list
        tags_list = sorted(list(all_tags))
        
        return {"tags": tags_list}
        
    except Exception as e:
        logger.error(f"Failed to get test suite tags: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-suites/categories")
async def get_test_suite_categories(db: Session = Depends(get_db)):
    """Get all unique categories from test suites"""
    try:
        # Get all distinct categories from test suites
        suites = db.query(TestSuite).all()
        
        # Extract all unique categories
        categories = set()
        for suite in suites:
            if suite.category:
                categories.add(suite.category)
        
        # Convert to sorted list
        categories_list = sorted(list(categories))
        
        return {"categories": categories_list}
        
    except Exception as e:
        logger.error(f"Failed to get test suite categories: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test-suites/{suite_id}/use", response_model=TestRunResponse)
async def use_test_suite(
    suite_id: int,
    usage_data: TestSuiteUsage,
    db: Session = Depends(get_db)
):
    """Create a new test run from a test suite, including prerequisite modules"""
    from app.models.models import TestModule
    
    try:
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        # Process prerequisite modules RECURSIVELY with DEDUPLICATION
        # This handles cases like:
        # - Login module (steps: L1, L2)
        # - EnvSelection module (depends on Login, steps: E1, E2)
        # - Suite uses EnvSelection -> should get: L1, L2, E1, E2 (login only once!)
        all_steps = []
        combined_prompts = []
        prereq_step_count = 0  # Track how many prerequisite steps for frontend
        
        if suite.prerequisite_module_ids:
            logger.info(f"Loading prerequisites for suite '{suite.name}': {suite.prerequisite_module_ids}")
            prereq_steps, prereq_prompts = collect_prerequisite_steps_recursive(
                suite.prerequisite_module_ids,
                db,
                visited_module_ids=set()  # Fresh set for this suite
            )
            # Mark each prerequisite step so frontend can distinguish them when saving back
            for step in prereq_steps:
                if isinstance(step, dict):
                    step['is_prerequisite'] = True
                all_steps.append(step)
            prereq_step_count = len(prereq_steps)
            combined_prompts.extend(prereq_prompts)
            logger.info(f"Loaded {prereq_step_count} total prerequisite steps (deduplicated)")
        
        # Add suite's own steps if they exist (NOT marked as prerequisite)
        if suite.structured_steps:
            for step in suite.structured_steps:
                if isinstance(step, dict):
                    # Ensure suite's own steps are NOT marked as prerequisite
                    step_copy = {**step}
                    step_copy['is_prerequisite'] = False
                    all_steps.append(step_copy)
                else:
                    all_steps.append(step)
        
        # Build the final prompt
        final_prompt = suite.natural_language_prompt
        if combined_prompts:
            prerequisite_instructions = "\n\n".join(combined_prompts)
            final_prompt = f"""IMPORTANT: Execute the following prerequisite steps FIRST, then the main test.

{prerequisite_instructions}

[MAIN TEST - {suite.name}]: {suite.natural_language_prompt}"""
            logger.info(f"Combined prompt with {len(combined_prompts)} prerequisite module(s) for AI generation")
        
        # Create new test run from suite
        db_test_run = TestRun(
            target_url=usage_data.target_url,
            natural_language_prompt=final_prompt,
            structured_steps=all_steps if all_steps else None,  # Only set if we have pre-generated steps
            status="pending"
        )
        
        db.add(db_test_run)
        db.commit()
        db.refresh(db_test_run)
        
        # Link test run to test suite so self-healing can update suite steps
        suite.test_runs.append(db_test_run)
        db.commit()
        
        # Create database records for each step if we have pre-generated steps
        if all_steps:
            from app.schemas.schemas import TestStepStructured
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
                
                # Ensure is_prerequisite is included
                is_prerequisite = step_data.get('is_prerequisite', False) if isinstance(step_data, dict) else False
                extra_params['is_prerequisite'] = is_prerequisite
                
                db_step = TestStep(
                    test_run_id=db_test_run.id,
                    step_number=i + 1,
                    action=step.action if hasattr(step, 'action') else step_data.get('action'),
                    description=step.description if hasattr(step, 'description') else step_data.get('description'),
                    selector=step.selector if hasattr(step, 'selector') else step_data.get('selector'),
                    value=step.value if hasattr(step, 'value') else step_data.get('value'),
                    url=step.url if hasattr(step, 'url') else step_data.get('url'),
                    timeout=step.timeout if hasattr(step, 'timeout') else step_data.get('timeout'),
                    extra_params=json.dumps(extra_params) if extra_params else None,  # Store all extra params including is_prerequisite
                    status="pending"
                )
                db.add(db_step)
            
            db.commit()
        
        # Update suite usage statistics
        suite.usage_count += 1
        suite.last_used_at = datetime.now(UTC)
        
        db.commit()
        
        logger.info(f"Created test run {db_test_run.id} from test suite {suite_id}")
        
        # Get the created steps for the response
        steps = db.query(TestStep).filter(TestStep.test_run_id == db_test_run.id).order_by(TestStep.step_number).all()
        
        def parse_is_prerequisite(extra_params_str):
            """Parse is_prerequisite flag from extra_params JSON string"""
            if extra_params_str:
                try:
                    extra = json.loads(extra_params_str)
                    return extra.get('is_prerequisite', False)
                except (json.JSONDecodeError, TypeError):
                    return False
            return False
        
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
                is_prerequisite=parse_is_prerequisite(step.extra_params)
            ) for step in steps
        ]
        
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
            steps=step_responses
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to use test suite: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-suites/{suite_id}", response_model=TestSuiteResponse)
async def get_test_suite(
    suite_id: int,
    db: Session = Depends(get_db)
):
    """Get a single test suite by ID"""
    try:
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        return TestSuiteResponse(
            id=suite.id,
            name=suite.name,
            description=suite.description,
            suite_type=suite.suite_type,
            category=suite.category,
            tags=suite.tags or [],
            target_url_pattern=suite.target_url_pattern,
            natural_language_prompt=suite.natural_language_prompt,
            structured_steps=suite.structured_steps,
            is_public=suite.is_public,
            created_by=suite.created_by,
            usage_count=suite.usage_count,
            last_used_at=suite.last_used_at,
            created_at=suite.created_at,
            updated_at=suite.updated_at,
            prerequisite_module_ids=suite.prerequisite_module_ids,
            stop_on_failure=suite.stop_on_failure
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get test suite {suite_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/test-suites/{suite_id}", response_model=TestSuiteResponse)
async def update_test_suite(
    suite_id: int,
    suite_update: TestSuiteUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing test suite"""
    try:
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        # Update only provided fields
        update_data = suite_update.dict(exclude_unset=True)
        
        # Handle structured_steps specially - convert to dict if needed
        if "structured_steps" in update_data and update_data["structured_steps"] is not None:
            update_data["structured_steps"] = [
                step.dict() if hasattr(step, 'dict') else step 
                for step in update_data["structured_steps"]
            ]
        
        for field, value in update_data.items():
            setattr(suite, field, value)
        
        suite.updated_at = datetime.now(UTC)
        
        db.commit()
        db.refresh(suite)
        
        logger.info(f"Updated test suite {suite_id} with fields: {list(update_data.keys())}")
        
        return TestSuiteResponse(
            id=suite.id,
            name=suite.name,
            description=suite.description,
            suite_type=suite.suite_type,
            category=suite.category,
            tags=suite.tags or [],
            target_url_pattern=suite.target_url_pattern,
            natural_language_prompt=suite.natural_language_prompt,
            structured_steps=suite.structured_steps,
            is_public=suite.is_public,
            created_by=suite.created_by,
            usage_count=suite.usage_count,
            last_used_at=suite.last_used_at,
            created_at=suite.created_at,
            updated_at=suite.updated_at,
            prerequisite_module_ids=suite.prerequisite_module_ids,
            stop_on_failure=suite.stop_on_failure
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update test suite {suite_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/test-suites/{suite_id}")
async def delete_test_suite(
    suite_id: int,
    db: Session = Depends(get_db)
):
    """Delete a test suite"""
    try:
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        db.delete(suite)
        db.commit()
        
        logger.info(f"Deleted test suite {suite_id}")
        
        return {"message": "Test suite deleted successfully", "id": suite_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete test suite {suite_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/test-suites/{suite_id}/generate-steps")
async def generate_and_save_suite_steps(
    suite_id: int,
    target_url: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Generate steps for a test suite's natural_language_prompt and save them.
    
    ENHANCED LOGIC:
    1. Opens a browser
    2. Executes prerequisite module steps (e.g., login) if any
    3. Detects dialog-triggering actions in instructions
    4. Opens dialogs/dropdowns to reveal hidden elements
    5. Scrapes the DOM with dialogs open
    6. Generates steps with accurate selectors
    7. Saves them to the suite
    
    This is useful when:
    1. You created a suite with instructions but no generated steps
    2. You want to pre-generate steps to avoid LLM calls during execution
    3. You want to update/regenerate steps after editing instructions
    
    The generated steps will be saved to the suite's structured_steps field.
    Prerequisite module steps are NOT included - only the suite's own steps.
    """
    from app.models.models import TestModule
    import asyncio
    import re
    
    def detect_multi_step_login(prompt: str, target_url: str = "", current_url: str = "") -> dict:
        """
        Detect multi-step login patterns in the prompt AND URL.
        Returns metadata about the detected login flow.
        
        Multi-step login patterns:
        - "enter username... click continue... enter password... click continue"
        - SAP, Microsoft, Google login flows
        
        Also checks the target URL and current page URL for SSO provider indicators.
        """
        prompt_lower = prompt.lower()
        target_url_lower = target_url.lower() if target_url else ""
        current_url_lower = current_url.lower() if current_url else ""
        
        # Keywords indicating multi-step login
        has_username = any(kw in prompt_lower for kw in ['username', 'user name', 'email', 'login name'])
        has_password = any(kw in prompt_lower for kw in ['password', 'pass word', 'pwd'])
        has_continue = any(kw in prompt_lower for kw in ['continue', 'next', 'proceed'])
        
        # Pattern: mentions both username and password with continue/next between them
        is_multi_step = has_username and has_password and has_continue
        
        # Check for specific SSO providers - check BOTH prompt AND URLs!
        # This ensures SAP login is detected even if user doesn't mention "SAP" in prompt
        is_sap_login = (
            'sap' in prompt_lower or 
            'accounts.sap.com' in prompt_lower or
            'accounts.sap.com' in target_url_lower or
            'accounts.sap.com' in current_url_lower or
            '.sap.com' in target_url_lower or
            '.sap.com' in current_url_lower or
            'papm.cloud.sap' in target_url_lower or
            'papm.cloud.sap' in current_url_lower
        )
        is_microsoft_login = (
            'microsoft' in prompt_lower or 
            'azure' in prompt_lower or
            'login.microsoftonline.com' in target_url_lower or
            'login.microsoftonline.com' in current_url_lower or
            'login.live.com' in target_url_lower
        )
        is_google_login = (
            'google' in prompt_lower or 
            'gmail' in prompt_lower or
            'accounts.google.com' in target_url_lower or
            'accounts.google.com' in current_url_lower
        )
        
        return {
            "is_multi_step_login": is_multi_step or is_sap_login or is_microsoft_login or is_google_login,
            "detected_provider": (
                "sap" if is_sap_login else
                "microsoft" if is_microsoft_login else
                "google" if is_google_login else
                "generic" if is_multi_step else None
            ),
            "has_username": has_username,
            "has_password": has_password,
            "has_continue": has_continue
        }
    
    def detect_dialog_triggers(prompt: str) -> list:
        """
        Detect actions in the prompt that would reveal dialogs/dropdowns.
        Returns list of (action_description, selector_hint) tuples.
        """
        triggers = []
        prompt_lower = prompt.lower()
        
        # Pattern: "Click the Add button" or "Click Add button"
        add_patterns = [
            (r"click\s+(?:the\s+)?add\s+button", "[title='Add']"),
            (r"click\s+(?:on\s+)?(?:the\s+)?add\s+(?:button|icon)", "[title='Add']"),
            (r"click\s+(?:the\s+)?create\s+button", "[title='Create']"),
            (r"click\s+(?:the\s+)?new\s+button", "[title='New']"),
        ]
        
        for pattern, selector in add_patterns:
            if re.search(pattern, prompt_lower):
                triggers.append(("click_add", selector))
                break
        
        # Pattern: "Select the Node option" or "Select Node from dropdown"
        node_patterns = [
            (r"select\s+(?:the\s+)?node\s+option", "[data-test-id='create-node-option']"),
            (r"select\s+node\s+from", "[data-test-id='create-node-option']"),
            (r"choose\s+(?:the\s+)?node\s+option", "[data-test-id='create-node-option']"),
        ]
        
        for pattern, selector in node_patterns:
            if re.search(pattern, prompt_lower):
                triggers.append(("select_node", selector))
                break
        
        # Pattern: "In the Add Node dialog" or "Add Node dialog"
        if re.search(r"add\s+node\s+dialog|node\s+dialog", prompt_lower):
            if ("click_add", "[title='Add']") not in triggers:
                triggers.append(("click_add", "[title='Add']"))
            if ("select_node", "[data-test-id='create-node-option']") not in triggers:
                triggers.append(("select_node", "[data-test-id='create-node-option']"))
        
        # Pattern: "In the Add Environment dialog"
        if re.search(r"add\s+environment\s+dialog|environment\s+dialog", prompt_lower):
            if ("click_add", "[title='Add']") not in triggers:
                triggers.append(("click_add", "[title='Add']"))
            triggers.append(("select_env", "[data-test-id='create-env-option']"))
        
        return triggers
    
    try:
        suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
        if not suite:
            raise HTTPException(status_code=404, detail="Test suite not found")
        
        if not suite.natural_language_prompt:
            raise HTTPException(
                status_code=400, 
                detail="Test suite has no instructions (natural_language_prompt). Add instructions first."
            )
        
        logger.info(f"Generating steps for suite '{suite.name}' with prompt: {suite.natural_language_prompt[:100]}...")
        
        # Step 1: Get prerequisite modules RECURSIVELY with DEDUPLICATION
        # This handles nested module dependencies properly
        prereq_steps = []
        if suite.prerequisite_module_ids:
            logger.info(f"Loading prerequisites for suite '{suite.name}': {suite.prerequisite_module_ids}")
            prereq_steps, prereq_prompts = collect_prerequisite_steps_recursive(
                suite.prerequisite_module_ids,
                db,
                visited_module_ids=set()  # Fresh set for this suite
            )
            logger.info(f"Loaded {len(prereq_steps)} total prerequisite steps (deduplicated)")
        
        # Step 2: Detect dialog triggers in the instructions
        dialog_triggers = detect_dialog_triggers(suite.natural_language_prompt)
        if dialog_triggers:
            logger.info(f"Detected {len(dialog_triggers)} dialog-triggering actions in instructions: {dialog_triggers}")
        
        # Step 3: Initialize browser for PROGRESSIVE generation
        # Browser stays open throughout - we scrape DOM after each step
        from iqap.infrastructure.automation.playwright.driver import PlaywrightDriver
        
        driver = PlaywrightDriver(headless=True)
        generated_steps = []
        
        try:
            await driver.start_browser(browser_type="chromium")
            
            # Navigate to target URL
            await driver.execute_action("goto", url=target_url)
            logger.info(f"Navigated to {target_url}")
            
            # Step 4: Execute prerequisite steps (login, etc.)
            if prereq_steps:
                logger.info(f"Executing {len(prereq_steps)} prerequisite steps...")
                
                for i, step in enumerate(prereq_steps):
                    action = step.get("action", "unknown")
                    selector = step.get("selector")
                    value = step.get("value")
                    step_url = step.get("url")
                    
                    logger.info(f"  Prereq {i+1}/{len(prereq_steps)}: {action} - {step.get('description', '')[:50]}")
                    
                    try:
                        # Pass ALL step parameters to the action (except 'action' itself)
                        # This is critical for GoJS actions that need node_identifier, description, etc.
                        kwargs = {k: v for k, v in step.items() if k != "action" and v is not None}
                        
                        result = await driver.execute_action(action, **kwargs)
                        if hasattr(result, 'success') and not result.success:
                            logger.warning(f"    Step may have failed: {getattr(result, 'error', 'unknown')}")
                    except Exception as step_error:
                        logger.warning(f"    Step error (continuing): {step_error}")
                
                # Wait for page to stabilize after prerequisites
                await asyncio.sleep(2)
            
            # Step 5: Execute dialog-triggering actions to reveal hidden UI
            # Use a short timeout (5s) since these are best-effort UI reveals
            if dialog_triggers:
                logger.info(f"Opening dialogs/dropdowns to reveal hidden elements...")
                
                for trigger_name, selector in dialog_triggers:
                    try:
                        logger.info(f"  Triggering: {trigger_name} via {selector}")
                        await driver.execute_action("click", selector=selector, timeout=5000)
                        await asyncio.sleep(1)  # Wait for animation/loading
                    except Exception as trigger_error:
                        logger.warning(f"    Trigger failed (continuing): {trigger_error}")
                
                # Additional wait for dialog to fully render
                await asyncio.sleep(2)
                logger.info(f"Dialog triggers executed - UI elements should now be visible")
            
            # ================================================================
            # PROGRESSIVE GENERATION: Generate and execute steps one at a time
            # This solves the multi-step login problem by re-scraping DOM after
            # each action, so we see elements that appear after page transitions
            # ================================================================
            
            logger.info(f"Starting PROGRESSIVE step generation...")
            logger.info(f"   Instructions: {suite.natural_language_prompt[:100]}...")
            
            # =================================================================
            # NEW: Parse instructions into indexed list for reliable tracking
            # =================================================================
            from src.iqap.infrastructure.ai.prompts.test_generation_prompts import parse_instructions_to_list
            
            original_instructions = suite.natural_language_prompt
            instruction_list = parse_instructions_to_list(original_instructions)
            
            logger.info(f"Parsed {len(instruction_list)} instructions:")
            for i, instr in enumerate(instruction_list[:10]):  # Show first 10
                logger.info(f"   {i+1}. {instr[:60]}{'...' if len(instr) > 60 else ''}")
            if len(instruction_list) > 10:
                logger.info(f"   ... and {len(instruction_list) - 10} more")
            
            # Track by index, not by description matching
            current_instruction_index = 0
            completed_steps = []
            
            # Safety limit - but now based on actual instruction count + buffer
            max_iterations = len(instruction_list) + 10  # Allow some buffer for retries
            iteration = 0
            
            # Add initial goto step with friendly description
            goto_step = {
                "action": "goto",
                "url": target_url,
                "description": "Navigate to the application"
            }
            generated_steps.append(goto_step)
            completed_steps.append(goto_step)
            
            # Wait for page to fully load before starting iterations
            # This is crucial for capturing all DOM elements!
            logger.info(f"Waiting for page to fully load...")
            await asyncio.sleep(3)
            
            while iteration < max_iterations:
                iteration += 1
                logger.info(f"\n{'='*60}")
                logger.info(f"ITERATION {iteration}")
                logger.info(f"{'='*60}")
                
                # Step 6a: Scrape current DOM state
                logger.info(f"Scraping DOM (iteration {iteration})...")
                page_elements = await driver.scrape_page_elements()
                
                if page_elements and page_elements.get("elements"):
                    elements = page_elements["elements"]
                    all_inputs = elements.get("inputs", [])
                    visible_inputs = [inp for inp in all_inputs if inp.get("type") != "hidden"]
                    button_count = len(elements.get("buttons", []))
                    
                    logger.info(f"DOM scraped: {len(all_inputs)} total inputs ({len(visible_inputs)} visible), {button_count} buttons")
                    
                    # Log visible inputs for debugging (these are what we can interact with)
                    if visible_inputs:
                        for inp in visible_inputs[:5]:
                            logger.info(f"   Visible Input: {inp.get('selector', 'N/A')} (type={inp.get('type', 'text')})")
                    else:
                        logger.warning(f"   No VISIBLE input fields found! Only hidden fields present.")
                        logger.warning(f"   This might mean the page is still loading or we're on a different page state.")
                else:
                    logger.warning(f"No elements found in DOM")
                
                # Step 6b: Generate NEXT single step using INDEX-BASED tracking
                logger.info(f"Generating step for instruction {current_instruction_index + 1}/{len(instruction_list)}...")
                if current_instruction_index < len(instruction_list):
                    logger.info(f"   Instruction: {instruction_list[current_instruction_index][:80]}...")
                
                current_url = page_elements.get("url", "") if page_elements else ""
                
                # Check if we've completed all instructions BEFORE calling LLM
                if current_instruction_index >= len(instruction_list):
                    logger.info(f"All {len(instruction_list)} instructions completed! Generated {len(generated_steps)} steps")
                    break
                
                next_step = await test_executor.service.generate_next_step(
                    remaining_instructions=original_instructions,  # Full instructions for context
                    completed_steps=completed_steps,
                    page_elements=page_elements,
                    current_url=current_url,
                    current_instruction_index=current_instruction_index,  # NEW: Index-based tracking
                    instruction_list=instruction_list  # NEW: Parsed instruction list
                )
                
                # Check if we're done or hit an error
                if not next_step:
                    logger.warning(f"No step returned from LLM. Stopping generation.")
                    break
                
                if next_step.get("action") == "DONE":
                    logger.info(f"All instructions completed! Generated {len(generated_steps)} steps")
                    break
                
                if next_step.get("action") == "ERROR":
                    error_msg = next_step.get("error", "Unknown error")
                    logger.error(f"LLM API error: {error_msg}")
                    logger.error(f"   Generated {len(generated_steps)} steps before error")
                    # Don't break - raise an exception so user knows there was an error
                    raise HTTPException(
                        status_code=503, 
                        detail=f"LLM API error during step generation: {error_msg}. Generated {len(generated_steps)} steps before failure. You may have hit API rate limits."
                    )
                
                # Handle SKIP action - for contextual/descriptive lines that aren't actual actions
                if next_step.get("action") == "SKIP":
                    skip_reason = next_step.get("reason", "Contextual description, not an action")
                    logger.info(f"Skipping instruction {current_instruction_index + 1}: {skip_reason}")
                    current_instruction_index += 1
                    continue
                
                # Step 6c: Execute the generated step
                action = next_step.get("action", "unknown")
                selector = next_step.get("selector")
                value = next_step.get("value")
                timeout = next_step.get("timeout")
                step_url = next_step.get("url")
                description = next_step.get("description", "")
                
                # ================================================================
                # SKIP EXECUTION FOR DATA-PERSISTING ACTIONS
                # ================================================================
                # During generation, we skip executing actions that would persist
                # data to the target application's database. This prevents:
                # 1. Duplicate data conflicts when executing the test later
                # 2. Polluting the target system with test data during generation
                #
                # We STILL generate and save these steps - they just won't be
                # executed during generation. They WILL be executed during
                # actual test runs.
                # ================================================================
                
                def is_data_persisting_action(action: str, selector: str, description: str) -> bool:
                    """
                    Check if an action would persist/save data to the target application.
                    
                    These actions are SKIPPED during generation but SAVED for execution.
                    """
                    # Action types that typically persist data
                    persisting_actions = ['submit', 'save', 'create', 'delete', 'update', 'post']
                    
                    # Check action name
                    action_lower = action.lower()
                    if action_lower in persisting_actions:
                        return True
                    
                    # For click actions, check if it's clicking a submit/save button
                    if action_lower == "click" and selector:
                        selector_lower = selector.lower()
                        description_lower = (description or "").lower()
                        
                        # ================================================================
                        # HIGH-PRIORITY PERSIST PATTERNS (checked FIRST!)
                        # ================================================================
                        # These patterns in the DESCRIPTION indicate form submission
                        # and should ALWAYS be treated as data-persisting, regardless
                        # of any "safe" patterns like 'dropdown' or 'open' in selector.
                        #
                        # This fixes the issue where "Click the Add button to submit the form"
                        # was being executed because 'dropdown' was in the selector.
                        # ================================================================
                        high_priority_persist_phrases = [
                            'submit the form', 'save the form', 'add the form',
                            'submit form', 'save form', 'add form',
                            'click add to submit', 'click save to submit',
                            'to submit the', 'to save the', 'to create the',
                            'submit the dialog', 'save the dialog',
                            'confirm the form', 'confirm the dialog',
                            'click the add button to submit',
                            'click the save button', 'click the submit button',
                            'add button to submit', 'save button to submit',
                        ]
                        
                        for phrase in high_priority_persist_phrases:
                            if phrase in description_lower:
                                return True
                        
                        # Also check for "add node" or "add environment" being submitted
                        # These are common iQAP-specific patterns
                        if ('add node' in description_lower or 'add environment' in description_lower) and \
                           any(word in description_lower for word in ['submit', 'form', 'dialog', 'save', 'create']):
                            return True
                        
                        # Patterns that indicate data-persisting buttons
                        persist_patterns = [
                            'submit', 'save', 'create', 'add', 'register', 'signup', 'sign-up',
                            'confirm', 'apply', 'update', 'delete', 'remove', 'post',
                            'send', 'publish', 'checkout', 'purchase', 'buy', 'order',
                            'book', 'reserve', 'enroll', 'subscribe'
                        ]
                        
                        # Patterns that are SAFE to execute (navigation, login, UI interactions)
                        # Note: 'open', 'menu' are included because they indicate UI navigation
                        # like "Click Add to open dropdown" - this should be EXECUTED, not skipped.
                        # The high_priority_persist_phrases check above ensures "submit the form"
                        # is caught BEFORE we get here.
                        safe_patterns = [
                            'login', 'log-in', 'signin', 'sign-in', 'logon', 'log-on',
                            'next', 'continue', 'proceed', 'go', 'search', 'filter',
                            'cancel', 'close', 'back', 'nav', 'tab', 'expand',
                            'collapse', 'toggle', 'show', 'hide', 'view',
                            'select', 'choose', 'pick',
                            'open', 'menu'  # For "to open the dropdown menu" - UI navigation, not data persist
                        ]
                        
                        # Check if it's a safe action - ONLY check against description
                        # Selector is NOT checked because it may contain words like 'add-dropdown'
                        # which would incorrectly mark "submit the form" as safe
                        for safe in safe_patterns:
                            if safe in description_lower:
                                return False
                        
                        # Check if it matches persist patterns
                        for pattern in persist_patterns:
                            if pattern in selector_lower or pattern in description_lower:
                                return True
                        
                        # Check for common submit button indicators
                        if any(x in selector_lower for x in ['[type="submit"]', '[type=submit]', 'submit-btn', 'submitbtn']):
                            return True
                        if any(x in selector_lower for x in ['data-test-id="submit', 'data-testid="submit']):
                            return True
                    
                    return False
                
                # Check if this action would persist data
                should_skip_execution = is_data_persisting_action(action, selector or "", description)
                
                if should_skip_execution:
                    logger.info(f"SKIPPING EXECUTION (data-persisting action): {action} - {description[:50]}")
                    logger.info(f"   Step will be SAVED but NOT executed during generation")
                    logger.info(f"   This step WILL be executed during actual test runs")
                    
                    # Add to generated steps WITHOUT executing
                    generated_steps.append(next_step)
                    completed_steps.append(next_step)
                    
                    # FIX: If this is a Save/Submit in a dialog, CLOSE the dialog to prevent
                    # the next step from accidentally clicking the submit button when it detects
                    # an open dialog and tries to be "helpful"
                    description_lower = (description or "").lower()
                    is_dialog_save = any(word in description_lower for word in ['popup', 'dialog', 'modal', 'form'])
                    
                    if is_dialog_save:
                        logger.info(f"   Closing dialog to prevent accidental data persistence...")
                        try:
                            dialog_closed = False

                            # Try Escape key FIRST - fastest and most reliable way to close dialogs
                            try:
                                await driver.execute_action("press_key", key="Escape")
                                await asyncio.sleep(0.5)
                                logger.info(f"   Dialog closed using Escape key")
                                dialog_closed = True
                            except Exception:
                                pass

                            if not dialog_closed:
                                # Try text-based selectors first (fast to find), then CSS selectors
                                cancel_selectors = [
                                    "button:has-text('Cancel')",
                                    "button:has-text('Close')",
                                    "[data-test-id='cancel-btn']",
                                    "[data-test-id='close-btn']",
                                    ".MuiDialog-root [aria-label='close']",
                                ]

                                for cancel_sel in cancel_selectors:
                                    try:
                                        result = await driver.execute_action("click", selector=cancel_sel, timeout=2000)
                                        if hasattr(result, 'success') and result.success:
                                            logger.info(f"   Dialog closed using: {cancel_sel}")
                                            dialog_closed = True
                                            break
                                    except Exception:
                                        continue

                            if not dialog_closed:
                                logger.warning(f"   Could not close dialog - next step may have issues")
                        except Exception as close_error:
                            logger.warning(f"   Failed to close dialog: {close_error}")
                    
                    # Small delay for consistency
                    await asyncio.sleep(0.5)
                else:
                    # Execute non-persisting actions normally
                    logger.info(f"Executing: {action} - {description[:50]}")
                    if selector:
                        logger.info(f"   Selector: {selector}")
                    if value:
                        logger.info(f"   Value: {value[:30]}..." if len(str(value)) > 30 else f"   Value: {value}")
                    
                    try:
                        # Track URL before action for page transition detection
                        url_before = current_url
                        
                        # Pass ALL step parameters to the action (except 'action' itself)
                        # This is critical for GoJS actions that need node_identifier, description,
                        # match_by, click_type, and other action-specific parameters
                        kwargs = {k: v for k, v in next_step.items() if k != "action" and v is not None}
                        
                        result = await driver.execute_action(action, **kwargs)
                        
                        if hasattr(result, 'success') and not result.success:
                            logger.warning(f"   Step may have failed: {getattr(result, 'error', 'unknown')}")
                        else:
                            logger.info(f"   Step executed successfully")
                        
                        # Add to generated steps
                        generated_steps.append(next_step)
                        completed_steps.append(next_step)
                        
                        # Wait for page to stabilize (important for page transitions!)
                        await asyncio.sleep(1)
                        
                        # If this was a click that might change the page, wait longer
                        if action == "click":
                            await asyncio.sleep(1.5)
                            
                            # Check for major page transition (e.g., after login)
                            # If URL changed significantly, wait extra time for popups/info bars to appear
                            try:
                                url_after = driver.page.url if driver.page else ""
                            except:
                                url_after = ""
                            if url_after and url_before and url_after != url_before:
                                # Major page transition detected
                                from urllib.parse import urlparse
                                old_host = urlparse(url_before).netloc
                                new_host = urlparse(url_after).netloc
                                old_path = urlparse(url_before).path
                                new_path = urlparse(url_after).path
                                
                                # Check if we moved to a different part of the app (after login)
                                if new_host != old_host or new_path != old_path:
                                    logger.info(f"   Major page transition detected: {old_path} → {new_path}")
                                    logger.info(f"   Waiting for dynamic elements (info bars, popups) to appear...")
                                    await asyncio.sleep(2)  # Extra wait for popups/info bars
                        
                    except Exception as step_error:
                        logger.error(f"   Step execution error: {step_error}")
                        # Still add the step to generated steps (it might work during actual test run)
                        generated_steps.append(next_step)
                        completed_steps.append(next_step)
                
                # =============================================================
                # Step 6d: INCREMENT INSTRUCTION INDEX (NEW RELIABLE APPROACH)
                # =============================================================
                # Simply move to the next instruction - no keyword matching needed!
                current_instruction_index += 1
                logger.info(f"   Progress: {current_instruction_index}/{len(instruction_list)} instructions completed")
                
                # Log what's coming next (if any)
                if current_instruction_index < len(instruction_list):
                    logger.info(f"   Next: {instruction_list[current_instruction_index][:60]}...")
                
                # Check completion conditions (inside the while loop)
                if current_instruction_index >= len(instruction_list):
                    logger.info(f"All {len(instruction_list)} instructions processed! Generated {len(generated_steps)} steps.")
                    break
                
            # End of while loop - check if we hit max iterations
            if iteration >= max_iterations:
                logger.warning(f"Reached max iterations ({max_iterations}). Generated {len(generated_steps)} steps.")
            
        finally:
            await driver.stop_browser()
        
        if not generated_steps:
            raise HTTPException(status_code=500, detail="Failed to generate any steps from instructions")
        
        # Convert step objects to dicts if needed
        steps_to_save = []
        for step in generated_steps:
            if hasattr(step, 'dict'):
                steps_to_save.append(step.dict())
            elif hasattr(step, 'model_dump'):
                steps_to_save.append(step.model_dump())
            elif isinstance(step, dict):
                steps_to_save.append(step)
            else:
                # Fallback: try to extract common attributes
                steps_to_save.append({
                    "action": getattr(step, 'action', 'unknown'),
                    "description": getattr(step, 'description', ''),
                    "selector": getattr(step, 'selector', None),
                    "value": getattr(step, 'value', None),
                    "url": getattr(step, 'url', None),
                    "timeout": getattr(step, 'timeout', 30000)
                })
        
        # Save generated steps to suite
        suite.structured_steps = steps_to_save
        suite.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(suite)
        
        logger.info(f"Generated and saved {len(steps_to_save)} steps for suite '{suite.name}'")
        
        return {
            "message": f"Successfully generated {len(steps_to_save)} steps (after executing {len(prereq_steps)} prerequisite steps)",
            "suite_id": suite_id,
            "suite_name": suite.name,
            "steps_count": len(steps_to_save),
            "prerequisite_steps_executed": len(prereq_steps),
            "steps": steps_to_save
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate steps for suite {suite_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
