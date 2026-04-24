"""
Migration script to add 'action' column to visual_baselines table

This enables semantic baseline matching by URL + ACTION + SELECTOR
instead of comparing all baselines or using fragile step number matching.

Run this script to update your database schema.
"""
import sys
sys.path.insert(0, '.')

from app.core.database import engine
from sqlalchemy import text

def run_migration():
    """Add action column and create index for fast lookups"""
    
    with engine.connect() as conn:
        # Check if column already exists
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='visual_baselines' 
            AND column_name='action'
        """))
        
        if result.fetchone():
            print("Column 'action' already exists, skipping")
        else:
            print("Adding 'action' column to visual_baselines...")
            conn.execute(text("""
                ALTER TABLE visual_baselines 
                ADD COLUMN action VARCHAR NULL
            """))
            conn.commit()
            print("Column 'action' added")
        
        # Create index for fast lookups
        print("Creating index for URL + action + selector lookups...")
        try:
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_baselines_url_action_selector 
                ON visual_baselines(url_pattern, action, selector)
            """))
            conn.commit()
            print("Index created")
        except Exception as e:
            print(f"Index might already exist: {e}")
        
        print("\nMigration completed successfully!")
        print("\nNext steps:")
        print("1. Restart your backend server")
        print("2. Create new baselines (old ones won't have action field)")
        print("3. Test with re-runs - should see 100% matches now!")

if __name__ == "__main__":
    run_migration()

