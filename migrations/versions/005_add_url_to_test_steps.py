"""Add url column to test_steps

Revision ID: 005
Revises: 004
Create Date: 2025-10-17

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '005'
down_revision = '004'
branch_labels = None
depends_on = None


def upgrade():
    """Add url column to test_steps table."""
    # Check if column already exists before adding
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [col['name'] for col in inspector.get_columns('test_steps')]
    
    if 'url' not in columns:
        op.add_column('test_steps', sa.Column('url', sa.String(), nullable=True))


def downgrade():
    """Remove url column from test_steps table."""
    op.drop_column('test_steps', 'url')

