"""
Migration: Add stop_on_failure columns to test_suites, test_runs, and create global_configs table

This migration adds:
1. stop_on_failure column to test_suites table
2. stop_on_failure column to test_runs table  
3. global_configs table for system-wide settings

Run this script directly: python migrations/add_stop_on_failure_columns.py
"""

import os
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.core.database import get_engine


def run_migration():
    """Run the migration to add stop_on_failure columns and global_configs table"""
    
    print("[START] Starting migration: add_stop_on_failure_columns")
    
    engine = get_engine()
    with engine.connect() as conn:
        # Check and add stop_on_failure to test_suites
        print("\n[CHECK] Checking test_suites table...")
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'test_suites' AND column_name = 'stop_on_failure'
        """))
        
        if result.fetchone() is None:
            print("   Adding stop_on_failure column to test_suites...")
            conn.execute(text("""
                ALTER TABLE test_suites 
                ADD COLUMN stop_on_failure BOOLEAN DEFAULT NULL
            """))
            print("   [OK] Added stop_on_failure to test_suites")
        else:
            print("   [OK] stop_on_failure already exists in test_suites")
        
        # Check and add stop_on_failure to test_runs
        print("\n[CHECK] Checking test_runs table...")
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'test_runs' AND column_name = 'stop_on_failure'
        """))
        
        if result.fetchone() is None:
            print("   Adding stop_on_failure column to test_runs...")
            conn.execute(text("""
                ALTER TABLE test_runs 
                ADD COLUMN stop_on_failure BOOLEAN DEFAULT NULL
            """))
            print("   [OK] Added stop_on_failure to test_runs")
        else:
            print("   [OK] stop_on_failure already exists in test_runs")
        
        # Check and create global_configs table
        print("\n[CHECK] Checking global_configs table...")
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_name = 'global_configs'
        """))
        
        if result.fetchone() is None:
            print("   Creating global_configs table...")
            conn.execute(text("""
                CREATE TABLE global_configs (
                    id INTEGER PRIMARY KEY,
                    stop_on_failure BOOLEAN DEFAULT TRUE,
                    default_browser_type VARCHAR(50) DEFAULT 'chromium',
                    default_headless BOOLEAN DEFAULT TRUE,
                    default_timeout_ms INTEGER DEFAULT 30000,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE
                )
            """))
            print("   [OK] Created global_configs table")
            
            # Insert default config
            print("   Inserting default global configuration...")
            conn.execute(text("""
                INSERT INTO global_configs (id, stop_on_failure, default_browser_type, default_headless, default_timeout_ms)
                VALUES (1, TRUE, 'chromium', TRUE, 30000)
                ON CONFLICT (id) DO NOTHING
            """))
            print("   [OK] Inserted default global configuration")
        else:
            print("   [OK] global_configs table already exists")
    
    print("\n[DONE] Migration completed successfully!")
    print("\nSummary:")
    print("  - test_suites.stop_on_failure: Added (nullable, defaults to NULL = inherit from global)")
    print("  - test_runs.stop_on_failure: Added (nullable, defaults to NULL = inherit)")
    print("  - global_configs table: Created with default config (stop_on_failure = TRUE)")


if __name__ == "__main__":
    run_migration()
