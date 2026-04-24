"""
Root Cause Analysis API Routes

Provides endpoints for AI-driven root cause analysis of test failures
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Optional
import logging
import os

from app.core.database import get_db
from app.models.models import RootCauseAnalysis, RCAEvidence, RCAInsight, TestRun
from app.schemas.schemas import (
    RootCauseAnalysisCreate, RootCauseAnalysisResponse,
    RCAEvidenceResponse, RCAInsightResponse,
    RCAAnalysisRequest, RCAAnalysisStatus
)
from app.services.root_cause_analysis_service import RootCauseAnalysisService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/root-cause-analysis", tags=["root-cause-analysis"])

# Initialize service
rca_service = RootCauseAnalysisService()

@router.post("/trigger", response_model=dict)
async def trigger_analysis(
    request: RCAAnalysisRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Trigger a new root cause analysis for a failed test
    
    This endpoint starts the comprehensive RCA process:
    1. Collects all available evidence
    2. Analyzes evidence with AI
    3. Generates actionable insights
    4. Provides real-time updates via WebSocket
    """
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == request.test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Check if analysis already exists and is in progress
        existing_rca = db.query(RootCauseAnalysis).filter(
            RootCauseAnalysis.test_run_id == request.test_run_id,
            RootCauseAnalysis.test_step_id == request.test_step_id,
            RootCauseAnalysis.status.in_(["pending", "analyzing"])
        ).first()
        
        if existing_rca:
            return {
                "message": "Analysis already in progress",
                "rca_id": existing_rca.id,
                "status": existing_rca.status
            }
        
        # Trigger new analysis
        rca_id = await rca_service.trigger_analysis(
            db=db,
            test_run_id=request.test_run_id,
            test_step_id=request.test_step_id,
            trigger_reason=request.trigger_reason
        )
        
        return {
            "message": "Root cause analysis started",
            "rca_id": rca_id,
            "status": "pending",
            "estimated_duration": "2-5 minutes"
        }
        
    except Exception as e:
        logger.error(f"Failed to trigger RCA: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/retry/{rca_id}", response_model=dict)
async def retry_analysis(
    rca_id: int,
    db: Session = Depends(get_db)
):
    """
    Retry analysis for an existing RCA record that may have failed or gotten stuck
    """
    try:
        # Find the RCA record
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="RCA not found")
        
        # Reset status to pending and clear completion timestamp
        rca.status = "pending"
        rca.analysis_completed_at = None
        db.commit()
        
        # Trigger analysis with fresh session
        import asyncio
        asyncio.create_task(rca_service._perform_analysis_with_fresh_session(rca_id))
        
        logger.info(f"Retrying RCA analysis for {rca_id}")
        return {"message": f"Analysis retry triggered for RCA {rca_id}", "rca_id": rca_id}
        
    except Exception as e:
        logger.error(f"Failed to retry RCA {rca_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retry analysis: {str(e)}")

@router.get("/analyses/{rca_id}", response_model=RootCauseAnalysisResponse)
async def get_analysis(rca_id: int, db: Session = Depends(get_db)):
    """Get a specific root cause analysis with all details"""
    try:
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="Root cause analysis not found")
        
        return RootCauseAnalysisResponse.from_orm(rca)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get RCA {rca_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/test-runs/{test_run_id}/analyses", response_model=List[RootCauseAnalysisResponse])
async def get_analyses_for_test_run(test_run_id: int, db: Session = Depends(get_db)):
    """Get all root cause analyses for a specific test run"""
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        analyses = await rca_service.get_analyses_for_test_run(db, test_run_id)
        return [RootCauseAnalysisResponse.from_orm(rca) for rca in analyses]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get RCA analyses for test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analyses/{rca_id}/status", response_model=RCAAnalysisStatus)
async def get_analysis_status(rca_id: int, db: Session = Depends(get_db)):
    """Get the current status of a root cause analysis"""
    try:
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="Root cause analysis not found")
        
        # Calculate progress based on status
        progress_map = {
            "pending": 5,
            "analyzing": 50,
            "completed": 100,
            "failed": 0
        }
        
        stage_map = {
            "pending": "initializing",
            "analyzing": "analyzing_evidence",
            "completed": "completed",
            "failed": "failed"
        }
        
        evidence_count = len(rca.evidence_items)
        analyzed_evidence = len([e for e in rca.evidence_items if e.analyzed])
        insights_count = len(rca.insights)
        
        return RCAAnalysisStatus(
            rca_id=rca.id,
            status=rca.status,
            progress_percentage=progress_map.get(rca.status, 0),
            current_stage=stage_map.get(rca.status, "unknown"),
            estimated_completion_time=None,  # Could calculate based on average duration
            evidence_collected=evidence_count,
            evidence_analyzed=analyzed_evidence,
            insights_generated=insights_count
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get RCA status {rca_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analyses/{rca_id}/evidence", response_model=List[RCAEvidenceResponse])
async def get_analysis_evidence(rca_id: int, db: Session = Depends(get_db)):
    """Get all evidence collected for a root cause analysis"""
    try:
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="Root cause analysis not found")
        
        return [RCAEvidenceResponse.from_orm(evidence) for evidence in rca.evidence_items]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get RCA evidence {rca_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analyses/{rca_id}/insights", response_model=List[RCAInsightResponse])
async def get_analysis_insights(rca_id: int, db: Session = Depends(get_db)):
    """Get all insights generated for a root cause analysis"""
    try:
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="Root cause analysis not found")
        
        return [RCAInsightResponse.from_orm(insight) for insight in rca.insights]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get RCA insights {rca_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/evidence/{evidence_id}/content")
async def get_evidence_content(evidence_id: int, db: Session = Depends(get_db)):
    """Get the raw content of a specific piece of evidence"""
    try:
        evidence = db.query(RCAEvidence).filter(RCAEvidence.id == evidence_id).first()
        if not evidence:
            raise HTTPException(status_code=404, detail="Evidence not found")
        
        # Return appropriate content based on evidence type
        if evidence.evidence_type in ["screenshot", "video"]:
            # For binary content, return metadata and file path
            return {
                "evidence_id": evidence.id,
                "evidence_type": evidence.evidence_type,
                "file_path": evidence.file_path,
                "mime_type": evidence.mime_type,
                "metadata": evidence.evidence_metadata,
                "message": "Binary content available via file_path"
            }
        else:
            # For text content, return directly
            return {
                "evidence_id": evidence.id,
                "evidence_type": evidence.evidence_type,
                "content": evidence.content,
                "mime_type": evidence.mime_type,
                "metadata": evidence.evidence_metadata
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get evidence content {evidence_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/evidence/{evidence_id}/download")
async def download_evidence(evidence_id: int, db: Session = Depends(get_db)):
    """Download evidence file"""
    try:
        from fastapi.responses import Response
        import os
        
        evidence = db.query(RCAEvidence).filter(RCAEvidence.id == evidence_id).first()
        if not evidence:
            raise HTTPException(status_code=404, detail="Evidence not found")
        
        # Generate filename
        timestamp = evidence.collected_at.strftime("%Y%m%d_%H%M%S")
        filename = f"rca_evidence_{evidence.id}_{evidence.evidence_type}_{timestamp}"
        
        # Handle different evidence types
        if evidence.evidence_type in ["screenshot", "video"]:
            # Binary content
            if evidence.file_path and os.path.exists(evidence.file_path):
                with open(evidence.file_path, "rb") as f:
                    content = f.read()
                
                # Determine file extension
                ext = ".png" if evidence.evidence_type == "screenshot" else ".webm"
                filename += ext
                
                return Response(
                    content=content,
                    media_type=evidence.mime_type or "application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename={filename}"}
                )
            else:
                raise HTTPException(status_code=404, detail="Evidence file not found")
        
        else:
            # Text content
            content = evidence.content or ""
            
            # Determine file extension based on evidence type
            ext_map = {
                "console_log": ".json",
                "network_traffic": ".json", 
                "page_source": ".html",
                "browser_state": ".json"
            }
            ext = ext_map.get(evidence.evidence_type, ".txt")
            filename += ext
            
            return Response(
                content=content.encode('utf-8'),
                media_type=evidence.mime_type or "text/plain",
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to download evidence {evidence_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analyses/{rca_id}/export")
async def export_analysis(rca_id: int, format: str = "json", db: Session = Depends(get_db)):
    """Export complete RCA analysis as JSON or Markdown"""
    try:
        import json
        from fastapi.responses import Response
        
        # Validate format parameter
        if format not in ["json", "markdown"]:
            raise HTTPException(status_code=400, detail="Format must be 'json' or 'markdown'")
        
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="Root cause analysis not found")
        
        # Ensure relationships are loaded
        evidence_items = rca.evidence_items or []
        insights = rca.insights or []
        
        # Generate timestamp for filename
        timestamp = rca.created_at.strftime("%Y%m%d_%H%M%S")
        
        if format == "json":
            # Build complete export data
            export_data = {
                "rca_id": rca.id,
                "test_run_id": rca.test_run_id,
                "test_step_id": rca.test_step_id,
                "status": rca.status,
                "root_cause_summary": rca.root_cause_summary,
                "error_classification": rca.error_classification,
                "confidence_score": rca.confidence_score,
                "created_at": rca.created_at.isoformat(),
                "analysis_completed_at": rca.analysis_completed_at.isoformat() if rca.analysis_completed_at else None,
                "evidence": [
                    {
                        "id": evidence.id,
                        "evidence_type": evidence.evidence_type,
                        "content": evidence.content,
                        "metadata": evidence.evidence_metadata,
                        "collected_at": evidence.collected_at.isoformat(),
                        "collection_method": evidence.collection_method,
                        "file_size_bytes": evidence.file_size_bytes,
                        "mime_type": evidence.mime_type
                    }
                    for evidence in evidence_items
                ],
                "insights": [
                    {
                        "id": insight.id,
                        "insight_type": insight.insight_type,
                        "title": insight.title,
                        "description": insight.description,
                        "severity": insight.severity,
                        "confidence": insight.confidence,
                        "suggested_action": insight.suggested_action,
                        "code_snippet": insight.code_snippet,
                        "documentation_links": insight.documentation_links,
                        "evidence_ids": insight.evidence_ids,
                        "source_location": insight.source_location,
                        "created_at": insight.created_at.isoformat()
                    }
                    for insight in insights
                ]
            }
            
            filename = f"rca_analysis_{rca.id}_{timestamp}.json"
            content = json.dumps(export_data, indent=2, ensure_ascii=False)
            
            return Response(
                content=content.encode('utf-8'),
                media_type="application/json",
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        
        elif format == "markdown":
            # Generate Markdown content
            markdown_content = f"""# Root Cause Analysis Report

## Analysis Overview
- **RCA ID**: {rca.id}
- **Test Run ID**: {rca.test_run_id}
- **Test Step ID**: {rca.test_step_id or 'N/A'}
- **Status**: {rca.status}
- **Created**: {rca.created_at.strftime('%Y-%m-%d %H:%M:%S')}
- **Completed**: {rca.analysis_completed_at.strftime('%Y-%m-%d %H:%M:%S') if rca.analysis_completed_at else 'In Progress'}

## Root Cause Summary
{rca.root_cause_summary or 'No summary available'}

## Error Classification
**Type**: {rca.error_classification or 'Not classified'}  
**Confidence Score**: {rca.confidence_score or 0}%

## Likely Causes
"""
            
            # Add likely causes if available
            if rca.likely_causes:
                try:
                    causes = json.loads(rca.likely_causes) if isinstance(rca.likely_causes, str) else rca.likely_causes
                    for i, cause in enumerate(causes, 1):
                        if isinstance(cause, dict):
                            markdown_content += f"{i}. **{cause.get('cause', 'Unknown')}** (Confidence: {cause.get('confidence', 0)}%)\n"
                        else:
                            markdown_content += f"{i}. {cause}\n"
                except:
                    markdown_content += f"{rca.likely_causes}\n"
            else:
                markdown_content += "No likely causes identified.\n"
            
            # Add suggested fixes
            markdown_content += "\n## Suggested Fixes\n"
            if rca.suggested_fixes:
                try:
                    fixes = json.loads(rca.suggested_fixes) if isinstance(rca.suggested_fixes, str) else rca.suggested_fixes
                    for i, fix in enumerate(fixes, 1):
                        if isinstance(fix, dict):
                            markdown_content += f"{i}. **{fix.get('fix', 'Unknown')}**\n"
                            if fix.get('description'):
                                markdown_content += f"   - {fix.get('description')}\n"
                        else:
                            markdown_content += f"{i}. {fix}\n"
                except:
                    markdown_content += f"{rca.suggested_fixes}\n"
            else:
                markdown_content += "No suggested fixes available.\n"
            
            # Add prevention tips
            markdown_content += "\n## Prevention Tips\n"
            if rca.prevention_tips:
                try:
                    tips = json.loads(rca.prevention_tips) if isinstance(rca.prevention_tips, str) else rca.prevention_tips
                    for i, tip in enumerate(tips, 1):
                        if isinstance(tip, dict):
                            markdown_content += f"{i}. **{tip.get('tip', 'Unknown')}**\n"
                            if tip.get('description'):
                                markdown_content += f"   - {tip.get('description')}\n"
                        else:
                            markdown_content += f"{i}. {tip}\n"
                except:
                    markdown_content += f"{rca.prevention_tips}\n"
            else:
                markdown_content += "No prevention tips available.\n"
            
            # Add insights
            if insights:
                markdown_content += "\n## Insights\n"
                for insight in insights:
                    markdown_content += f"\n### {insight.title}\n"
                    markdown_content += f"**Type**: {insight.insight_type}  \n"
                    markdown_content += f"**Severity**: {insight.severity}  \n"
                    markdown_content += f"**Confidence**: {insight.confidence}%  \n\n"
                    markdown_content += f"{insight.description}\n\n"
                    
                    if insight.suggested_action:
                        markdown_content += f"**Suggested Action**: {insight.suggested_action}\n\n"
                    
                    if insight.code_snippet:
                        markdown_content += f"**Code Snippet**:\n```\n{insight.code_snippet}\n```\n\n"
            
            # Add evidence summary
            if evidence_items:
                markdown_content += "\n## Evidence Summary\n"
                evidence_by_type = {}
                for evidence in evidence_items:
                    if evidence.evidence_type not in evidence_by_type:
                        evidence_by_type[evidence.evidence_type] = []
                    evidence_by_type[evidence.evidence_type].append(evidence)
                
                for evidence_type, items in evidence_by_type.items():
                    markdown_content += f"\n### {evidence_type.replace('_', ' ').title()}\n"
                    for evidence in items:
                        markdown_content += f"- **ID {evidence.id}**: Collected via {evidence.collection_method} at {evidence.collected_at.strftime('%Y-%m-%d %H:%M:%S')}\n"
                        if evidence.file_size_bytes:
                            markdown_content += f"  - Size: {evidence.file_size_bytes} bytes\n"
                        if evidence.mime_type:
                            markdown_content += f"  - Type: {evidence.mime_type}\n"
            
            # Add metadata
            markdown_content += f"\n---\n*Report generated on {timestamp}*"
            
            filename = f"rca_analysis_{rca.id}_{timestamp}.md"
            
            return Response(
                content=markdown_content.encode('utf-8'),
                media_type="text/markdown",
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        logger.error(f"Failed to export RCA analysis {rca_id}: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")

@router.delete("/analyses/{rca_id}")
async def delete_analysis(rca_id: int, db: Session = Depends(get_db)):
    """Delete a root cause analysis and all associated data"""
    try:
        rca = db.query(RootCauseAnalysis).filter(RootCauseAnalysis.id == rca_id).first()
        if not rca:
            raise HTTPException(status_code=404, detail="Root cause analysis not found")
        
        # Delete associated evidence files if they exist
        for evidence in rca.evidence_items:
            if evidence.file_path and os.path.exists(evidence.file_path):
                try:
                    os.remove(evidence.file_path)
                except Exception as e:
                    logger.warning(f"Failed to delete evidence file {evidence.file_path}: {e}")
        
        # Delete the RCA (cascade will handle related records)
        db.delete(rca)
        db.commit()
        
        return {"message": "Root cause analysis deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete RCA {rca_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/statistics")
async def get_rca_statistics(db: Session = Depends(get_db)):
    """Get overall statistics about root cause analyses"""
    try:
        from sqlalchemy import func
        
        # Get basic counts
        total_analyses = db.query(func.count(RootCauseAnalysis.id)).scalar()
        completed_analyses = db.query(func.count(RootCauseAnalysis.id)).filter(
            RootCauseAnalysis.status == "completed"
        ).scalar()
        
        # Get classification breakdown
        classifications = db.query(
            RootCauseAnalysis.error_classification,
            func.count(RootCauseAnalysis.id)
        ).filter(
            RootCauseAnalysis.error_classification.isnot(None)
        ).group_by(RootCauseAnalysis.error_classification).all()
        
        # Get average analysis time
        avg_duration = db.query(func.avg(RootCauseAnalysis.analysis_duration_ms)).filter(
            RootCauseAnalysis.analysis_duration_ms.isnot(None)
        ).scalar()
        
        # Get confidence score distribution
        avg_confidence = db.query(func.avg(RootCauseAnalysis.confidence_score)).filter(
            RootCauseAnalysis.confidence_score > 0
        ).scalar()
        
        return {
            "total_analyses": total_analyses or 0,
            "completed_analyses": completed_analyses or 0,
            "success_rate": (completed_analyses / total_analyses * 100) if total_analyses > 0 else 0,
            "average_duration_ms": int(avg_duration) if avg_duration else 0,
            "average_confidence_score": int(avg_confidence) if avg_confidence else 0,
            "error_classifications": dict(classifications) if classifications else {},
            "most_common_issues": [
                {"type": "Network", "count": dict(classifications).get("Network", 0)},
                {"type": "UI", "count": dict(classifications).get("UI", 0)},
                {"type": "Authentication", "count": dict(classifications).get("Authentication", 0)}
            ]
        }
        
    except Exception as e:
        logger.error(f"Failed to get RCA statistics: {e}")
        raise HTTPException(status_code=500, detail=str(e))
