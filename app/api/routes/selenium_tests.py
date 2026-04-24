from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Optional
import os
import uuid
import logging
from datetime import datetime, UTC

from app.core.database import get_db
from app.models.models import SeleniumTestCase, TestRun
from app.schemas.schemas import TestRunCreate
from app.services.selenium_validator import SeleniumTestValidator

router = APIRouter()
logger = logging.getLogger(__name__)

# Directory to store uploaded test files
UPLOAD_DIR = "uploads/selenium_tests"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/selenium-tests/upload")
async def upload_selenium_test(
    file: UploadFile = File(...), 
    name: str = Form(...), 
    description: str = Form(""), 
    language: str = Form("python"), 
    framework: str = Form("unittest"), 
    replace_if_exists: str = Form("false"),  # Changed to str for FormData compatibility
    db: Session = Depends(get_db)
):
    """Upload and validate Selenium test case file
    
    Args:
        file: The test case file to upload
        name: Name of the test case
        description: Description of the test case
        language: Programming language (python, java, csharp, javascript)
        framework: Test framework (unittest, pytest, testng, nunit)
        replace_if_exists: If True, replaces existing test with same name. If False, creates new version.
        db: Database session
    
    Returns:
        Upload result with test_id and metadata
    """

    try:
        logger.info(f"Upload request received: name='{name}', language='{language}', replace_if_exists='{replace_if_exists}'")
        
        # Validate file type
        allowed_extensions = {"python": [".py"], "java": [".java"], "csharp": [".cs"], "javascript": [".js"]}

        if not file.filename:
            raise HTTPException(400, "No file provided")

        file_extension = os.path.splitext(file.filename)[1].lower()
        if file_extension not in allowed_extensions.get(language, []):
            raise HTTPException(400, f"Invalid file type for {language}. Expected: {allowed_extensions.get(language, [])}")

        # Read and validate test file content
        content = await file.read()
        content_str = content.decode("utf-8")

        # Validate the test file
        validator = SeleniumTestValidator()
        validation_result = await validator.validate_test_file(content_str, language, framework)

        if not validation_result["is_valid"]:
            raise HTTPException(400, f"Invalid test file: {'; '.join(validation_result['errors'])}")

        # Check for existing test with same name
        existing_test = db.query(SeleniumTestCase).filter(
            SeleniumTestCase.name == name,
            SeleniumTestCase.is_active == True
        ).first()

        # Convert string to boolean (FormData sends strings)
        should_replace = replace_if_exists.lower() == 'true' if isinstance(replace_if_exists, str) else replace_if_exists
        
        logger.info(f"Duplicate check: existing_test={'Yes' if existing_test else 'No'}, should_replace={should_replace}")

        if existing_test:
            if should_replace:
                # Replace existing test
                logger.info(f"Replacing existing test case: {name} (id: {existing_test.id})")
                
                # Update existing record
                existing_test.description = description
                existing_test.file_content = content_str
                existing_test.language = language
                existing_test.framework = framework
                existing_test.browser_requirements = validation_result.get("browser_requirements", ["chrome"])
                existing_test.dependencies = validation_result.get("dependencies", [])
                existing_test.updated_at = datetime.now(UTC)
                
                # Update file
                unique_filename = f"{uuid.uuid4()}_{file.filename}"
                file_path = os.path.join(UPLOAD_DIR, unique_filename)
                with open(file_path, "wb") as f:
                    f.write(content)
                
                # Delete old file if it exists
                if existing_test.file_path and os.path.exists(existing_test.file_path):
                    try:
                        os.remove(existing_test.file_path)
                    except Exception as e:
                        logger.warning(f"Could not delete old file: {e}")
                
                existing_test.file_path = file_path
                
                db.commit()
                db.refresh(existing_test)
                
                return {
                    "message": "Test replaced successfully",
                    "test_id": existing_test.id,
                    "name": existing_test.name,
                    "language": existing_test.language,
                    "framework": existing_test.framework,
                    "validation_result": validation_result,
                    "action": "replaced"
                }
            else:
                # Return warning about duplicate
                raise HTTPException(
                    400, 
                    f"Test case with name '{name}' already exists. Use replace_if_exists=true to replace it, or choose a different name."
                )

        # Generate unique filename and save file
        unique_filename = f"{uuid.uuid4()}_{file.filename}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)

        with open(file_path, "wb") as f:
            f.write(content)

        # Create database record (new test case)
        selenium_test = SeleniumTestCase(
            name=name,
            description=description,
            file_path=file_path,
            file_content=content_str,
            language=language,
            framework=framework,
            browser_requirements=validation_result.get("browser_requirements", ["chrome"]),
            dependencies=validation_result.get("dependencies", []),
            created_by="system",  # TODO: Add user authentication
            created_at=datetime.now(UTC),
        )

        db.add(selenium_test)
        db.commit()
        db.refresh(selenium_test)

        logger.info(f"Selenium test uploaded successfully: {selenium_test.id}")

        return {
            "message": "Test uploaded successfully",
            "test_id": selenium_test.id,
            "name": selenium_test.name,
            "language": selenium_test.language,
            "framework": selenium_test.framework,
            "validation_result": validation_result,
            "action": "created"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to upload Selenium test: {e}")
        raise HTTPException(500, f"Failed to upload test: {str(e)}")


@router.get("/selenium-tests")
async def get_selenium_tests(skip: int = 0, limit: int = 100, language: Optional[str] = None, framework: Optional[str] = None, search: Optional[str] = None, db: Session = Depends(get_db)):
    """Get list of uploaded Selenium tests"""

    try:
        query = db.query(SeleniumTestCase).filter(SeleniumTestCase.is_active == True)

        # Apply filters
        if language:
            query = query.filter(SeleniumTestCase.language == language)
        if framework:
            query = query.filter(SeleniumTestCase.framework == framework)
        if search:
            query = query.filter(SeleniumTestCase.name.ilike(f"%{search}%") | SeleniumTestCase.description.ilike(f"%{search}%"))

        # Get total count
        total = query.count()

        # Apply pagination
        tests = query.offset(skip).limit(limit).all()

        return {
            "tests": [
                {"id": test.id, "name": test.name, "description": test.description, "language": test.language, "framework": test.framework, "browser_requirements": test.browser_requirements, "dependencies": test.dependencies, "created_at": test.created_at, "created_by": test.created_by}
                for test in tests
            ],
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    except Exception as e:
        logger.error(f"Failed to get Selenium tests: {e}")
        raise HTTPException(500, f"Failed to get tests: {str(e)}")


@router.get("/selenium-tests/{test_id}")
async def get_selenium_test(test_id: int, db: Session = Depends(get_db)):
    """Get specific Selenium test details"""

    try:
        test = db.query(SeleniumTestCase).filter(SeleniumTestCase.id == test_id, SeleniumTestCase.is_active == True).first()

        if not test:
            raise HTTPException(404, "Selenium test not found")

        return {
            "id": test.id,
            "name": test.name,
            "description": test.description,
            "language": test.language,
            "framework": test.framework,
            "browser_requirements": test.browser_requirements,
            "dependencies": test.dependencies,
            "file_content": test.file_content,
            "created_at": test.created_at,
            "created_by": test.created_by,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get Selenium test {test_id}: {e}")
        raise HTTPException(500, f"Failed to get test: {str(e)}")


@router.post("/selenium-tests/{test_id}/create-test-run")
async def create_test_run_from_selenium_test(
    test_id: int, 
    target_url: str = Form(...), 
    browser_type: str = Form("chrome"),
    enable_self_healing: bool = Form(True),  # Default to True for automatic healing
    self_healing_config_id: Optional[int] = Form(None),
    db: Session = Depends(get_db)
):
    """Create a test run from an uploaded Selenium test"""

    try:
        # Get the Selenium test
        selenium_test = db.query(SeleniumTestCase).filter(SeleniumTestCase.id == test_id, SeleniumTestCase.is_active == True).first()

        if not selenium_test:
            raise HTTPException(404, "Selenium test not found")

        # Create test run
        test_run = TestRun(
            target_url=target_url,
            natural_language_prompt=f"Execute uploaded Selenium test: {selenium_test.name}",
            automation_framework="selenium",
            browser_type=browser_type,
            test_source="manual_upload",
            uploaded_test_file_id=test_id,
            enable_visual_regression=False,  # Disable for manual tests by default
            enable_self_healing=enable_self_healing,  # Include self-healing settings
            self_healing_config_id=self_healing_config_id,
            created_at=datetime.now(UTC),
        )

        db.add(test_run)
        db.commit()
        db.refresh(test_run)

        # Create a single test step with the uploaded Selenium test code
        from app.models.models import TestStep

        test_step = TestStep(
            test_run_id=test_run.id,
            step_number=1,
            action="selenium_code_execution",
            description=f"Execute uploaded Selenium test: {selenium_test.name}",
            selenium_code=selenium_test.file_content,
            language=selenium_test.language,
            framework=selenium_test.framework,
            browser_type=browser_type,
            status="pending",
        )

        db.add(test_step)
        db.commit()
        db.refresh(test_step)

        logger.info(f"Test run created from Selenium test {test_id}: {test_run.id}")
        logger.info(f"  - enable_self_healing: {test_run.enable_self_healing}")
        logger.info(f"  - self_healing_config_id: {test_run.self_healing_config_id}")

        return {
            "message": "Test run created successfully", 
            "test_run_id": test_run.id, 
            "selenium_test_id": test_id, 
            "target_url": target_url, 
            "browser_type": browser_type,
            "enable_self_healing": test_run.enable_self_healing,
            "self_healing_config_id": test_run.self_healing_config_id
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create test run from Selenium test {test_id}: {e}")
        raise HTTPException(500, f"Failed to create test run: {str(e)}")


@router.delete("/selenium-tests/{test_id}")
async def delete_selenium_test(test_id: int, db: Session = Depends(get_db)):
    """Delete (deactivate) a Selenium test"""

    try:
        test = db.query(SeleniumTestCase).filter(SeleniumTestCase.id == test_id, SeleniumTestCase.is_active == True).first()

        if not test:
            raise HTTPException(404, "Selenium test not found")

        # Soft delete by setting is_active to False
        test.is_active = False
        test.updated_at = datetime.now(UTC)

        db.commit()

        logger.info(f"Selenium test deleted: {test_id}")

        return {"message": "Test deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete Selenium test {test_id}: {e}")
        raise HTTPException(500, f"Failed to delete test: {str(e)}")


@router.put("/selenium-tests/{test_id}")
async def update_selenium_test(test_id: int, name: Optional[str] = Form(None), description: Optional[str] = Form(None), db: Session = Depends(get_db)):
    """Update Selenium test metadata"""

    try:
        test = db.query(SeleniumTestCase).filter(SeleniumTestCase.id == test_id, SeleniumTestCase.is_active == True).first()

        if not test:
            raise HTTPException(404, "Selenium test not found")

        # Update fields if provided
        if name is not None:
            test.name = name
        if description is not None:
            test.description = description

        test.updated_at = datetime.now(UTC)

        db.commit()
        db.refresh(test)

        logger.info(f"Selenium test updated: {test_id}")

        return {"message": "Test updated successfully", "test": {"id": test.id, "name": test.name, "description": test.description, "updated_at": test.updated_at}}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update Selenium test {test_id}: {e}")
        raise HTTPException(500, f"Failed to update test: {str(e)}")
