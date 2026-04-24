"""Add performance indexes and constraints

Revision ID: 003
Revises: 002
Create Date: 2025-10-05

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers
revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add indexes and constraints for performance and data integrity"""
    
    # Add indexes to test_runs
    op.create_index('ix_test_runs_status', 'test_runs', ['status'])
    op.create_index('ix_test_runs_created_at', 'test_runs', ['created_at'])
    op.create_index('ix_test_runs_automation_framework', 'test_runs', ['automation_framework'])
    op.create_index('ix_test_runs_status_created_at', 'test_runs', ['status', 'created_at'])
    
    # Add indexes to test_steps
    op.create_index('ix_test_steps_test_run_id', 'test_steps', ['test_run_id'])
    op.create_index('ix_test_steps_status', 'test_steps', ['status'])
    op.create_index('ix_test_steps_step_number', 'test_steps', ['step_number'])
    
    # Add indexes to screenshots
    op.create_index('ix_screenshots_test_step_id', 'screenshots', ['test_step_id'])
    op.create_index('ix_screenshots_captured_at', 'screenshots', ['captured_at'])
    
    # Add indexes to test_suites
    op.create_index('ix_test_suites_suite_type', 'test_suites', ['suite_type'])
    op.create_index('ix_test_suites_category', 'test_suites', ['category'])
    op.create_index('ix_test_suites_is_public', 'test_suites', ['is_public'])
    op.create_index('ix_test_suites_created_at', 'test_suites', ['created_at'])
    
    # Add indexes to visual_baselines
    op.create_index('ix_visual_baselines_name', 'visual_baselines', ['name'])
    op.create_index('ix_visual_baselines_is_active', 'visual_baselines', ['is_active'])
    op.create_index('ix_visual_baselines_created_at', 'visual_baselines', ['created_at'])
    
    # Add indexes to visual_regressions
    op.create_index('ix_visual_regressions_test_run_id', 'visual_regressions', ['test_run_id'])
    op.create_index('ix_visual_regressions_baseline_id', 'visual_regressions', ['baseline_id'])
    op.create_index('ix_visual_regressions_status', 'visual_regressions', ['status'])
    op.create_index('ix_visual_regressions_step_number', 'visual_regressions', ['step_number'])
    
    # Add indexes to visual_anomalies
    op.create_index('ix_visual_anomalies_regression_id', 'visual_anomalies', ['regression_id'])
    op.create_index('ix_visual_anomalies_anomaly_type', 'visual_anomalies', ['anomaly_type'])
    op.create_index('ix_visual_anomalies_confidence', 'visual_anomalies', ['confidence'])
    
    # Add indexes to selenium_test_cases
    op.create_index('ix_selenium_test_cases_test_type', 'selenium_test_cases', ['test_type'])
    op.create_index('ix_selenium_test_cases_created_at', 'selenium_test_cases', ['created_at'])
    
    # Add indexes to execution_logs
    op.create_index('ix_execution_logs_test_run_id', 'execution_logs', ['test_run_id'])
    op.create_index('ix_execution_logs_level', 'execution_logs', ['level'])
    op.create_index('ix_execution_logs_timestamp', 'execution_logs', ['timestamp'])
    
    # Add indexes to root_cause_analysis
    op.create_index('ix_root_cause_analysis_test_run_id', 'root_cause_analysis', ['test_run_id'])
    op.create_index('ix_root_cause_analysis_created_at', 'root_cause_analysis', ['created_at'])
    
    # Add CHECK constraints
    op.create_check_constraint(
        'check_test_runs_status',
        'test_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')"
    )
    
    op.create_check_constraint(
        'check_test_steps_status',
        'test_steps',
        "status IN ('pending', 'running', 'passed', 'failed', 'skipped')"
    )
    
    op.create_check_constraint(
        'check_visual_regressions_status',
        'visual_regressions',
        "status IN ('passed', 'failed', 'pending')"
    )
    
    op.create_check_constraint(
        'check_visual_anomalies_confidence',
        'visual_anomalies',
        "confidence >= 0 AND confidence <= 100"
    )
    
    op.create_check_constraint(
        'check_execution_logs_level',
        'execution_logs',
        "level IN ('debug', 'info', 'warning', 'error')"
    )


def downgrade() -> None:
    """Remove indexes and constraints"""
    
    # Remove CHECK constraints
    op.drop_constraint('check_execution_logs_level', 'execution_logs', type_='check')
    op.drop_constraint('check_visual_anomalies_confidence', 'visual_anomalies', type_='check')
    op.drop_constraint('check_visual_regressions_status', 'visual_regressions', type_='check')
    op.drop_constraint('check_test_steps_status', 'test_steps', type_='check')
    op.drop_constraint('check_test_runs_status', 'test_runs', type_='check')
    
    # Remove indexes
    op.drop_index('ix_root_cause_analysis_created_at', table_name='root_cause_analysis')
    op.drop_index('ix_root_cause_analysis_test_run_id', table_name='root_cause_analysis')
    op.drop_index('ix_execution_logs_timestamp', table_name='execution_logs')
    op.drop_index('ix_execution_logs_level', table_name='execution_logs')
    op.drop_index('ix_execution_logs_test_run_id', table_name='execution_logs')
    op.drop_index('ix_selenium_test_cases_created_at', table_name='selenium_test_cases')
    op.drop_index('ix_selenium_test_cases_test_type', table_name='selenium_test_cases')
    op.drop_index('ix_visual_anomalies_confidence', table_name='visual_anomalies')
    op.drop_index('ix_visual_anomalies_anomaly_type', table_name='visual_anomalies')
    op.drop_index('ix_visual_anomalies_regression_id', table_name='visual_anomalies')
    op.drop_index('ix_visual_regressions_step_number', table_name='visual_regressions')
    op.drop_index('ix_visual_regressions_status', table_name='visual_regressions')
    op.drop_index('ix_visual_regressions_baseline_id', table_name='visual_regressions')
    op.drop_index('ix_visual_regressions_test_run_id', table_name='visual_regressions')
    op.drop_index('ix_visual_baselines_created_at', table_name='visual_baselines')
    op.drop_index('ix_visual_baselines_is_active', table_name='visual_baselines')
    op.drop_index('ix_visual_baselines_name', table_name='visual_baselines')
    op.drop_index('ix_test_suites_created_at', table_name='test_suites')
    op.drop_index('ix_test_suites_is_public', table_name='test_suites')
    op.drop_index('ix_test_suites_category', table_name='test_suites')
    op.drop_index('ix_test_suites_suite_type', table_name='test_suites')
    op.drop_index('ix_screenshots_captured_at', table_name='screenshots')
    op.drop_index('ix_screenshots_test_step_id', table_name='screenshots')
    op.drop_index('ix_test_steps_step_number', table_name='test_steps')
    op.drop_index('ix_test_steps_status', table_name='test_steps')
    op.drop_index('ix_test_steps_test_run_id', table_name='test_steps')
    op.drop_index('ix_test_runs_status_created_at', table_name='test_runs')
    op.drop_index('ix_test_runs_automation_framework', table_name='test_runs')
    op.drop_index('ix_test_runs_created_at', table_name='test_runs')
    op.drop_index('ix_test_runs_status', table_name='test_runs')
