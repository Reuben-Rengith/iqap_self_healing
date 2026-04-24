from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from typing import List, Optional
import base64
import logging

from app.core.database import get_db
from app.models.models import VisualBaseline, VisualRegression, VisualAnomaly, VisualRegressionConfig, TestRun
from app.schemas.schemas import (
    VisualBaselineCreate, VisualBaselineResponse,
    VisualRegressionResponse, VisualAnomalyResponse,
    VisualRegressionConfigCreate, VisualRegressionConfigResponse,
    VisualRegressionAnalysisRequest, VisualRegressionAnalysisResult,
    VisualRegressionSummary
)
# Import new Visual Regression infrastructure
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))
from iqap.infrastructure.imaging import VisualRegressionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/visual-regression", tags=["visual-regression"])

# Initialize service
visual_regression_service = VisualRegressionService()

# ========================= BASELINES =========================

@router.post("/baselines", response_model=VisualBaselineResponse)
async def create_baseline(
    baseline_name: str = Form(...),
    url_pattern: str = Form(...),
    viewport_width: int = Form(1280),
    viewport_height: int = Form(720),
    test_suite_id: Optional[int] = Form(None),
    selector: Optional[str] = Form(None),
    full_page: bool = Form(True),
    element_selectors: Optional[str] = Form(None),  # JSON string
    ignore_regions: Optional[str] = Form(None),  # JSON string
    created_by: Optional[str] = Form(None),
    screenshot: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Create a new visual baseline from uploaded screenshot"""
    try:
        # Read and encode screenshot
        screenshot_data = await screenshot.read()
        screenshot_base64 = base64.b64encode(screenshot_data).decode()
        
        # Parse JSON strings if provided
        element_selectors_list = None
        ignore_regions_list = None
        
        if element_selectors:
            import json
            element_selectors_list = json.loads(element_selectors)
        
        if ignore_regions:
            import json
            ignore_regions_list = json.loads(ignore_regions)
        
        # Create baseline
        baseline_id = await visual_regression_service.create_baseline(
            db=db,
            baseline_name=baseline_name,
            url_pattern=url_pattern,
            screenshot_base64=screenshot_base64,
            viewport_width=viewport_width,
            viewport_height=viewport_height,
            test_suite_id=test_suite_id,
            selector=selector,
            full_page=full_page,
            element_selectors=element_selectors_list,
            ignore_regions=ignore_regions_list,
            created_by=created_by
        )
        
        # Retrieve and return the created baseline
        baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
        return VisualBaselineResponse.from_orm(baseline)
        
    except Exception as e:
        logger.error(f"Failed to create baseline: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/baselines", response_model=List[VisualBaselineResponse])
async def get_baselines(
    test_suite_id: Optional[int] = None,
    url_pattern: Optional[str] = None,
    target_domain: Optional[str] = None,
    is_active: bool = True,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get list of visual baselines with optional filtering"""
    try:
        query = db.query(VisualBaseline)
        
        if test_suite_id:
            query = query.filter(VisualBaseline.test_suite_id == test_suite_id)
        
        if url_pattern:
            query = query.filter(VisualBaseline.url_pattern.contains(url_pattern))
        
        if target_domain:
            query = query.filter(VisualBaseline.target_domain == target_domain)
        
        if is_active is not None:
            query = query.filter(VisualBaseline.is_active == is_active)
        
        baselines = query.offset(skip).limit(limit).all()
        return [VisualBaselineResponse.from_orm(baseline) for baseline in baselines]
        
    except Exception as e:
        logger.error(f"Failed to get baselines: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/baselines/{baseline_id}", response_model=VisualBaselineResponse)
async def get_baseline(baseline_id: int, db: Session = Depends(get_db)):
    """Get specific baseline by ID"""
    baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
    if not baseline:
        raise HTTPException(status_code=404, detail="Baseline not found")
    
    return VisualBaselineResponse.from_orm(baseline)

@router.get("/baselines/{baseline_id}/screenshot")
async def get_baseline_screenshot(baseline_id: int, db: Session = Depends(get_db)):
    """Get baseline screenshot as base64"""
    try:
        baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
        if not baseline:
            raise HTTPException(status_code=404, detail="Baseline not found")
        
        if not baseline.baseline_screenshot:
            raise HTTPException(status_code=404, detail="No screenshot data found for baseline")
        
        # Baseline screenshots are stored as raw PNG/JPEG bytes
        # Encode to base64 for API response
        if not isinstance(baseline.baseline_screenshot, bytes):
            raise HTTPException(status_code=500, detail=f"Invalid baseline screenshot format: {type(baseline.baseline_screenshot)}")
        
        screenshot_base64 = base64.b64encode(baseline.baseline_screenshot).decode()
        
        return {
            "screenshot": screenshot_base64,
            "baseline_name": baseline.baseline_name,
            "url_pattern": baseline.url_pattern,
            "created_at": baseline.created_at.isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get baseline screenshot {baseline_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve screenshot: {str(e)}")

@router.put("/baselines/{baseline_id}", response_model=VisualBaselineResponse)
async def update_baseline(
    baseline_id: int,
    baseline_data: VisualBaselineCreate,
    db: Session = Depends(get_db)
):
    """Update existing baseline"""
    baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
    if not baseline:
        raise HTTPException(status_code=404, detail="Baseline not found")
    
    # Update fields
    for field, value in baseline_data.dict(exclude_unset=True).items():
        setattr(baseline, field, value)
    
    db.commit()
    db.refresh(baseline)
    
    return VisualBaselineResponse.from_orm(baseline)

@router.delete("/baselines/{baseline_id}")
async def delete_baseline(baseline_id: int, db: Session = Depends(get_db)):
    """Delete baseline (soft delete - mark as inactive)"""
    baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
    if not baseline:
        raise HTTPException(status_code=404, detail="Baseline not found")
    
    baseline.is_active = False
    db.commit()
    
    return {"message": "Baseline deleted successfully"}

# ========================= ANALYSIS =========================

@router.post("/analyze", response_model=VisualRegressionAnalysisResult)
async def analyze_visual_regression(
    request: VisualRegressionAnalysisRequest,
    db: Session = Depends(get_db)
):
    """Analyze visual regression between baseline and current screenshot"""
    try:
        result = await visual_regression_service.analyze_visual_regression(
            db=db,
            test_run_id=request.test_run_id,
            baseline_id=request.baseline_id,
            current_screenshot_base64=request.current_screenshot_base64,
            config_id=request.config_id,
            step_id=request.step_id
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Visual regression analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/analyze-upload", response_model=VisualRegressionAnalysisResult)
async def analyze_visual_regression_upload(
    test_run_id: int = Form(...),
    baseline_id: int = Form(...),
    config_id: Optional[int] = Form(None),
    step_id: Optional[int] = Form(None),
    screenshot: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Analyze visual regression with uploaded screenshot"""
    try:
        # Read and encode screenshot
        screenshot_data = await screenshot.read()
        screenshot_base64 = base64.b64encode(screenshot_data).decode()
        
        result = await visual_regression_service.analyze_visual_regression(
            db=db,
            test_run_id=test_run_id,
            baseline_id=baseline_id,
            current_screenshot_base64=screenshot_base64,
            config_id=config_id,
            step_id=step_id
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Visual regression analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ========================= VISUAL REGRESSIONS =========================

@router.get("/regressions", response_model=List[VisualRegressionResponse])
async def get_visual_regressions(
    test_run_id: Optional[int] = None,
    baseline_id: Optional[int] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get list of visual regressions with optional filtering"""
    try:
        query = db.query(VisualRegression)
        
        if test_run_id:
            query = query.filter(VisualRegression.test_run_id == test_run_id)
        
        if baseline_id:
            query = query.filter(VisualRegression.baseline_id == baseline_id)
        
        if status:
            query = query.filter(VisualRegression.status == status)
        
        if severity:
            query = query.filter(VisualRegression.severity == severity)
        
        regressions = query.order_by(VisualRegression.created_at.desc()).offset(skip).limit(limit).all()
        return [VisualRegressionResponse.from_orm(regression) for regression in regressions]
        
    except Exception as e:
        logger.error(f"Failed to get visual regressions: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/regressions/{regression_id}", response_model=VisualRegressionResponse)
async def get_visual_regression(regression_id: int, db: Session = Depends(get_db)):
    """Get specific visual regression by ID"""
    regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
    if not regression:
        raise HTTPException(status_code=404, detail="Visual regression not found")
    
    return VisualRegressionResponse.from_orm(regression)

@router.get("/regressions/{regression_id}/screenshots")
async def get_regression_screenshots(regression_id: int, db: Session = Depends(get_db)):
    """Get all screenshots for a visual regression including baseline"""
    try:
        regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
        if not regression:
            raise HTTPException(status_code=404, detail="Visual regression not found")
        
        # Helper function to safely encode screenshots with size limits
        def safe_encode_screenshot(screenshot_data, max_size_mb=10):
            if not screenshot_data:
                return None
            
            try:
                if isinstance(screenshot_data, bytes):
                    # Check size limit (10MB default)
                    size_mb = len(screenshot_data) / (1024 * 1024)
                    if size_mb > max_size_mb:
                        logger.warning(f"Screenshot too large ({size_mb:.1f}MB), skipping to avoid 431 error")
                        return None
                    return base64.b64encode(screenshot_data).decode()
                else:
                    return str(screenshot_data)
            except Exception as e:
                logger.error(f"Failed to encode screenshot: {e}")
                return None
        
        # Get the baseline screenshot
        baseline_screenshot = None
        if regression.baseline and regression.baseline.baseline_screenshot:
            baseline_screenshot = safe_encode_screenshot(regression.baseline.baseline_screenshot)
        
        # Get current screenshot
        current_screenshot = safe_encode_screenshot(regression.current_screenshot)
        
        # Get difference screenshot
        difference_screenshot = safe_encode_screenshot(regression.difference_screenshot)
        
        # Check if any screenshots were too large
        screenshots_available = {
            "baseline": baseline_screenshot is not None,
            "current": current_screenshot is not None, 
            "difference": difference_screenshot is not None
        }
        
        return {
            "baseline_screenshot": baseline_screenshot,
            "current_screenshot": current_screenshot,
            "difference_screenshot": difference_screenshot,
            "baseline_name": regression.baseline.baseline_name if regression.baseline else None,
            "similarity_score": regression.similarity_score,
            "difference_percentage": regression.difference_percentage,
            "screenshots_available": screenshots_available,
            "note": "Some screenshots may be omitted if they exceed size limits to prevent request errors"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get regression screenshots {regression_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve screenshots: {str(e)}")

@router.put("/regressions/{regression_id}/review")
async def review_visual_regression(
    regression_id: int,
    status: str = Form(...),  # approved, rejected
    review_notes: Optional[str] = Form(None),
    reviewed_by: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Review and update status of visual regression"""
    try:
        print(f"Review request received: regression_id={regression_id}, status={status}")
        
        regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
        if not regression:
            print(f"Visual regression {regression_id} not found")
            raise HTTPException(status_code=404, detail="Visual regression not found")
        
        if status not in ["approved", "rejected", "under_review"]:
            print(f"Invalid status: {status}")
            raise HTTPException(status_code=400, detail="Invalid status")
        
        print(f"Updating regression {regression_id} status to {status}")
        
        regression.status = status
        regression.review_notes = review_notes
        regression.reviewed_by = reviewed_by
        regression.reviewed_at = func.now()
        
        db.commit()
        print(f"Successfully updated regression {regression_id}")
        
        return {"message": "Visual regression reviewed successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error updating regression {regression_id}: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update visual regression: {str(e)}")

# ========================= NEW BASELINE MANAGEMENT ENDPOINTS =========================

@router.put("/baselines/{baseline_id}/update-from-regression")
async def update_baseline_from_regression(
    baseline_id: int,
    regression_id: int = Form(...),
    updated_by: Optional[str] = Form(None),
    update_notes: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Update baseline with screenshot from a visual regression (Accept Changes functionality)"""
    try:
        # Get the baseline
        baseline = db.query(VisualBaseline).filter(VisualBaseline.id == baseline_id).first()
        if not baseline:
            raise HTTPException(status_code=404, detail="Baseline not found")
        
        # Get the regression
        regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
        if not regression:
            raise HTTPException(status_code=404, detail="Visual regression not found")
        
        if regression.baseline_id != baseline_id:
            raise HTTPException(status_code=400, detail="Regression does not belong to this baseline")
        
        # Create a backup of the current baseline (versioning)
        from datetime import datetime, UTC
        baseline.previous_version_screenshot = baseline.baseline_screenshot
        baseline.version = (baseline.version or 1) + 1
        baseline.updated_at = datetime.now(UTC)
        baseline.updated_by = updated_by
        
        # Update baseline with current screenshot from regression
        baseline.baseline_screenshot = regression.current_screenshot
        
        # Update regression status to indicate baseline was updated
        regression.status = "baseline_updated"
        regression.review_notes = update_notes or "Baseline updated with current screenshot"
        regression.reviewed_by = updated_by
        regression.reviewed_at = datetime.now(UTC)
        
        db.commit()
        
        logger.info(f"Baseline {baseline_id} updated from regression {regression_id} by {updated_by}")
        
        return {
            "message": "Baseline updated successfully",
            "baseline_id": baseline_id,
            "new_version": baseline.version,
            "regression_id": regression_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update baseline from regression: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update baseline: {str(e)}")

@router.post("/regressions/{regression_id}/accept-changes")
async def accept_regression_changes(
    regression_id: int,
    accepted_by: Optional[str] = Form(None),
    acceptance_notes: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Accept visual regression changes and update the baseline"""
    try:
        regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
        if not regression:
            raise HTTPException(status_code=404, detail="Visual regression not found")
        
        # Update the baseline using the existing endpoint logic
        result = await update_baseline_from_regression(
            baseline_id=regression.baseline_id,
            regression_id=regression_id,
            updated_by=accepted_by,
            update_notes=acceptance_notes or "Changes accepted and baseline updated",
            db=db
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to accept regression changes: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to accept changes: {str(e)}")

@router.put("/regressions/{regression_id}/investigate")
async def mark_regression_for_investigation(
    regression_id: int,
    investigator: Optional[str] = Form(None),
    investigation_notes: Optional[str] = Form(None),
    priority: str = Form("medium"),  # low, medium, high, critical
    db: Session = Depends(get_db)
):
    """Mark visual regression for investigation"""
    try:
        regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
        if not regression:
            raise HTTPException(status_code=404, detail="Visual regression not found")
        
        if priority not in ["low", "medium", "high", "critical"]:
            raise HTTPException(status_code=400, detail="Invalid priority level")
        
        from datetime import datetime, UTC
        
        # Update regression for investigation
        regression.status = "investigating"
        regression.severity = priority
        regression.review_notes = investigation_notes or "Marked for investigation"
        regression.reviewed_by = investigator
        regression.reviewed_at = datetime.now(UTC)
        
        db.commit()
        
        logger.info(f"Regression {regression_id} marked for investigation by {investigator}")
        
        return {
            "message": "Visual regression marked for investigation",
            "regression_id": regression_id,
            "priority": priority,
            "investigator": investigator
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to mark regression for investigation: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to mark for investigation: {str(e)}")

@router.get("/regressions/{regression_id}/status-info")
async def get_regression_status_info(regression_id: int, db: Session = Depends(get_db)):
    """Get detailed status information for a visual regression"""
    try:
        regression = db.query(VisualRegression).filter(VisualRegression.id == regression_id).first()
        if not regression:
            raise HTTPException(status_code=404, detail="Visual regression not found")
        
        # Calculate improved status based on similarity score
        similarity = regression.similarity_score or 0
        difference = regression.difference_percentage or 0
        
        if similarity == 100:
            status_info = {
                "status_text": "Perfect Match",
                "status_color": "success",
                "description": "No visual differences detected",
                "actionable": False
            }
        elif similarity >= 95:
            status_info = {
                "status_text": "Minor Changes",
                "status_color": "info", 
                "description": f"{difference}% difference - likely acceptable",
                "actionable": True
            }
        elif similarity >= 85:
            status_info = {
                "status_text": "Changes Detected",
                "status_color": "warning",
                "description": f"{difference}% difference - review required", 
                "actionable": True
            }
        else:
            status_info = {
                "status_text": "Significant Changes",
                "status_color": "error",
                "description": f"{difference}% difference - likely requires attention",
                "actionable": True
            }
        
        return {
            "regression_id": regression_id,
            "similarity_score": similarity,
            "difference_percentage": difference,
            "current_status": regression.status,
            "severity": regression.severity,
            "status_info": status_info,
            "reviewed_at": regression.reviewed_at.isoformat() if regression.reviewed_at else None,
            "reviewed_by": regression.reviewed_by,
            "review_notes": regression.review_notes
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get regression status info: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get status info: {str(e)}")

# ========================= ANOMALIES =========================

@router.get("/regressions/{regression_id}/anomalies", response_model=List[VisualAnomalyResponse])
async def get_regression_anomalies(regression_id: int, db: Session = Depends(get_db)):
    """Get all anomalies for a visual regression"""
    anomalies = db.query(VisualAnomaly).filter(VisualAnomaly.visual_regression_id == regression_id).all()
    return [VisualAnomalyResponse.from_orm(anomaly) for anomaly in anomalies]

@router.get("/anomalies/{anomaly_id}", response_model=VisualAnomalyResponse)
async def get_anomaly(anomaly_id: int, db: Session = Depends(get_db)):
    """Get specific anomaly by ID"""
    anomaly = db.query(VisualAnomaly).filter(VisualAnomaly.id == anomaly_id).first()
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    
    return VisualAnomalyResponse.from_orm(anomaly)

@router.get("/anomalies/{anomaly_id}/screenshots")
async def get_anomaly_screenshots(anomaly_id: int, db: Session = Depends(get_db)):
    """Get cropped and annotated screenshots for an anomaly"""
    anomaly = db.query(VisualAnomaly).filter(VisualAnomaly.id == anomaly_id).first()
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    
    result = {}
    
    if anomaly.cropped_screenshot:
        result["cropped_screenshot"] = base64.b64encode(anomaly.cropped_screenshot).decode()
    
    if anomaly.annotated_screenshot:
        result["annotated_screenshot"] = base64.b64encode(anomaly.annotated_screenshot).decode()
    
    return result

@router.put("/anomalies/{anomaly_id}/resolve")
async def resolve_anomaly(
    anomaly_id: int,
    resolution_notes: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Mark anomaly as resolved"""
    anomaly = db.query(VisualAnomaly).filter(VisualAnomaly.id == anomaly_id).first()
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    
    from datetime import datetime, UTC
    anomaly.resolved_at = datetime.now(UTC)
    anomaly.resolution_notes = resolution_notes
    
    db.commit()
    
    return {"message": "Anomaly resolved successfully"}

# ========================= CONFIGURATIONS =========================

@router.post("/configs", response_model=VisualRegressionConfigResponse)
async def create_config(
    config: VisualRegressionConfigCreate,
    db: Session = Depends(get_db)
):
    """Create a new visual regression configuration"""
    try:
        db_config = VisualRegressionConfig(**config.dict())
        db.add(db_config)
        db.commit()
        db.refresh(db_config)
        
        return VisualRegressionConfigResponse.from_orm(db_config)
        
    except Exception as e:
        logger.error(f"Failed to create config: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/configs", response_model=List[VisualRegressionConfigResponse])
async def get_configs(
    test_suite_id: Optional[int] = None,
    is_default: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Get list of visual regression configurations"""
    try:
        query = db.query(VisualRegressionConfig)
        
        if test_suite_id:
            query = query.filter(VisualRegressionConfig.test_suite_id == test_suite_id)
        
        if is_default is not None:
            query = query.filter(VisualRegressionConfig.is_default == is_default)
        
        configs = query.all()
        return [VisualRegressionConfigResponse.from_orm(config) for config in configs]
        
    except Exception as e:
        logger.error(f"Failed to get configs: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/configs/{config_id}", response_model=VisualRegressionConfigResponse)
async def get_config(config_id: int, db: Session = Depends(get_db)):
    """Get specific configuration by ID"""
    config = db.query(VisualRegressionConfig).filter(VisualRegressionConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    return VisualRegressionConfigResponse.from_orm(config)

@router.put("/configs/{config_id}", response_model=VisualRegressionConfigResponse)
async def update_config(
    config_id: int,
    config_data: VisualRegressionConfigCreate,
    db: Session = Depends(get_db)
):
    """Update existing configuration"""
    config = db.query(VisualRegressionConfig).filter(VisualRegressionConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    # Update fields
    for field, value in config_data.dict(exclude_unset=True).items():
        setattr(config, field, value)
    
    db.commit()
    db.refresh(config)
    
    return VisualRegressionConfigResponse.from_orm(config)

@router.delete("/configs/{config_id}")
async def delete_config(config_id: int, db: Session = Depends(get_db)):
    """Delete configuration"""
    config = db.query(VisualRegressionConfig).filter(VisualRegressionConfig.id == config_id).first()
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    db.delete(config)
    db.commit()
    
    return {"message": "Configuration deleted successfully"}

@router.put("/configs/{config_id}/set-default", response_model=VisualRegressionConfigResponse)
async def set_default_config(config_id: int, db: Session = Depends(get_db)):
    """Set a configuration as the default (only one can be default)"""
    try:
        config = db.query(VisualRegressionConfig).filter(VisualRegressionConfig.id == config_id).first()
        if not config:
            raise HTTPException(status_code=404, detail="Configuration not found")
        
        # Remove default flag from all other configs
        db.query(VisualRegressionConfig).update({
            VisualRegressionConfig.is_default: False
        })
        
        # Set this config as default and ensure it's active
        config.is_default = True
        config.is_active = True  # Default config must be active
        
        db.commit()
        db.refresh(config)
        
        return VisualRegressionConfigResponse.from_orm(config)
        
    except Exception as e:
        logger.error(f"Failed to set default config: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/configs/{config_id}/toggle-active", response_model=VisualRegressionConfigResponse)
async def toggle_config_active(config_id: int, db: Session = Depends(get_db)):
    """Toggle the active status of a configuration"""
    try:
        config = db.query(VisualRegressionConfig).filter(VisualRegressionConfig.id == config_id).first()
        if not config:
            raise HTTPException(status_code=404, detail="Configuration not found")
        
        # Don't allow deactivating the default config
        if config.is_default and config.is_active:
            raise HTTPException(status_code=400, detail="Cannot deactivate the default configuration")
        
        # Toggle active status
        config.is_active = not config.is_active
        
        db.commit()
        db.refresh(config)
        
        return VisualRegressionConfigResponse.from_orm(config)
        
    except Exception as e:
        logger.error(f"Failed to toggle config active status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ========================= SUMMARY & REPORTS =========================

@router.get("/summary/{test_run_id}", response_model=VisualRegressionSummary)
async def get_visual_regression_summary(test_run_id: int, db: Session = Depends(get_db)):
    """Get visual regression summary for a test run"""
    try:
        # Check if test run has visual regression enabled
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Get all visual regressions for this test run
        regressions = db.query(VisualRegression).filter(VisualRegression.test_run_id == test_run_id).all()
        
        # If no regressions found and visual regression was not enabled, return informative summary
        if not regressions and not test_run.enable_visual_regression:
            return VisualRegressionSummary(
                total_baselines=0,
                total_regressions=0,
                critical_issues=0,
                high_issues=0,
                medium_issues=0,
                low_issues=0,
                resolved_issues=0,
                pending_review=0,
                success_rate=100.0,
                visual_regression_enabled=False,
                message="Visual regression analysis was not enabled for this test run"
            )
        
        # Get all anomalies for these regressions
        regression_ids = [r.id for r in regressions]
        anomalies = db.query(VisualAnomaly).filter(VisualAnomaly.visual_regression_id.in_(regression_ids)).all() if regression_ids else []
        
        # Count issues by severity
        critical_issues = len([a for a in anomalies if a.severity == "critical"])
        high_issues = len([a for a in anomalies if a.severity == "high"])
        medium_issues = len([a for a in anomalies if a.severity == "medium"])
        low_issues = len([a for a in anomalies if a.severity == "low"])
        
        # Count resolved issues
        resolved_issues = len([a for a in anomalies if a.resolved_at is not None])
        
        # Count pending review
        pending_review = len([r for r in regressions if r.status == "detected"])
        
        # Calculate success rate
        total_tests = len(regressions)
        passed_tests = len([r for r in regressions if r.status == "passed"])
        # Calculate success rate, ensuring it's always a valid float
        if total_tests > 0:
            success_rate = float((passed_tests / total_tests) * 100)
        else:
            success_rate = 100.0  # No tests = 100% success rate
        
        # Get baselines count (unique baselines used)
        baseline_ids = list(set([r.baseline_id for r in regressions]))
        total_baselines = len(baseline_ids)
        
        message = None
        if test_run.enable_visual_regression and total_tests == 0:
            message = "Visual regression was enabled but no baselines were found for comparison"
        
        return VisualRegressionSummary(
            total_baselines=total_baselines,
            total_regressions=len(regressions),
            critical_issues=critical_issues,
            high_issues=high_issues,
            medium_issues=medium_issues,
            low_issues=low_issues,
            resolved_issues=resolved_issues,
            pending_review=pending_review,
            success_rate=success_rate,
            visual_regression_enabled=test_run.enable_visual_regression,
            message=message
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get visual regression summary: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-runs/{test_run_id}/visual-results")
async def get_test_run_visual_results(test_run_id: int, db: Session = Depends(get_db)):
    """Get all visual regression results for a test run with step information"""
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Get visual regressions with step information
        regressions = db.query(VisualRegression).filter(VisualRegression.test_run_id == test_run_id).all()
        
        # Get all test steps for this test run
        from app.models.models import TestStep
        test_steps = db.query(TestStep).filter(TestStep.test_run_id == test_run_id).order_by(TestStep.step_number).all()
        steps_dict = {step.id: step for step in test_steps}
        
        # Get anomalies for all regressions
        results = []
        for regression in regressions:
            anomalies = db.query(VisualAnomaly).filter(VisualAnomaly.visual_regression_id == regression.id).all()
            
            # Get step information if available
            step_info = None
            if regression.test_step_id and regression.test_step_id in steps_dict:
                step = steps_dict[regression.test_step_id]
                step_info = {
                    "step_number": step.step_number,
                    "description": step.description,
                    "action": step.action,
                    "selector": step.selector,
                    "status": step.status
                }
            
            result = {
                "regression": VisualRegressionResponse.from_orm(regression),
                "anomalies": [VisualAnomalyResponse.from_orm(anomaly) for anomaly in anomalies],
                "step_info": step_info
            }
            results.append(result)
        
        return {
            "test_run_id": test_run_id,
            "visual_regressions": results,
            "summary": await get_visual_regression_summary(test_run_id, db)
        }
        
    except Exception as e:
        logger.error(f"Failed to get test run visual results: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ========================= UTILITIES =========================

@router.post("/cleanup/stale-anomalies")
async def cleanup_stale_anomalies(db: Session = Depends(get_db)):
    """Clean up anomalies for visual regressions with 100% similarity (maintenance endpoint)"""
    try:
        cleaned_count = await visual_regression_service.cleanup_stale_anomalies(db)
        return {
            "message": f"Successfully cleaned up {cleaned_count} stale anomalies",
            "cleaned_count": cleaned_count
        }
    except Exception as e:
        logger.error(f"Failed to cleanup stale anomalies: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def _get_step_identifier(screenshot, step_number: int, db: Session) -> str:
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

@router.post("/baselines/auto-create/{test_run_id}")
async def auto_create_baselines_from_test_run(
    test_run_id: int,
    baseline_name_prefix: str = Form(...),
    created_by: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Automatically create baselines from all screenshots in a test run"""
    try:
        from app.models.models import Screenshot
        
        # Get test run
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Get all screenshots from the test run, ordered by creation
        screenshots = db.query(Screenshot).filter(
            Screenshot.test_run_id == test_run_id
        ).order_by(Screenshot.created_at).all()
        
        created_baselines = []
        skipped_count = 0
        
        for i, screenshot in enumerate(screenshots):
            if screenshot.base64_data:
                # Use test step description/action instead of just step number
                step_identifier = _get_step_identifier(screenshot, i+1, db)
                baseline_name = f"{baseline_name_prefix}_{step_identifier}"
                
                # Use the current_url stored with the screenshot
                # This is the ACTUAL URL where the screenshot was captured
                url_for_baseline = screenshot.current_url if screenshot.current_url else test_run.target_url
                
                if not screenshot.current_url:
                    logger.warning(f"Screenshot {screenshot.id} missing current_url, using test_run.target_url as fallback")
                
                logger.info(f"Creating baseline '{baseline_name}' for URL: {url_for_baseline}")
                
                try:
                    baseline_id = await visual_regression_service.create_baseline(
                        db=db,
                        baseline_name=baseline_name,
                        url_pattern=url_for_baseline,  # Use screenshot.current_url!
                        screenshot_base64=screenshot.base64_data.decode() if isinstance(screenshot.base64_data, bytes) else screenshot.base64_data,
                        test_suite_id=None,
                        created_by=created_by
                    )
                    created_baselines.append(baseline_id)
                    logger.info(f"Created baseline {baseline_id}: {baseline_name} -> {url_for_baseline}")
                except Exception as e:
                    logger.error(f"Failed to create baseline for screenshot {screenshot.id}: {e}")
                    skipped_count += 1
        
        return {
            "message": f"Created {len(created_baselines)} baselines from test run",
            "baseline_ids": created_baselines,
            "skipped": skipped_count,
            "note": "Baselines created with URLs captured from screenshots during test execution"
        }
        
    except Exception as e:
        logger.error(f"Failed to auto-create baselines: {e}")
        raise HTTPException(status_code=500, detail=str(e))
