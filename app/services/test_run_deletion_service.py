"""
Fast test-run deletion using bulk SQL deletes.

ORM cascade loads related rows (including LargeBinary screenshots) into Python,
which is very slow for test runs with visual regression / RCA data.
"""
import logging
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.models.models import (
    ApiPerformanceTestResult,
    ApiRequest,
    ApiSession,
    ExecutionLog,
    HealingAlternative,
    RCAEvidence,
    RCAInsight,
    RootCauseAnalysis,
    Screenshot,
    SelfHealingEvent,
    TestRun,
    TestStep,
    VisualAnomaly,
    VisualRegression,
    suite_test_runs,
)

logger = logging.getLogger(__name__)


def delete_test_run_cascade(db: Session, test_run_id: int) -> None:
    """Delete a test run and all related rows without loading blob columns."""
    step_ids_sq = select(TestStep.id).where(TestStep.test_run_id == test_run_id)
    healing_event_ids_sq = select(SelfHealingEvent.id).where(
        SelfHealingEvent.test_run_id == test_run_id
    )
    rca_ids_sq = select(RootCauseAnalysis.id).where(
        RootCauseAnalysis.test_run_id == test_run_id
    )
    vr_ids_sq = select(VisualRegression.id).where(
        VisualRegression.test_run_id == test_run_id
    )
    session_ids_sq = select(ApiSession.id).where(ApiSession.test_run_id == test_run_id)

    # Child tables first (respect FK order)
    db.execute(
        delete(HealingAlternative).where(
            HealingAlternative.healing_event_id.in_(healing_event_ids_sq)
        )
    )
    db.execute(
        delete(SelfHealingEvent).where(SelfHealingEvent.test_run_id == test_run_id)
    )
    db.execute(delete(RCAInsight).where(RCAInsight.rca_id.in_(rca_ids_sq)))
    db.execute(delete(RCAEvidence).where(RCAEvidence.rca_id.in_(rca_ids_sq)))
    db.execute(
        delete(RootCauseAnalysis).where(RootCauseAnalysis.test_run_id == test_run_id)
    )
    db.execute(
        delete(VisualAnomaly).where(VisualAnomaly.visual_regression_id.in_(vr_ids_sq))
    )
    db.execute(
        delete(VisualRegression).where(VisualRegression.test_run_id == test_run_id)
    )
    db.execute(delete(ExecutionLog).where(ExecutionLog.test_run_id == test_run_id))
    db.execute(
        delete(ApiRequest).where(
            or_(
                ApiRequest.test_step_id.in_(step_ids_sq),
                ApiRequest.session_id.in_(session_ids_sq),
            )
        )
    )
    db.execute(
        delete(ApiPerformanceTestResult).where(
            ApiPerformanceTestResult.session_id.in_(session_ids_sq)
        )
    )
    db.execute(delete(ApiSession).where(ApiSession.test_run_id == test_run_id))
    db.execute(delete(Screenshot).where(Screenshot.test_run_id == test_run_id))
    db.execute(delete(TestStep).where(TestStep.test_run_id == test_run_id))
    db.execute(
        delete(suite_test_runs).where(suite_test_runs.c.test_run_id == test_run_id)
    )
    db.execute(delete(TestRun).where(TestRun.id == test_run_id))

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    logger.info("Bulk-deleted test run %s and related data", test_run_id)
