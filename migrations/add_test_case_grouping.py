"""
Migration: Add test_case_group and test_case_type columns to test_steps table
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from app.core.config import settings

def migrate():
    """Add test case grouping columns to test_steps table"""
    engine = create_engine(settings.DATABASE_URL)
    
    with engine.connect() as conn:
        # Check if columns already exist
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='test_steps' 
            AND column_name IN ('test_case_group', 'test_case_type')
        """))
        existing_columns = {row[0] for row in result}
        
        # Add test_case_group if it doesn't exist
        if 'test_case_group' not in existing_columns:
            print("Adding test_case_group column...")
            conn.execute(text("""
                ALTER TABLE test_steps 
                ADD COLUMN test_case_group VARCHAR
            """))
            conn.commit()
            print("[SUCCESS] Added test_case_group column")
        else:
            print("[INFO] test_case_group column already exists")
        
        # Add test_case_type if it doesn't exist
        if 'test_case_type' not in existing_columns:
            print("Adding test_case_type column...")
            conn.execute(text("""
                ALTER TABLE test_steps 
                ADD COLUMN test_case_type VARCHAR
            """))
            conn.commit()
            print("[SUCCESS] Added test_case_type column")
        else:
            print("[INFO] test_case_type column already exists")
    
    print("\n[SUCCESS] Migration completed successfully!")

if __name__ == "__main__":
    migrate()

