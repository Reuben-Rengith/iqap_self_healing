"""
Migration: Add URL column to test_steps table

This migration adds the 'url' field to the test_steps table to support
navigation actions (goto) that require a URL parameter.

Usage:
    python backend/migrations/add_url_to_test_steps.py
"""

import os
import sys
from pathlib import Path

# Add backend directory to Python path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text, inspect
from app.core.database import engine, SessionLocal
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def check_column_exists(table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table."""
    inspector = inspect(engine)
    columns = [col['name'] for col in inspector.get_columns(table_name)]
    return column_name in columns


def add_url_column():
    """Add url column to test_steps table."""
    
    logger.info("Checking if 'url' column exists in test_steps table...")
    
    if check_column_exists('test_steps', 'url'):
        logger.info("Column 'url' already exists in test_steps table. Skipping migration.")
        return True
    
    logger.info("Adding 'url' column to test_steps table...")
    
    try:
        with engine.connect() as connection:
            # Start transaction
            trans = connection.begin()
            
            try:
                # Add url column
                connection.execute(text("""
                    ALTER TABLE test_steps 
                    ADD COLUMN url VARCHAR
                """))
                
                logger.info("Successfully added 'url' column to test_steps table")
                
                # Commit transaction
                trans.commit()
                logger.info("Migration completed successfully")
                return True
                
            except Exception as e:
                trans.rollback()
                logger.error(f"Error during migration: {e}")
                raise
                
    except Exception as e:
        logger.error(f"Failed to add url column: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False


def main():
    """Run the migration."""
    logger.info("Starting migration: Add URL column to test_steps")
    
    try:
        success = add_url_column()
        
        if success:
            logger.info("Migration completed successfully!")
            return 0
        else:
            logger.error("Migration failed")
            return 1
            
    except Exception as e:
        logger.error(f"Migration failed with error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())

