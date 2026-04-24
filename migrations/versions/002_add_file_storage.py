"""Add file storage table and reference columns

Revision ID: 002
Revises: 001
Create Date: 2025-10-05

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add file_storage table and update existing tables"""
    
    # Create file_storage table
    op.create_table(
        'file_storage',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(500), nullable=False),
        sa.Column('file_size', sa.BigInteger(), nullable=False),
        sa.Column('mime_type', sa.String(100), nullable=False),
        sa.Column('storage_type', sa.String(50), nullable=False, server_default='local'),
        sa.Column('s3_bucket', sa.String(255), nullable=True),
        sa.Column('s3_key', sa.String(500), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('organization_id', sa.Integer(), nullable=True),
        sa.Column('uploaded_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_file_storage_filename', 'file_storage', ['filename'])
    op.create_index('ix_file_storage_storage_type', 'file_storage', ['storage_type'])
    op.create_index('ix_file_storage_organization_id', 'file_storage', ['organization_id'])
    op.create_index('ix_file_storage_created_at', 'file_storage', ['created_at'])
    
    # Add file reference columns to screenshots table
    op.add_column('screenshots', sa.Column('file_storage_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_screenshots_file_storage', 'screenshots', 'file_storage', ['file_storage_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_screenshots_file_storage_id', 'screenshots', ['file_storage_id'])
    
    # Add file reference columns to visual_baselines table
    op.add_column('visual_baselines', sa.Column('file_storage_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_visual_baselines_file_storage', 'visual_baselines', 'file_storage', ['file_storage_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_visual_baselines_file_storage_id', 'visual_baselines', ['file_storage_id'])
    
    # Add file reference columns to visual_regressions table
    op.add_column('visual_regressions', sa.Column('current_file_id', sa.Integer(), nullable=True))
    op.add_column('visual_regressions', sa.Column('baseline_file_id', sa.Integer(), nullable=True))
    op.add_column('visual_regressions', sa.Column('diff_file_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_visual_regressions_current', 'visual_regressions', 'file_storage', ['current_file_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_visual_regressions_baseline', 'visual_regressions', 'file_storage', ['baseline_file_id'], ['id'], ondelete='SET NULL')
    op.create_foreign_key('fk_visual_regressions_diff', 'visual_regressions', 'file_storage', ['diff_file_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_visual_regressions_current_file_id', 'visual_regressions', ['current_file_id'])
    op.create_index('ix_visual_regressions_baseline_file_id', 'visual_regressions', ['baseline_file_id'])
    op.create_index('ix_visual_regressions_diff_file_id', 'visual_regressions', ['diff_file_id'])


def downgrade() -> None:
    """Remove file storage table and references"""
    
    # Remove visual_regressions file references
    op.drop_index('ix_visual_regressions_diff_file_id', table_name='visual_regressions')
    op.drop_index('ix_visual_regressions_baseline_file_id', table_name='visual_regressions')
    op.drop_index('ix_visual_regressions_current_file_id', table_name='visual_regressions')
    op.drop_constraint('fk_visual_regressions_diff', 'visual_regressions', type_='foreignkey')
    op.drop_constraint('fk_visual_regressions_baseline', 'visual_regressions', type_='foreignkey')
    op.drop_constraint('fk_visual_regressions_current', 'visual_regressions', type_='foreignkey')
    op.drop_column('visual_regressions', 'diff_file_id')
    op.drop_column('visual_regressions', 'baseline_file_id')
    op.drop_column('visual_regressions', 'current_file_id')
    
    # Remove visual_baselines file reference
    op.drop_index('ix_visual_baselines_file_storage_id', table_name='visual_baselines')
    op.drop_constraint('fk_visual_baselines_file_storage', 'visual_baselines', type_='foreignkey')
    op.drop_column('visual_baselines', 'file_storage_id')
    
    # Remove screenshots file reference
    op.drop_index('ix_screenshots_file_storage_id', table_name='screenshots')
    op.drop_constraint('fk_screenshots_file_storage', 'screenshots', type_='foreignkey')
    op.drop_column('screenshots', 'file_storage_id')
    
    # Drop file_storage table
    op.drop_index('ix_file_storage_created_at', table_name='file_storage')
    op.drop_index('ix_file_storage_organization_id', table_name='file_storage')
    op.drop_index('ix_file_storage_storage_type', table_name='file_storage')
    op.drop_index('ix_file_storage_filename', table_name='file_storage')
    op.drop_table('file_storage')
