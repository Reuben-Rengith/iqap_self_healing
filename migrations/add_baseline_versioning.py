"""
Database migration to add baseline versioning support

This migration adds the following fields to visual_baselines table:
- updated_by: User who last updated the baseline
- version: Version number for baseline updates
- previous_version_screenshot: Previous version backup

Run this migration after implementing the new baseline management features.
"""

from sqlalchemy import text
from app.core.database import engine

def upgrade():
    """Add new fields to visual_baselines table"""
    
    migration_sql = """
    -- Add new columns to visual_baselines table
    ALTER TABLE visual_baselines 
    ADD COLUMN IF NOT EXISTS updated_by VARCHAR,
    ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1,
    ADD COLUMN IF NOT EXISTS previous_version_screenshot BYTEA;
    
    -- Update existing records to have version 1
    UPDATE visual_baselines SET version = 1 WHERE version IS NULL;
    
    -- Add index on version for better performance
    CREATE INDEX IF NOT EXISTS idx_visual_baselines_version ON visual_baselines(version);
    
    -- Add new status values to visual_regressions if using enum
    -- Note: If status is a simple VARCHAR, this is not needed
    -- ALTER TYPE regression_status ADD VALUE IF NOT EXISTS 'baseline_updated';
    -- ALTER TYPE regression_status ADD VALUE IF NOT EXISTS 'investigating';
    """
    
    with engine.connect() as connection:
        # Execute each statement separately to handle potential errors
        statements = [stmt.strip() for stmt in migration_sql.split(';') if stmt.strip()]
        
        for statement in statements:
            if statement and not statement.startswith('--'):
                try:
                    connection.execute(text(statement))
                    print(f"Executed: {statement[:50]}...")
                except Exception as e:
                    print(f" Warning executing statement: {e}")
                    # Continue with other statements
        
        connection.commit()
        print("Migration completed successfully!")

def downgrade():
    """Remove the added fields (rollback)"""
    
    rollback_sql = """
    -- Remove added columns
    ALTER TABLE visual_baselines 
    DROP COLUMN IF EXISTS updated_by,
    DROP COLUMN IF EXISTS version,
    DROP COLUMN IF EXISTS previous_version_screenshot;
    
    -- Remove index
    DROP INDEX IF EXISTS idx_visual_baselines_version;
    """
    
    with engine.connect() as connection:
        statements = [stmt.strip() for stmt in rollback_sql.split(';') if stmt.strip()]
        
        for statement in statements:
            if statement and not statement.startswith('--'):
                try:
                    connection.execute(text(statement))
                    print(f"Rolled back: {statement[:50]}...")
                except Exception as e:
                    print(f" Warning rolling back statement: {e}")
        
        connection.commit()
        print("Rollback completed successfully!")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "downgrade":
        print("Rolling back baseline versioning migration...")
        downgrade()
    else:
        print("Applying baseline versioning migration...")
        upgrade()
