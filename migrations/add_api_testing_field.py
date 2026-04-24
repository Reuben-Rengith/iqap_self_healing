"""
Migration: Add enable_api_testing column to test_runs table
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from app.core.config import settings

def migrate():
    """Add enable_api_testing column to test_runs table"""
    engine = create_engine(settings.DATABASE_URL)
    
    with engine.connect() as conn:
        # Check if column already exists
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='test_runs' 
            AND column_name='enable_api_testing'
        """))
        existing_columns = {row[0] for row in result}
        
        # Add enable_api_testing if it doesn't exist
        if 'enable_api_testing' not in existing_columns:
            print("Adding enable_api_testing column...")
            conn.execute(text("""
                ALTER TABLE test_runs 
                ADD COLUMN enable_api_testing BOOLEAN DEFAULT FALSE
            """))
            conn.commit()
            print("[SUCCESS] Added enable_api_testing column")
        else:
            print("[INFO] enable_api_testing column already exists")
    
    print("\n[SUCCESS] Migration completed successfully!")

if __name__ == "__main__":
    migrate()

