"""Add API testing support tables and enable_api_testing flag

Revision ID: 004
Revises: 003
Create Date: 2025-10-13

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers
revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add API testing tables and enable_api_testing column"""
    
    # Add enable_api_testing column to test_runs
    op.add_column('test_runs', sa.Column('enable_api_testing', sa.Boolean(), nullable=True))
    
    # Set default value for existing rows
    op.execute("UPDATE test_runs SET enable_api_testing = 0")
    
    # Create api_sessions table
    op.create_table(
        'api_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('test_run_id', sa.Integer(), nullable=True),
        sa.Column('session_name', sa.String(), nullable=False),
        sa.Column('source_type', sa.String(), nullable=True),
        sa.Column('environment_data', sa.JSON(), nullable=True),
        sa.Column('base_url', sa.String(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('total_requests', sa.Integer(), nullable=True),
        sa.Column('successful_requests', sa.Integer(), nullable=True),
        sa.Column('failed_requests', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['test_run_id'], ['test_runs.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_api_sessions_id', 'api_sessions', ['id'])
    op.create_index('ix_api_sessions_test_run_id', 'api_sessions', ['test_run_id'])
    op.create_index('ix_api_sessions_source_type', 'api_sessions', ['source_type'])
    
    # Create api_requests table
    op.create_table(
        'api_requests',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('test_step_id', sa.Integer(), nullable=True),
        sa.Column('request_method', sa.String(), nullable=False),
        sa.Column('request_url', sa.String(), nullable=False),
        sa.Column('request_headers', sa.JSON(), nullable=True),
        sa.Column('request_query_params', sa.JSON(), nullable=True),
        sa.Column('request_body', sa.Text(), nullable=True),
        sa.Column('request_body_type', sa.String(), nullable=True),
        sa.Column('response_status', sa.Integer(), nullable=True),
        sa.Column('response_status_text', sa.String(), nullable=True),
        sa.Column('response_headers', sa.JSON(), nullable=True),
        sa.Column('response_body', sa.Text(), nullable=True),
        sa.Column('response_body_type', sa.String(), nullable=True),
        sa.Column('response_time_ms', sa.Integer(), nullable=True),
        sa.Column('resource_type', sa.String(), nullable=True),
        sa.Column('timestamp', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.Column('request_index', sa.Integer(), nullable=True),
        sa.Column('is_editable', sa.Boolean(), nullable=True),
        sa.Column('last_replay_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_replay_status', sa.Integer(), nullable=True),
        sa.Column('replay_count', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['api_sessions.id'], ),
        sa.ForeignKeyConstraint(['test_step_id'], ['test_steps.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_api_requests_id', 'api_requests', ['id'])
    op.create_index('ix_api_requests_session_id', 'api_requests', ['session_id'])
    op.create_index('ix_api_requests_test_step_id', 'api_requests', ['test_step_id'])
    op.create_index('ix_api_requests_request_method', 'api_requests', ['request_method'])
    op.create_index('ix_api_requests_response_status', 'api_requests', ['response_status'])


def downgrade() -> None:
    """Remove API testing tables and enable_api_testing column"""
    
    # Drop indexes first
    op.drop_index('ix_api_requests_response_status', table_name='api_requests')
    op.drop_index('ix_api_requests_request_method', table_name='api_requests')
    op.drop_index('ix_api_requests_test_step_id', table_name='api_requests')
    op.drop_index('ix_api_requests_session_id', table_name='api_requests')
    op.drop_index('ix_api_requests_id', table_name='api_requests')
    
    op.drop_index('ix_api_sessions_source_type', table_name='api_sessions')
    op.drop_index('ix_api_sessions_test_run_id', table_name='api_sessions')
    op.drop_index('ix_api_sessions_id', table_name='api_sessions')
    
    # Drop tables
    op.drop_table('api_requests')
    op.drop_table('api_sessions')
    
    # Remove column from test_runs
    op.drop_column('test_runs', 'enable_api_testing')

