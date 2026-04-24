"""
Global Configuration Endpoints

Manages system-wide settings for iQAP
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import logging

from app.core.database import get_db
from app.models.models import GlobalConfig, TestSuite

logger = logging.getLogger(__name__)

router = APIRouter()


class GlobalConfigUpdate(BaseModel):
    """Schema for updating global configuration"""
    stop_on_failure: Optional[bool] = None
    default_browser_type: Optional[str] = None
    default_headless: Optional[bool] = None
    default_timeout_ms: Optional[int] = None


class GlobalConfigResponse(BaseModel):
    """Schema for global configuration response"""
    id: int
    stop_on_failure: bool
    default_browser_type: str
    default_headless: bool
    default_timeout_ms: int
    
    class Config:
        from_attributes = True


class TestSuiteStopOnFailureUpdate(BaseModel):
    """Schema for updating test suite stop_on_failure setting"""
    stop_on_failure: Optional[bool] = None  # None = inherit from global


def get_or_create_global_config(db: Session) -> GlobalConfig:
    """
    Get or create the global configuration (singleton pattern).
    
    Always uses id=1 to ensure only one global config exists.
    """
    config = db.query(GlobalConfig).filter(GlobalConfig.id == 1).first()
    if not config:
        # Create default config
        config = GlobalConfig(
            id=1,
            stop_on_failure=True,  # Default ON
            default_browser_type="chromium",
            default_headless=True,
            default_timeout_ms=30000
        )
        db.add(config)
        db.commit()
        db.refresh(config)
        logger.info("Created default global configuration")
    return config


@router.get("/config/global", response_model=GlobalConfigResponse)
async def get_global_config(db: Session = Depends(get_db)):
    """
    Get global configuration settings.
    
    Returns the system-wide default settings.
    """
    config = get_or_create_global_config(db)
    return config


@router.put("/config/global", response_model=GlobalConfigResponse)
async def update_global_config(
    update: GlobalConfigUpdate,
    db: Session = Depends(get_db)
):
    """
    Update global configuration settings.
    
    Updates any fields provided in the request body.
    """
    config = get_or_create_global_config(db)
    
    # Update fields if provided
    if update.stop_on_failure is not None:
        config.stop_on_failure = update.stop_on_failure
        logger.info(f"Updated global stop_on_failure to: {update.stop_on_failure}")
    
    if update.default_browser_type is not None:
        config.default_browser_type = update.default_browser_type
    
    if update.default_headless is not None:
        config.default_headless = update.default_headless
    
    if update.default_timeout_ms is not None:
        config.default_timeout_ms = update.default_timeout_ms
    
    db.commit()
    db.refresh(config)
    
    return config


@router.get("/config/global/stop-on-failure")
async def get_stop_on_failure_setting(db: Session = Depends(get_db)):
    """
    Get the global stop-on-failure setting.
    
    Convenience endpoint for quick access to this specific setting.
    """
    config = get_or_create_global_config(db)
    return {
        "stop_on_failure": config.stop_on_failure,
        "description": "When enabled, test execution stops immediately when a step fails"
    }


@router.put("/config/global/stop-on-failure")
async def set_stop_on_failure_setting(
    enabled: bool,
    db: Session = Depends(get_db)
):
    """
    Set the global stop-on-failure setting.
    
    Args:
        enabled: True to stop on failure, False to continue
    """
    config = get_or_create_global_config(db)
    config.stop_on_failure = enabled
    db.commit()
    
    logger.info(f"Global stop_on_failure set to: {enabled}")
    
    return {
        "stop_on_failure": enabled,
        "message": f"Stop-on-failure {'enabled' if enabled else 'disabled'} globally"
    }


@router.get("/test-suites/{suite_id}/stop-on-failure")
async def get_suite_stop_on_failure(
    suite_id: int,
    db: Session = Depends(get_db)
):
    """
    Get the stop-on-failure setting for a specific test suite.
    
    Returns:
        - The suite's setting if set
        - The effective setting (considering inheritance from global config)
    """
    suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
    if not suite:
        raise HTTPException(status_code=404, detail="Test suite not found")
    
    global_config = get_or_create_global_config(db)
    
    # Determine effective value
    effective_value = suite.stop_on_failure if suite.stop_on_failure is not None else global_config.stop_on_failure
    
    return {
        "suite_id": suite_id,
        "suite_name": suite.name,
        "stop_on_failure": suite.stop_on_failure,  # May be None (inherit)
        "effective_value": effective_value,
        "inherits_from_global": suite.stop_on_failure is None,
        "global_value": global_config.stop_on_failure
    }


@router.put("/test-suites/{suite_id}/stop-on-failure")
async def set_suite_stop_on_failure(
    suite_id: int,
    update: TestSuiteStopOnFailureUpdate,
    db: Session = Depends(get_db)
):
    """
    Set the stop-on-failure setting for a specific test suite.
    
    Args:
        suite_id: The test suite ID
        update: The new setting (use None to inherit from global config)
    """
    suite = db.query(TestSuite).filter(TestSuite.id == suite_id).first()
    if not suite:
        raise HTTPException(status_code=404, detail="Test suite not found")
    
    suite.stop_on_failure = update.stop_on_failure
    db.commit()
    
    global_config = get_or_create_global_config(db)
    effective_value = suite.stop_on_failure if suite.stop_on_failure is not None else global_config.stop_on_failure
    
    if update.stop_on_failure is None:
        logger.info(f"Test suite '{suite.name}' stop_on_failure set to inherit from global")
        message = f"Test suite '{suite.name}' will inherit stop-on-failure from global config (currently: {global_config.stop_on_failure})"
    else:
        logger.info(f"Test suite '{suite.name}' stop_on_failure set to: {update.stop_on_failure}")
        message = f"Test suite '{suite.name}' stop-on-failure set to: {update.stop_on_failure}"
    
    return {
        "suite_id": suite_id,
        "suite_name": suite.name,
        "stop_on_failure": suite.stop_on_failure,
        "effective_value": effective_value,
        "inherits_from_global": suite.stop_on_failure is None,
        "message": message
    }
