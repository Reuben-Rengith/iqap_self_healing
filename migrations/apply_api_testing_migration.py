"""
Manually apply API testing migration
This script adds the API testing tables and enable_api_testing column if they don't exist
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.database import engine
from sqlalchemy import text

def apply_migration():
    """Apply API testing migration safely"""
    with engine.connect() as conn:
        # Start transaction
        trans = conn.begin()
        
        try:
            # 1. Add enable_api_testing column if it doesn't exist
            print("Checking enable_api_testing column...")
            result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name='test_runs' AND column_name='enable_api_testing'
            """))
            
            if not result.fetchone():
                print("Adding enable_api_testing column to test_runs...")
                conn.execute(text("""
                    ALTER TABLE test_runs 
                    ADD COLUMN enable_api_testing BOOLEAN DEFAULT FALSE
                """))
                print("Added enable_api_testing column")
            else:
                print("enable_api_testing column already exists")
            
            # 2. Create api_sessions table if it doesn't exist
            print("\nChecking api_sessions table...")
            result = conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_name='api_sessions'
            """))
            
            if not result.fetchone():
                print("Creating api_sessions table...")
                conn.execute(text("""
                    CREATE TABLE api_sessions (
                        id SERIAL PRIMARY KEY,
                        test_run_id INTEGER REFERENCES test_runs(id),
                        session_name VARCHAR NOT NULL,
                        source_type VARCHAR DEFAULT 'captured',
                        environment_data JSONB,
                        base_url VARCHAR,
                        description TEXT,
                        total_requests INTEGER DEFAULT 0,
                        successful_requests INTEGER DEFAULT 0,
                        failed_requests INTEGER DEFAULT 0,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP WITH TIME ZONE,
                        created_by VARCHAR
                    )
                """))
                
                # Create indexes
                conn.execute(text("CREATE INDEX ix_api_sessions_id ON api_sessions(id)"))
                conn.execute(text("CREATE INDEX ix_api_sessions_test_run_id ON api_sessions(test_run_id)"))
                conn.execute(text("CREATE INDEX ix_api_sessions_source_type ON api_sessions(source_type)"))
                print("Created api_sessions table with indexes")
            else:
                print("api_sessions table already exists")
            
            # 3. Create api_requests table if it doesn't exist
            print("\nChecking api_requests table...")
            result = conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_name='api_requests'
            """))
            
            if not result.fetchone():
                print("Creating api_requests table...")
                conn.execute(text("""
                    CREATE TABLE api_requests (
                        id SERIAL PRIMARY KEY,
                        session_id INTEGER NOT NULL REFERENCES api_sessions(id) ON DELETE CASCADE,
                        test_step_id INTEGER REFERENCES test_steps(id),
                        request_method VARCHAR NOT NULL,
                        request_url VARCHAR NOT NULL,
                        request_headers JSONB,
                        request_query_params JSONB,
                        request_body TEXT,
                        request_body_type VARCHAR,
                        response_status INTEGER,
                        response_status_text VARCHAR,
                        response_headers JSONB,
                        response_body TEXT,
                        response_body_type VARCHAR,
                        response_time_ms INTEGER,
                        resource_type VARCHAR,
                        timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        request_index INTEGER,
                        is_editable BOOLEAN DEFAULT TRUE,
                        last_replay_at TIMESTAMP WITH TIME ZONE,
                        last_replay_status INTEGER,
                        replay_count INTEGER DEFAULT 0
                    )
                """))
                
                # Create indexes
                conn.execute(text("CREATE INDEX ix_api_requests_id ON api_requests(id)"))
                conn.execute(text("CREATE INDEX ix_api_requests_session_id ON api_requests(session_id)"))
                conn.execute(text("CREATE INDEX ix_api_requests_test_step_id ON api_requests(test_step_id)"))
                conn.execute(text("CREATE INDEX ix_api_requests_request_method ON api_requests(request_method)"))
                conn.execute(text("CREATE INDEX ix_api_requests_response_status ON api_requests(response_status)"))
                print("Created api_requests table with indexes")
            else:
                print("api_requests table already exists")
            
            # Update alembic version
            print("\nUpdating alembic version...")
            result = conn.execute(text("SELECT version_num FROM alembic_version"))
            current_version = result.fetchone()
            
            if current_version and current_version[0] != '004':
                conn.execute(text("UPDATE alembic_version SET version_num = '004'"))
                print(f"Updated alembic version from {current_version[0]} to 004")
            else:
                print("Alembic version already at 004 or not set")
            
            # Commit transaction
            trans.commit()
            print("\nAPI testing migration applied successfully!")
            
        except Exception as e:
            trans.rollback()
            print(f"\nMigration failed: {e}")
            import traceback
            traceback.print_exc()
            return False
        
        return True

if __name__ == "__main__":
    print("Applying API Testing Migration...\n")
    success = apply_migration()
    sys.exit(0 if success else 1)

