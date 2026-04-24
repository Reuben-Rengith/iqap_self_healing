"""API routes for self-healing management."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.core.database import get_db
from app.services.self_healing_service import SelfHealingService
from app.schemas.schemas import (
    SelfHealingConfigCreate,
    SelfHealingConfigUpdate,
    SelfHealingConfigResponse,
    SelfHealingEventResponse,
    SelfHealingEventWithAlternatives,
    HealingApprovalRequest,
    HealingRejectionRequest,
    SelfHealingStatsResponse,
    SelfHealingLearningResponse,
    HealingAlternativeResponse
)
from app.models.models import SelfHealingConfig, SelfHealingEvent, HealingAlternative, SelfHealingLearning

router = APIRouter(prefix="/self-healing", tags=["self-healing"])


@router.post("/configs", response_model=SelfHealingConfigResponse)
async def create_healing_config(
    config: SelfHealingConfigCreate,
    db: Session = Depends(get_db)
):
    """Create a new self-healing configuration"""
    service = SelfHealingService(db=db)
    result = service.create_config(**config.model_dump())
    return result


@router.get("/configs", response_model=List[SelfHealingConfigResponse])
async def list_healing_configs(
    test_suite_id: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db)
):
    """List all self-healing configurations"""
    query = db.query(SelfHealingConfig)
    
    if test_suite_id is not None:
        query = query.filter(SelfHealingConfig.test_suite_id == test_suite_id)
    if is_active is not None:
        query = query.filter(SelfHealingConfig.is_active == is_active)
    
    configs = query.order_by(SelfHealingConfig.created_at.desc()).all()
    return configs


@router.get("/configs/{config_id}", response_model=SelfHealingConfigResponse)
async def get_healing_config(
    config_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific self-healing configuration"""
    service = SelfHealingService(db=db)
    config = service.get_config(config_id)
    
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    return config


@router.get("/configs/default/active", response_model=SelfHealingConfigResponse)
async def get_default_config(db: Session = Depends(get_db)):
    """Get the default active self-healing configuration"""
    service = SelfHealingService(db=db)
    config = service.get_default_config()
    
    if not config:
        raise HTTPException(status_code=404, detail="No default configuration found")
    
    return config


@router.put("/configs/{config_id}", response_model=SelfHealingConfigResponse)
async def update_healing_config(
    config_id: int,
    config_update: SelfHealingConfigUpdate,
    db: Session = Depends(get_db)
):
    """Update a self-healing configuration"""
    service = SelfHealingService(db=db)
    
    # Only include non-None values
    update_data = {k: v for k, v in config_update.model_dump().items() if v is not None}
    
    result = service.update_config(config_id, **update_data)
    
    if not result:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    return result


@router.delete("/configs/{config_id}")
async def delete_healing_config(
    config_id: int,
    db: Session = Depends(get_db)
):
    """Delete a self-healing configuration"""
    config = db.query(SelfHealingConfig).filter(SelfHealingConfig.id == config_id).first()
    
    if not config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    db.delete(config)
    db.commit()
    
    return {"success": True, "message": "Configuration deleted"}


@router.get("/events", response_model=List[SelfHealingEventResponse])
async def list_healing_events(
    test_run_id: Optional[int] = Query(None),
    test_step_id: Optional[int] = Query(None),
    healing_status: Optional[str] = Query(None),
    approval_status: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db)
):
    """List self-healing events with step details"""
    from app.models.models import TestStep
    
    # Join with TestStep to get description, step_number, etc.
    query = db.query(SelfHealingEvent).join(
        TestStep, 
        SelfHealingEvent.test_step_id == TestStep.id,
        isouter=True  # Left join in case step was deleted
    )
    
    if test_run_id is not None:
        query = query.filter(SelfHealingEvent.test_run_id == test_run_id)
    if test_step_id is not None:
        query = query.filter(SelfHealingEvent.test_step_id == test_step_id)
    if healing_status:
        query = query.filter(SelfHealingEvent.healing_status == healing_status)
    if approval_status:
        query = query.filter(SelfHealingEvent.approval_status == approval_status)
    
    events = query.order_by(SelfHealingEvent.created_at.desc()).limit(limit).all()
    
    # Enrich events with step details
    enriched_events = []
    for event in events:
        step = db.query(TestStep).filter(TestStep.id == event.test_step_id).first()
        event_dict = {
            **{c.name: getattr(event, c.name) for c in event.__table__.columns},
            'step_description': step.description if step else None,
            'step_number': step.step_number if step else None,
        }
        enriched_events.append(event_dict)
    
    return enriched_events


@router.get("/events/{event_id}", response_model=SelfHealingEventWithAlternatives)
async def get_healing_event(
    event_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific healing event with all alternatives tried"""
    from app.models.models import TestStep
    
    event = db.query(SelfHealingEvent).filter(SelfHealingEvent.id == event_id).first()
    
    if not event:
        raise HTTPException(status_code=404, detail="Healing event not found")
    
    # Get step details
    step = db.query(TestStep).filter(TestStep.id == event.test_step_id).first()
    
    # Get alternatives
    alternatives = db.query(HealingAlternative).filter(
        HealingAlternative.healing_event_id == event_id
    ).order_by(HealingAlternative.attempt_order).all()
    
    # Convert to response model
    event_dict = {
        "id": event.id,
        "test_run_id": event.test_run_id,
        "test_step_id": event.test_step_id,
        "config_id": event.config_id,
        "original_selector": event.original_selector,
        "original_action": event.original_action,
        "failure_reason": event.failure_reason,
        "healing_status": event.healing_status,
        "healing_started_at": event.healing_started_at,
        "healing_completed_at": event.healing_completed_at,
        "healing_duration_ms": event.healing_duration_ms,
        "attempts_made": event.attempts_made,
        "healed_selector": event.healed_selector,
        "healing_strategy": event.healing_strategy,
        "confidence_score": event.confidence_score,
        "ai_suggestions": event.ai_suggestions,
        "approval_status": event.approval_status,
        "approved_by": event.approved_by,
        "approved_at": event.approved_at,
        "applied_to_test": event.applied_to_test,
        "subsequent_runs": event.subsequent_runs,
        "subsequent_successes": event.subsequent_successes,
        "success_rate": event.success_rate,
        "notes": event.notes,
        "created_at": event.created_at,
        "step_description": step.description if step else None,
        "step_number": step.step_number if step else None,
        "alternatives": alternatives
    }
    
    return event_dict


@router.post("/events/{event_id}/approve")
async def approve_healing(
    event_id: int,
    approval: HealingApprovalRequest,
    db: Session = Depends(get_db)
):
    """Approve a healing event and optionally apply to test"""
    service = SelfHealingService(db=db)
    result = service.approve_healing(
        event_id,
        approval.approved_by,
        approval.apply_to_test
    )
    
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result.get("error", "Unknown error"))
    
    return result


@router.post("/events/{event_id}/reject")
async def reject_healing(
    event_id: int,
    rejection: HealingRejectionRequest,
    db: Session = Depends(get_db)
):
    """Reject a healing event"""
    service = SelfHealingService(db=db)
    result = service.reject_healing(
        event_id,
        rejection.rejected_by,
        rejection.reason
    )
    
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result.get("error", "Unknown error"))
    
    return result


@router.get("/stats", response_model=SelfHealingStatsResponse)
async def get_healing_stats(
    test_run_id: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    """Get self-healing statistics"""
    service = SelfHealingService(db=db)
    stats = service.get_healing_stats(test_run_id)
    return stats


@router.get("/learnings", response_model=List[SelfHealingLearningResponse])
async def list_learnings(
    is_global: Optional[bool] = Query(None),
    min_success_rate: int = Query(0, ge=0, le=100),
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db)
):
    """List healing learnings/patterns"""
    query = db.query(SelfHealingLearning)
    
    if is_global is not None:
        query = query.filter(SelfHealingLearning.is_global == is_global)
    
    query = query.filter(SelfHealingLearning.success_rate >= min_success_rate)
    
    learnings = query.order_by(
        SelfHealingLearning.success_rate.desc(),
        SelfHealingLearning.times_applied.desc()
    ).limit(limit).all()
    
    return learnings


@router.get("/learnings/{learning_id}", response_model=SelfHealingLearningResponse)
async def get_learning(
    learning_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific healing learning pattern"""
    learning = db.query(SelfHealingLearning).filter(
        SelfHealingLearning.id == learning_id
    ).first()
    
    if not learning:
        raise HTTPException(status_code=404, detail="Learning not found")
    
    return learning


@router.delete("/learnings/{learning_id}")
async def delete_learning(
    learning_id: int,
    db: Session = Depends(get_db)
):
    """Delete a healing learning pattern"""
    learning = db.query(SelfHealingLearning).filter(
        SelfHealingLearning.id == learning_id
    ).first()
    
    if not learning:
        raise HTTPException(status_code=404, detail="Learning not found")
    
    db.delete(learning)
    db.commit()
    
    return {"success": True, "message": "Learning deleted"}


@router.post("/learnings/{learning_id}/promote")
async def promote_learning_to_global(
    learning_id: int,
    db: Session = Depends(get_db)
):
    """Promote a learning pattern to global (shared across all tests)"""
    learning = db.query(SelfHealingLearning).filter(
        SelfHealingLearning.id == learning_id
    ).first()
    
    if not learning:
        raise HTTPException(status_code=404, detail="Learning not found")
    
    learning.is_global = True
    db.commit()
    
    return {"success": True, "message": "Learning promoted to global"}

