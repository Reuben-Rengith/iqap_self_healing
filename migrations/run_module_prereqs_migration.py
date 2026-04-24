"""
Run this script to add the prerequisite_module_ids column to test_modules table.
This is a standalone migration that doesn't require Alembic.

Usage:
    cd backend
    python migrations/run_module_prereqs_migration.py
"""
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.core.database import get_engine

def run_migration():
    """Add prerequisite_module_ids column to test_modules table if it doesn't exist."""
    
    engine = get_engine()
    
    check_sql = """
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'test_modules' AND column_name = 'prerequisite_module_ids'
    );
    """
    
    add_column_sql = """
    ALTER TABLE test_modules ADD COLUMN prerequisite_module_ids JSON;
    """
    
    with engine.connect() as conn:
        # Check if column exists
        result = conn.execute(text(check_sql))
        column_exists = result.scalar()
        
        if column_exists:
            print("Column 'prerequisite_module_ids' already exists in test_modules table.")
        else:
            # Add the column
            conn.execute(text(add_column_sql))
            conn.commit()
            print("Successfully added 'prerequisite_module_ids' column to test_modules table!")
            print("   Modules can now have their own prerequisites for module chaining.")

if __name__ == "__main__":
    print("=" * 60)
    print("Migration: Add prerequisite_module_ids to test_modules")
    print("=" * 60)
    try:
        run_migration()
        print("\nMigration completed successfully!")
    except Exception as e:
        print(f"\nMigration failed: {e}")
        sys.exit(1)
