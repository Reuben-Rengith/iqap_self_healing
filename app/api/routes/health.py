"""
Health Check Endpoints

Provides liveness and readiness probes for monitoring
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
import logging

from app.core.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
async def health_check():
    """
    Basic health check - liveness probe
    
    Returns 200 if application is running
    """
    return {
        "status": "healthy",
        "service": "iQAP",
        "version": "1.0.0"
    }


@router.get("/health/ready")
async def readiness_check(db: Session = Depends(get_db)):
    """
    Readiness check - checks if service is ready to accept traffic
    
    Checks:
    - Database connectivity
    - Critical dependencies
    
    Returns 200 if ready, 503 if not ready
    """
    checks = {
        "database": False,
        "overall": False
    }
    
    try:
        # Check database
        db.execute(text("SELECT 1"))
        checks["database"] = True
        
        # Add more checks here as needed
        # - Redis connection
        # - External API availability
        # - File storage access
        
        # Overall status
        checks["overall"] = all([
            checks["database"],
            # Add other critical checks
        ])
        
        if not checks["overall"]:
            raise HTTPException(status_code=503, detail="Service not ready")
        
        return {
            "status": "ready",
            "checks": checks
        }
        
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not ready",
                "checks": checks,
                "error": str(e)
            }
        )


@router.get("/health/live")
async def liveness_check():
    """
    Liveness check - checks if application is alive
    
    Should only fail if application is completely broken
    Returns 200 if alive
    """
    return {
        "status": "alive",
        "service": "iQAP"
    }
