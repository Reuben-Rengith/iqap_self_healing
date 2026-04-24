"""
Database migration to add self-healing tables.

This migration adds:
- self_healing_configs: Configuration for self-healing behavior
- self_healing_events: Track healing events and results
- healing_alternatives: Alternative selectors tried during healing
- self_healing_learnings: Learning patterns from successful healings

Run with: python backend/migrations/add_self_healing_tables.py
"""

import sys
import os
from pathlib import Path

# Add backend directory to path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine, text
from app.core.config import settings

def run_migration():
    """Run the self-healing tables migration"""
    engine = create_engine(settings.DATABASE_URL)
    
    print("[*] Starting self-healing tables migration...")
    
    with engine.connect() as conn:
        # Start transaction
        trans = conn.begin()
        
        try:
            # 1. Create self_healing_configs table
            print("Creating self_healing_configs table...")
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS self_healing_configs (
                    id SERIAL PRIMARY KEY,
                    test_suite_id INTEGER,
                    config_name VARCHAR NOT NULL,
                    enabled BOOLEAN DEFAULT TRUE,
                    auto_update_on_success BOOLEAN DEFAULT FALSE,
                    require_manual_approval BOOLEAN DEFAULT TRUE,
                    max_healing_attempts INTEGER DEFAULT 5,
                    healing_timeout_ms INTEGER DEFAULT 30000,
                    use_ai_healing BOOLEAN DEFAULT TRUE,
                    use_similar_elements BOOLEAN DEFAULT TRUE,
                    use_xpath_alternatives BOOLEAN DEFAULT TRUE,
                    use_text_content BOOLEAN DEFAULT TRUE,
                    use_aria_labels BOOLEAN DEFAULT TRUE,
                    use_image_recognition BOOLEAN DEFAULT FALSE,
                    min_confidence_score INTEGER DEFAULT 70,
                    ai_confidence_threshold INTEGER DEFAULT 80,
                    notify_on_healing BOOLEAN DEFAULT TRUE,
                    notify_on_failure BOOLEAN DEFAULT TRUE,
                    notification_email VARCHAR,
                    learn_from_corrections BOOLEAN DEFAULT TRUE,
                    share_learnings BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP,
                    is_default BOOLEAN DEFAULT FALSE,
                    is_active BOOLEAN DEFAULT TRUE,
                    FOREIGN KEY(test_suite_id) REFERENCES test_suites(id)
                )
            """))
            
            # 2. Create self_healing_events table
            print("Creating self_healing_events table...")
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS self_healing_events (
                    id SERIAL PRIMARY KEY,
                    test_run_id INTEGER NOT NULL,
                    test_step_id INTEGER NOT NULL,
                    config_id INTEGER,
                    original_selector VARCHAR NOT NULL,
                    original_action VARCHAR NOT NULL,
                    failure_reason TEXT NOT NULL,
                    failure_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    healing_status VARCHAR DEFAULT 'pending',
                    healing_started_at TIMESTAMP,
                    healing_completed_at TIMESTAMP,
                    healing_duration_ms INTEGER,
                    attempts_made INTEGER DEFAULT 0,
                    healed_selector VARCHAR,
                    healing_strategy VARCHAR,
                    confidence_score INTEGER DEFAULT 0,
                    ai_suggestions JSON,
                    strategies_tried JSON,
                    element_attributes JSON,
                    page_context JSON,
                    approval_status VARCHAR DEFAULT 'pending',
                    approved_by VARCHAR,
                    approved_at TIMESTAMP,
                    applied_to_test BOOLEAN DEFAULT 0,
                    subsequent_runs INTEGER DEFAULT 0,
                    subsequent_successes INTEGER DEFAULT 0,
                    success_rate INTEGER DEFAULT 0,
                    failure_screenshot_id INTEGER,
                    success_screenshot_id INTEGER,
                    notes TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP,
                    FOREIGN KEY(test_run_id) REFERENCES test_runs(id),
                    FOREIGN KEY(test_step_id) REFERENCES test_steps(id),
                    FOREIGN KEY(config_id) REFERENCES self_healing_configs(id),
                    FOREIGN KEY(failure_screenshot_id) REFERENCES screenshots(id),
                    FOREIGN KEY(success_screenshot_id) REFERENCES screenshots(id)
                )
            """))
            
            # 3. Create healing_alternatives table
            print("Creating healing_alternatives table...")
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS healing_alternatives (
                    id SERIAL PRIMARY KEY,
                    healing_event_id INTEGER NOT NULL,
                    selector VARCHAR NOT NULL,
                    strategy VARCHAR NOT NULL,
                    attempt_order INTEGER NOT NULL,
                    success BOOLEAN DEFAULT FALSE,
                    error_message TEXT,
                    execution_time_ms INTEGER,
                    confidence_score INTEGER DEFAULT 0,
                    ai_confidence INTEGER DEFAULT 0,
                    similarity_score INTEGER DEFAULT 0,
                    element_found BOOLEAN DEFAULT FALSE,
                    element_attributes JSON,
                    element_position JSON,
                    tried_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(healing_event_id) REFERENCES self_healing_events(id) ON DELETE CASCADE
                )
            """))
            
            # 4. Create self_healing_learnings table
            print("Creating self_healing_learnings table...")
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS self_healing_learnings (
                    id SERIAL PRIMARY KEY,
                    original_selector_pattern VARCHAR NOT NULL,
                    healed_selector_pattern VARCHAR NOT NULL,
                    transformation_rule JSON,
                    element_type VARCHAR,
                    page_pattern VARCHAR,
                    action_type VARCHAR,
                    times_applied INTEGER DEFAULT 1,
                    success_count INTEGER DEFAULT 0,
                    failure_count INTEGER DEFAULT 0,
                    success_rate INTEGER DEFAULT 0,
                    first_learned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_used_at TIMESTAMP,
                    last_updated_at TIMESTAMP,
                    confidence_trend JSON,
                    is_global BOOLEAN DEFAULT FALSE,
                    created_by_test_suite_id INTEGER,
                    FOREIGN KEY(created_by_test_suite_id) REFERENCES test_suites(id)
                )
            """))
            
            # 5. Create indexes for performance
            print("Creating indexes...")
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_self_healing_events_test_run 
                ON self_healing_events(test_run_id)
            """))
            
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_self_healing_events_test_step 
                ON self_healing_events(test_step_id)
            """))
            
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_self_healing_events_status 
                ON self_healing_events(healing_status, approval_status)
            """))
            
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_healing_alternatives_event 
                ON healing_alternatives(healing_event_id)
            """))
            
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_self_healing_learnings_success 
                ON self_healing_learnings(success_rate, times_applied)
            """))
            
            # 6. Insert default configuration
            print("Creating default self-healing configuration...")
            conn.execute(text("""
                INSERT INTO self_healing_configs (
                    config_name,
                    enabled,
                    auto_update_on_success,
                    require_manual_approval,
                    max_healing_attempts,
                    use_ai_healing,
                    use_xpath_alternatives,
                    use_text_content,
                    use_aria_labels,
                    min_confidence_score,
                    is_default,
                    is_active
                ) VALUES (
                    'Default Self-Healing Config',
                    TRUE,
                    FALSE,
                    TRUE,
                    5,
                    TRUE,
                    TRUE,
                    TRUE,
                    TRUE,
                    70,
                    TRUE,
                    TRUE
                ) ON CONFLICT DO NOTHING
            """))
            
            # Commit transaction
            trans.commit()
            print("[SUCCESS] Self-healing tables migration completed successfully!")
            
            # Verify tables were created
            print("\n[*] Verifying tables...")
            result = conn.execute(text("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public' AND tablename LIKE '%healing%'
                ORDER BY tablename
            """))
            tables = [row[0] for row in result]
            print(f"Created tables: {', '.join(tables)}")
            
            return True
            
        except Exception as e:
            trans.rollback()
            print(f"[ERROR] Migration failed: {e}")
            import traceback
            traceback.print_exc()
            return False


def rollback_migration():
    """Rollback the self-healing tables migration"""
    engine = create_engine(settings.DATABASE_URL)
    
    print("[*] Rolling back self-healing tables migration...")
    
    with engine.connect() as conn:
        trans = conn.begin()
        
        try:
            # Drop tables in reverse order (respect foreign keys)
            print("Dropping self_healing_learnings table...")
            conn.execute(text("DROP TABLE IF EXISTS self_healing_learnings"))
            
            print("Dropping healing_alternatives table...")
            conn.execute(text("DROP TABLE IF EXISTS healing_alternatives"))
            
            print("Dropping self_healing_events table...")
            conn.execute(text("DROP TABLE IF EXISTS self_healing_events"))
            
            print("Dropping self_healing_configs table...")
            conn.execute(text("DROP TABLE IF EXISTS self_healing_configs"))
            
            trans.commit()
            print("[SUCCESS] Rollback completed successfully!")
            return True
            
        except Exception as e:
            trans.rollback()
            print(f"[ERROR] Rollback failed: {e}")
            import traceback
            traceback.print_exc()
            return False


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Self-healing tables migration")
    parser.add_argument(
        "--rollback",
        action="store_true",
        help="Rollback the migration"
    )
    
    args = parser.parse_args()
    
    if args.rollback:
        success = rollback_migration()
    else:
        success = run_migration()
    
    sys.exit(0 if success else 1)

