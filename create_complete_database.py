#!/usr/bin/env python3
"""
🗄️ Complete Database Creation Script for iQAP
===============================================

This script creates a complete fresh database with:
- All core tables (test_runs, test_steps, screenshots, etc.)
- Visual regression tables and configurations
- Selenium test case support
- Default configurations and sample data
- Full cleanup of existing data

Works with both PostgreSQL and SQLite databases.
"""

import sys
import os
import logging
from sqlalchemy import create_engine, text, MetaData
from sqlalchemy.orm import sessionmaker
from datetime import datetime, UTC

# Add the backend directory to Python path
backend_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, backend_dir)

from app.core.database import Base
from app.models.models import (
    TestRun, TestStep, Screenshot, TestSuite, SeleniumTestCase,
    VisualBaseline, VisualRegression, VisualAnomaly, VisualRegressionConfig,
    RootCauseAnalysis, RCAEvidence, RCAInsight, ExecutionLog,
    ApiSession, ApiRequest, ApiPerformanceTestResult,
    SelfHealingConfig, SelfHealingEvent, HealingAlternative, SelfHealingLearning
)
from app.models.auth_models import User, Organization, AuditLog
from app.models.file_storage_models import FileStorage

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def get_database_url():
    """Get database URL from environment or application config"""
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        # Try to get from application configuration
        try:
            from app.core.config import settings
            database_url = settings.DATABASE_URL
            logger.info("Using application DATABASE_URL configuration")
        except (ImportError, Exception) as e:
            # Fallback to SQLite if app config not available or DATABASE_URL not set
            database_url = f"sqlite:///{os.path.join(backend_dir, 'iQAP.db')}"
            logger.info("No DATABASE_URL found in environment or config, using SQLite fallback")
            logger.info("   To use PostgreSQL, create a .env file in project root with:")
            logger.info("      DATABASE_URL=postgresql://username:password@localhost:5432/database_name")
    else:
        logger.info("Using DATABASE_URL environment variable")
    
    # Mask password in logs for security
    if database_url.startswith('postgresql'):
        masked_url = database_url.split('@')[1] if '@' in database_url else database_url
        logger.info(f"   Database: {masked_url}")
    else:
        logger.info(f"   Database: {database_url}")
    
    return database_url

def is_postgresql(database_url: str) -> bool:
    """Check if database URL is PostgreSQL"""
    return database_url.startswith('postgresql')

def drop_all_tables_postgresql(engine):
    """Drop all tables in PostgreSQL database with CASCADE"""
    logger.info("Dropping all PostgreSQL tables...")
    
    with engine.connect() as conn:
        trans = conn.begin()
        
        try:
            # Get all tables
            result = conn.execute(text("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
            """))
            
            tables = [row[0] for row in result.fetchall()]
            logger.info(f"   Found {len(tables)} tables to drop: {tables}")
            
            # Drop all tables with CASCADE
            for table in tables:
                conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
                logger.debug(f"   Dropped table: {table}")
            
            # Drop any remaining sequences
            result = conn.execute(text("""
                SELECT sequencename FROM pg_sequences 
                WHERE schemaname = 'public'
            """))
            
            sequences = [row[0] for row in result.fetchall()]
            for seq in sequences:
                conn.execute(text(f'DROP SEQUENCE IF EXISTS "{seq}" CASCADE'))
                logger.debug(f"   Dropped sequence: {seq}")
                
            trans.commit()
            logger.info("Successfully dropped all PostgreSQL tables")
            
        except Exception as e:
            trans.rollback()
            logger.error(f"Error dropping PostgreSQL tables: {e}")
            raise

def drop_all_tables_sqlite(engine):
    """Drop all tables in SQLite database"""
    logger.info("Dropping all SQLite tables...")
    
    with engine.connect() as conn:
        # Get all table names
        result = conn.execute(text("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name NOT LIKE 'sqlite_%'
        """))
        
        tables = [row[0] for row in result.fetchall()]
        logger.info(f"   Found {len(tables)} tables to drop: {tables}")
        
        # Disable foreign key constraints temporarily
        conn.execute(text("PRAGMA foreign_keys = OFF"))
        
        for table in tables:
            conn.execute(text(f'DROP TABLE IF EXISTS "{table}"'))
            logger.debug(f"   Dropped table: {table}")
            
        # Re-enable foreign key constraints
        conn.execute(text("PRAGMA foreign_keys = ON"))
        conn.commit()
        
        logger.info("Successfully dropped all SQLite tables")

def verify_tables(engine, is_pg: bool):
    """Verify all expected tables were created correctly"""
    logger.info("Verifying created tables...")
    
    expected_tables = [
        "test_runs", "test_steps", "screenshots", "test_suites", "suite_test_runs",
        "selenium_test_cases", "visual_baselines", "visual_regressions", 
        "visual_anomalies", "visual_regression_configs", "root_cause_analyses",
        "rca_evidence", "rca_insights", "execution_logs",
        # NEW ENTERPRISE TABLES
        "users", "organizations", "audit_logs", "file_storage",
        # API TESTING TABLES
        "api_sessions", "api_requests", "api_performance_results",
        # SELF-HEALING TABLES
        "self_healing_configs", "self_healing_events", "healing_alternatives", "self_healing_learnings"
    ]
    
    with engine.connect() as conn:
        if is_pg:
            result = conn.execute(text("""
                SELECT tablename FROM pg_tables 
                WHERE schemaname = 'public'
                ORDER BY tablename
            """))
        else:
            result = conn.execute(text("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
                ORDER BY name
            """))
        
        actual_tables = [row[0] for row in result.fetchall()]
        
        logger.info(f"   Expected tables: {len(expected_tables)}")
        logger.info(f"   Created tables: {len(actual_tables)}")
        logger.info(f"   Tables: {actual_tables}")
        
        missing_tables = set(expected_tables) - set(actual_tables)
        extra_tables = set(actual_tables) - set(expected_tables)
        
        if missing_tables:
            logger.error(f"   Missing tables: {missing_tables}")
            return False
        
        if extra_tables:
            logger.info(f"   Extra tables: {extra_tables}")
        
        # Verify test_runs has visual regression columns
        if 'test_runs' in actual_tables:
            if is_pg:
                result = conn.execute(text("""
                    SELECT column_name FROM information_schema.columns 
                    WHERE table_name = 'test_runs' 
                    ORDER BY column_name
                """))
                columns = [row[0] for row in result.fetchall()]
            else:
                result = conn.execute(text("PRAGMA table_info(test_runs)"))
                columns = [row[1] for row in result.fetchall()]
                
            required_vr_columns = [
                'enable_visual_regression', 'visual_regression_config_id', 
                'auto_create_baselines', 'baseline_name_prefix', 'enable_api_testing'
            ]
            
            missing_vr_columns = [col for col in required_vr_columns if col not in columns]
            
            if missing_vr_columns:
                logger.error(f"   Missing visual regression/API testing columns: {missing_vr_columns}")
                return False
            else:
                logger.info("   All visual regression and API testing columns present in test_runs")
            
            # Verify self-healing columns
            required_sh_columns = ['enable_self_healing', 'self_healing_config_id']
            missing_sh_columns = [col for col in required_sh_columns if col not in columns]
            
            if missing_sh_columns:
                logger.error(f"   Missing self-healing columns: {missing_sh_columns}")
                return False
            else:
                logger.info("   All self-healing columns present in test_runs")

        # Verify visual_baselines has new versioning and action columns
        if 'visual_baselines' in actual_tables:
            if is_pg:
                result = conn.execute(text("""
                    SELECT column_name FROM information_schema.columns 
                    WHERE table_name = 'visual_baselines' 
                    ORDER BY column_name
                """))
                columns = [row[0] for row in result.fetchall()]
            else:
                result = conn.execute(text("PRAGMA table_info(visual_baselines)"))
                columns = [row[1] for row in result.fetchall()]
                
            required_baseline_columns = [
                'updated_by', 'version', 'previous_version_screenshot', 'action'
            ]
            
            missing_baseline_columns = [col for col in required_baseline_columns if col not in columns]
            
            if missing_baseline_columns:
                logger.error(f"   Missing baseline columns: {missing_baseline_columns}")
                return False
            else:
                logger.info("   All baseline columns present (versioning + action for semantic matching)")

        # Verify test_steps has selenium-specific and test case grouping columns
        if "test_steps" in actual_tables:
            if is_pg:
                result = conn.execute(text("""
                    SELECT column_name FROM information_schema.columns 
                    WHERE table_name = 'test_steps' 
                    ORDER BY column_name
                """))
                columns = [row[0] for row in result.fetchall()]
            else:
                result = conn.execute(text("PRAGMA table_info(test_steps)"))
                columns = [row[1] for row in result.fetchall()]

            required_selenium_columns = ["selenium_code", "language", "framework", "browser_type"]
            missing_selenium_columns = [col for col in required_selenium_columns if col not in columns]

            if missing_selenium_columns:
                logger.error(f"   Missing selenium columns: {missing_selenium_columns}")
                return False
            else:
                logger.info("   All selenium columns present in test_steps")

            # Verify test case grouping columns
            required_grouping_columns = ["test_case_group", "test_case_type"]
            missing_grouping_columns = [col for col in required_grouping_columns if col not in columns]

            if missing_grouping_columns:
                logger.error(f"   Missing test case grouping columns: {missing_grouping_columns}")
                return False
            else:
                logger.info("   All test case grouping columns present in test_steps")

            # Verify URL column for navigation actions
            if "url" not in columns:
                logger.error(f"   Missing 'url' column in test_steps (required for goto actions)")
                return False
            else:
                logger.info("   URL column present in test_steps (supports goto actions)")

            # Verify timeout column for wait actions
            if "timeout" not in columns:
                logger.error(f"   Missing 'timeout' column in test_steps (required for wait actions)")
                return False
            else:
                logger.info("   Timeout column present in test_steps (supports wait actions)")

        return True

def create_default_configurations(engine):
    """Create default visual regression and self-healing configurations"""
    logger.info("Creating default configurations...")
    
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    
    try:
        # ===== VISUAL REGRESSION CONFIGURATIONS =====
        # Check if default config already exists
        existing_config = session.query(VisualRegressionConfig).filter(
            VisualRegressionConfig.is_default == True
        ).first()
        
        if not existing_config:
            # Create default configuration (must be active and default)
            default_config = VisualRegressionConfig(
                config_name="Default Visual Regression Config",
                similarity_threshold=95,  # Updated to match backend defaults
                difference_threshold=5,   # Updated to match backend defaults
                detect_layout_shifts=True,
                detect_overlapping_elements=True,
                detect_color_changes=True,
                detect_font_changes=True,
                detect_missing_elements=True,
                detect_extra_elements=True,
                ai_analysis_enabled=True,
                ai_confidence_threshold=70,
                ignore_dynamic_content=True,
                ignore_timestamps=True,
                ignore_ads=True,
                alert_on_critical=True,
                alert_on_high=False,
                is_default=True,   # Only one can be default
                is_active=True,    # Default must be active
                created_at=datetime.now(UTC),
            )
            
            session.add(default_config)
            session.commit()
            logger.info("   Created default visual regression configuration")
            
            # Create a stricter configuration for critical tests (active but not default)
            strict_config = VisualRegressionConfig(
                config_name="Strict Visual Regression Config",
                similarity_threshold=98,
                difference_threshold=2,
                detect_layout_shifts=True,
                detect_overlapping_elements=True,
                detect_color_changes=True,
                detect_font_changes=True,
                detect_missing_elements=True,
                detect_extra_elements=True,
                ai_analysis_enabled=True,
                ai_confidence_threshold=80,
                ignore_dynamic_content=False,
                ignore_timestamps=False,
                ignore_ads=False,
                alert_on_critical=True,
                alert_on_high=True,
                is_default=False,  # Not default
                is_active=True,    # But available for use
                created_at=datetime.now(UTC),
            )
            
            session.add(strict_config)
            session.commit()
            logger.info("   Created strict visual regression configuration")
            
            # Create a lenient configuration for development (active but not default)
            lenient_config = VisualRegressionConfig(
                config_name="Lenient Visual Regression Config",
                similarity_threshold=90,
                difference_threshold=10,
                detect_layout_shifts=True,
                detect_overlapping_elements=False,
                detect_color_changes=False,
                detect_font_changes=False,
                detect_missing_elements=True,
                detect_extra_elements=False,
                ai_analysis_enabled=True,
                ai_confidence_threshold=60,
                ignore_dynamic_content=True,
                ignore_timestamps=True,
                ignore_ads=True,
                alert_on_critical=True,
                alert_on_high=False,
                is_default=False,  # Not default
                is_active=True,    # But available for use
                created_at=datetime.now(UTC),
            )
            
            session.add(lenient_config)
            session.commit()
            logger.info("   Created lenient visual regression configuration")
        else:
            logger.info("   Default configurations already exist")
            
        # Get final VR config count
        vr_config_count = session.query(VisualRegressionConfig).count()
        logger.info(f"   Total Visual Regression configurations: {vr_config_count}")
        
        # ===== SELF-HEALING CONFIGURATIONS =====
        logger.info("Creating self-healing configurations...")
        
        # Check if default self-healing config already exists
        existing_sh_config = session.query(SelfHealingConfig).filter(
            SelfHealingConfig.is_default == True
        ).first()
        
        if not existing_sh_config:
            # Create default self-healing configuration (auto-approval enabled)
            default_sh_config = SelfHealingConfig(
                config_name="Default Self-Healing Config",
                enabled=True,
                auto_update_on_success=True,  # Auto-apply successful healings
                require_manual_approval=False,  # Auto-approval by default for faster healing
                max_healing_attempts=5,
                healing_timeout_ms=30000,
                use_ai_healing=True,
                use_similar_elements=True,
                use_xpath_alternatives=True,
                use_text_content=True,
                use_aria_labels=True,
                use_image_recognition=False,  # Expensive, disabled by default
                min_confidence_score=50,  # Lowered from 70 for better SAP PaPM compatibility
                ai_confidence_threshold=80,
                notify_on_healing=True,
                notify_on_failure=True,
                learn_from_corrections=True,
                share_learnings=False,
                is_default=True,
                is_active=True,
                created_at=datetime.now(UTC)
            )
            
            session.add(default_sh_config)
            session.commit()
            logger.info("   Created default self-healing configuration")
            
            # Create aggressive self-healing config for development
            dev_sh_config = SelfHealingConfig(
                config_name="Development Auto-Heal Config",
                enabled=True,
                auto_update_on_success=True,  # Auto-apply in dev
                require_manual_approval=False,
                max_healing_attempts=8,
                healing_timeout_ms=45000,
                use_ai_healing=True,
                use_similar_elements=True,
                use_xpath_alternatives=True,
                use_text_content=True,
                use_aria_labels=True,
                use_image_recognition=False,
                min_confidence_score=65,  # Lower threshold for dev
                ai_confidence_threshold=75,
                notify_on_healing=False,  # Less noise in dev
                notify_on_failure=False,
                learn_from_corrections=True,
                share_learnings=False,
                is_default=False,
                is_active=True,
                created_at=datetime.now(UTC)
            )
            
            session.add(dev_sh_config)
            session.commit()
            logger.info("   Created development self-healing configuration")
            
            # Create conservative config for production
            prod_sh_config = SelfHealingConfig(
                config_name="Production Conservative Config",
                enabled=True,
                auto_update_on_success=False,  # Always require approval
                require_manual_approval=True,
                max_healing_attempts=3,  # Fewer attempts in prod
                healing_timeout_ms=20000,
                use_ai_healing=True,
                use_similar_elements=False,  # More conservative
                use_xpath_alternatives=True,
                use_text_content=True,
                use_aria_labels=True,
                use_image_recognition=False,
                min_confidence_score=85,  # Higher threshold
                ai_confidence_threshold=90,
                notify_on_healing=True,
                notify_on_failure=True,
                learn_from_corrections=True,
                share_learnings=True,  # Share learnings in prod
                is_default=False,
                is_active=True,
                created_at=datetime.now(UTC)
            )
            
            session.add(prod_sh_config)
            session.commit()
            logger.info("   Created production self-healing configuration")
        else:
            logger.info("   Default self-healing configurations already exist")
        
        # Get final SH config count
        sh_config_count = session.query(SelfHealingConfig).count()
        logger.info(f"   Total Self-Healing configurations: {sh_config_count}")
        
    except Exception as e:
        logger.error(f"   Error creating default configurations: {e}")
        session.rollback()
        raise
    finally:
        session.close()

def create_complete_database():
    """Main function to create complete database with all features"""
    try:
        logger.info("Creating Complete iQAP Database")
        logger.info("=" * 80)
        
        # Get database URL and type
        database_url = get_database_url()
        is_pg = is_postgresql(database_url)
        
        logger.info(f"Database type: {'PostgreSQL' if is_pg else 'SQLite'}")
        
        # Create engine
        engine = create_engine(database_url, echo=False)
        
        # Test connection
        logger.info("🔌 Testing database connection...")
        with engine.connect() as conn:
            if is_pg:
                result = conn.execute(text("SELECT version()"))
                version = result.scalar()
                logger.info(f"   Connected to: {version.split(',')[0]}")
            else:
                result = conn.execute(text("SELECT sqlite_version()"))
                version = result.scalar()
                logger.info(f"   Connected to: SQLite {version}")
        
        # Drop all existing tables (fresh start)
        if is_pg:
            drop_all_tables_postgresql(engine)
        else:
            drop_all_tables_sqlite(engine)
        
        # Create all tables from models
        logger.info("🏗️ Creating all tables from SQLAlchemy models...")
        Base.metadata.create_all(bind=engine)
        
        # Verify tables were created correctly
        success = verify_tables(engine, is_pg)
        if not success:
            raise Exception("Table verification failed")
        
        # Create default configurations
        create_default_configurations(engine)
        
        # Final success message
        logger.info("\nSUCCESS! Complete database created successfully!")
        logger.info("=" * 80)
        logger.info("What was created:")
        logger.info("   All core tables (test_runs, test_steps, screenshots, etc.)")
        logger.info("   Test suites and relationships")
        logger.info("   Selenium test cases support")
        logger.info("   Test case grouping support:")
        logger.info("       • Organize test steps by scenario (positive, negative, boundary)")
        logger.info("       • Collapsible groups in UI for better organization")
        logger.info("       • Step numbering resets per group")
        logger.info("   Navigation action support:")
        logger.info("       • URL column for goto/navigation actions")
        logger.info("       • Proper parameter handling for all browser actions")
        logger.info("   Complete visual regression system:")
        logger.info("       • Visual baselines table with versioning support")
        logger.info("       • Action column for semantic baseline matching (URL+action+selector)")
        logger.info("       • Visual regressions table with improved status tracking")
        logger.info("       • Visual anomalies table")
        logger.info("       • Visual regression configurations table")
        logger.info("   Enhanced baseline management:")
        logger.info("       • Baseline versioning (version, updated_by, previous_version_screenshot)")
        logger.info("       • Semantic matching by action+selector (works with varying LLM step counts)")
        logger.info("       • Accept changes workflow support")
        logger.info("       • Investigation tracking")
        logger.info("   Improved status system:")
        logger.info("       • Smart status calculation based on similarity scores")
        logger.info("       • Support for baseline_updated and investigating statuses")
        logger.info("       • Change tracking and audit trail")
        logger.info("   Default configurations:")
        logger.info("       • Default (95% similarity, balanced) - DEFAULT & ACTIVE")
        logger.info("       • Strict (98% similarity, all checks) - ACTIVE")
        logger.info("       • Lenient (90% similarity, basic checks) - ACTIVE")
        logger.info("   Configuration logic:")
        logger.info("       • Only one configuration can be DEFAULT (used automatically)")
        logger.info("       • Multiple configurations can be ACTIVE (available for selection)")
        logger.info("       • Default configuration is always active and cannot be deactivated")
        logger.info("   Foreign key relationships and constraints")
        logger.info("   Proper indexes for performance")
        logger.info("   Enterprise tables:")
        logger.info("       • Users table (authentication & authorization)")
        logger.info("       • Organizations table (multi-tenancy support)")
        logger.info("       • Audit Log table (complete change tracking)")
        logger.info("       • File Storage table (S3-ready binary data)")
        logger.info("   RCA system (Root Cause Analysis)")
        logger.info("       • Automated failure analysis")
        logger.info("       • Evidence collection")
        logger.info("       • AI-powered insights")
        logger.info("   API Testing & Performance system:")
        logger.info("       • API sessions and requests capture")
        logger.info("       • Request/response tracking with timing metrics")
        logger.info("       • JMeter-like performance testing (concurrent users, throughput)")
        logger.info("       • Response time analysis (min, max, avg, P95, P99)")
        logger.info("       • Postman collection import/export")
        logger.info("       • API replay and validation")
        logger.info("   Self-Healing system:")
        logger.info("       • Automatic detection and fixing of broken selectors")
        logger.info("       • AI-powered element recovery with multiple strategies")
        logger.info("       • XPath, text content, ARIA, and attribute-based healing")
        logger.info("       • Configurable approval workflow for healing changes")
        logger.info("       • Learning system to improve future healings")
        logger.info("       • Comprehensive tracking of healing events")
        logger.info("       • Three pre-configured profiles:")
        logger.info("         - Default (balanced, AUTO-APPROVAL enabled) - DEFAULT")
        logger.info("         - Development (auto-apply, aggressive) - ACTIVE")
        logger.info("         - Production (conservative, high thresholds) - ACTIVE")
        
        return True
        
    except Exception as e:
        logger.error(f"\nFailed to create complete database: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    print("Complete Database Creation Script")
    print("=" * 60)
    print("This will DROP ALL EXISTING DATA and create a fresh complete database.")
    print("Includes all tables, visual regression system, and default configurations.")
    print("")
    
    # Check if running in non-interactive mode
    if os.getenv('FORCE_YES') != '1':
        confirm = input("WARNING: Are you sure you want to continue? (yes/no): ").lower().strip()
        if confirm not in ['yes', 'y']:
            print("Aborted by user")
            sys.exit(0)
    
    try:
        success = create_complete_database()
        
        if success:
            print("\nNext Steps:")
            print("1. Set DATABASE_URL environment variable if using PostgreSQL:")
            print("   Windows: $env:DATABASE_URL=\"postgresql://user:password@localhost:5432/dbname\"")
            print("   Linux/Mac: export DATABASE_URL=\"postgresql://user:password@localhost:5432/dbname\"")
            print("2. Install visual regression dependencies if not already done:")
            print("   pip install opencv-python scikit-image numpy matplotlib scipy imageio")
            print("3. Start your backend:")
            print("   uvicorn app.main:app --reload")
            print("4. Test the new visual regression features:")
            print("   - Create tests with visual regression enabled")
            print("   - Check the Visual Regression page for improved status display")
            print("   - Test the new 'Accept Changes' workflow")
            print("   - View baseline versioning in action")
            print("   - Experience the improved status system (Perfect Match, Minor Changes, etc.)")
            print("   - Test the new configuration management (Set as Default, Activate/Deactivate)")
            print("5. Explore the enhanced workflow:")
            print("   - Use meaningful status descriptions instead of 'failed/passed'")
            print("   - Accept intentional changes to update baselines automatically")
            print("   - Mark issues for investigation with priority tracking")
            print("   - View test history with better visual regression insights")
            print("6. Test API Testing & Performance features:")
            print("   - Enable 'API Testing' checkbox in test configuration")
            print("   - Capture API requests during test execution")
            print("   - View captured APIs in Summary page 'API Testing' tab")
            print("   - Navigate to 'API Testing' page to manage all collections")
            print("   - Run JMeter-like performance tests with concurrent users")
            print("   - Export captured APIs as Postman collections")
            print("   - Import existing Postman collections")
            print("7. Test Self-Healing features:")
            print("   - Navigate to Self-Healing Dashboard (if frontend route added)")
            print("   - Run tests with broken selectors to trigger healing")
            print("   - View healing events and alternatives tried")
            print("   - Approve/reject healed selectors")
            print("   - Watch the system learn from successful healings")
            print("   - Configure healing strategies and thresholds")
            print("   - Monitor healing success rates and performance")
            sys.exit(0)
        else:
            print("\nDatabase creation failed - check logs above")
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\nInterrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        sys.exit(1)