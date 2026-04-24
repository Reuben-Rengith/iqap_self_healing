"""
Add action column to visual_baselines table

This enables matching baselines by URL + ACTION + SELECTOR instead of just URL.
This solves the problem of multiple steps having the same URL but different page states.

Revision ID: add_action_to_baselines
Revises: previous_migration
Create Date: 2025-10-25
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = 'add_action_to_baselines'
down_revision = None  # Update with actual previous revision
branch_labels = None
depends_on = None


def upgrade():
    # Add action column to visual_baselines table
    op.add_column('visual_baselines', 
        sa.Column('action', sa.String(), nullable=True)
    )
    
    # Add index for fast lookup by url_pattern + action + selector
    op.create_index(
        'idx_baselines_url_action_selector',
        'visual_baselines',
        ['url_pattern', 'action', 'selector'],
        unique=False
    )


def downgrade():
    # Remove index
    op.drop_index('idx_baselines_url_action_selector', table_name='visual_baselines')
    
    # Remove column
    op.drop_column('visual_baselines', 'action')

