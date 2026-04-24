"""
Run Self-Healing Migration
Adds enable_self_healing and self_healing_config_id to test_runs table
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.database import get_engine
from sqlalchemy import text


def run_migration():
    """Run the self-healing migration."""
    
    # Read migration SQL
    migration_file = Path(__file__).parent / "007_add_self_healing_to_test_runs.sql"
    with open(migration_file, 'r') as f:
        sql = f.read()
    
    print("[*] Running self-healing migration...")
    print(f"    Migration file: {migration_file}")
    
    engine = get_engine()
    
    try:
        with engine.connect() as conn:
            # Execute the entire SQL as one transaction (contains DO block)
            print(f"    Executing migration SQL...")
            conn.execute(text(sql))
            conn.commit()
        
        print("[+] Migration completed successfully!")
        print("    Added columns:")
        print("    - enable_self_healing (BOOLEAN, default=FALSE)")
        print("    - self_healing_config_id (INTEGER, foreign key)")
        
    except Exception as e:
        print(f"[-] Migration failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    return True


if __name__ == "__main__":
    success = run_migration()
    sys.exit(0 if success else 1)

