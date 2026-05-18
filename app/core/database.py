from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
import logging
from datetime import datetime, UTC

logger = logging.getLogger(__name__)

# Global variables for lazy initialization
_engine = None
_SessionLocal = None
_initialized = False

def get_engine():
    """Lazy initialization of database engine"""
    global _engine
    if _engine is None:
        logger.info("Initializing database engine...")
        _engine = create_engine(
            settings.DATABASE_URL,
            echo=False,  # Disable SQL logging to improve startup performance
            pool_pre_ping=True,
            pool_recycle=300,
            pool_size=5,  # Add connection pooling
            max_overflow=10,  # Allow additional connections
        )
        logger.info("Database engine initialized")
    return _engine

def get_session_local():
    """Lazy initialization of session factory"""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal

# Base class for ORM models
Base = declarative_base()

def safe_close_session(db) -> None:
    """Close a session; tolerate stale SSL/DB connections on teardown."""
    try:
        db.close()
    except OperationalError as exc:
        # Common when a long-lived handler (e.g. WebSocket) outlives the DB connection.
        logger.warning("Database session close skipped (stale connection): %s", exc)
        try:
            db.invalidate()
        except Exception:
            pass


# Dependency to get database session
def get_db():
    db = get_session_local()()
    try:
        yield db
    finally:
        safe_close_session(db)

def create_default_visual_regression_configs():
    """Create default visual regression configurations if they don't exist"""
    try:
        from app.models.models import VisualRegressionConfig
        
        SessionLocal = get_session_local()
        session = SessionLocal()
        
        try:
            # Check if any configurations exist
            existing_config_count = session.query(VisualRegressionConfig).count()
            
            if existing_config_count == 0:
                logger.info("No visual regression configurations found, creating defaults...")
                
                # Create default configuration (must be active and default)
                default_config = VisualRegressionConfig(
                    config_name="Default Visual Regression Config",
                    similarity_threshold=95,
                    difference_threshold=5,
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
                    is_default=True,
                    is_active=True,
                    created_at=datetime.now(UTC),
                )
                
                session.add(default_config)
                session.commit()
                logger.info("   Created default visual regression configuration")
                
                # Create a stricter configuration for critical tests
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
                    is_default=False,
                    is_active=True,
                    created_at=datetime.now(UTC),
                )
                
                session.add(strict_config)
                session.commit()
                logger.info("   Created strict visual regression configuration")
                
                # Create a lenient configuration for development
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
                    is_default=False,
                    is_active=True,
                    created_at=datetime.now(UTC),
                )
                
                session.add(lenient_config)
                session.commit()
                logger.info("   Created lenient visual regression configuration")
                
                logger.info("Successfully created 3 default visual regression configurations")
            else:
                logger.info(f"Visual regression configurations already exist (count: {existing_config_count})")
                
        except Exception as e:
            logger.error(f"Failed to create default configurations: {e}")
            session.rollback()
        finally:
            session.close()
            
    except Exception as e:
        logger.error(f"Failed to initialize default configurations: {e}")

def create_default_self_healing_configs():
    """Create default self-healing configurations if they don't exist"""
    try:
        from app.models.models import SelfHealingConfig
        
        SessionLocal = get_session_local()
        session = SessionLocal()
        
        try:
            # Check if any configurations exist
            existing_config_count = session.query(SelfHealingConfig).count()
            
            if existing_config_count == 0:
                logger.info("No self-healing configurations found, creating defaults...")
                
                # Create default configuration (auto-approval, all strategies enabled)
                default_config = SelfHealingConfig(
                    config_name="Default Self-Healing Config",
                    enabled=True,
                    auto_update_on_success=False,
                    require_manual_approval=False,  # Auto-approval by default
                    max_healing_attempts=5,
                    healing_timeout_ms=30000,
                    use_ai_healing=True,
                    use_similar_elements=True,
                    use_xpath_alternatives=True,
                    use_text_content=True,
                    use_aria_labels=True,
                    use_image_recognition=False,
                    min_confidence_score=50,  # Lowered from 70 for better SAP PaPM compatibility
                    ai_confidence_threshold=80,
                    notify_on_healing=True,
                    notify_on_failure=True,
                    learn_from_corrections=True,
                    share_learnings=False,
                    is_default=True,
                    created_at=datetime.now(UTC),
                )
                
                session.add(default_config)
                session.commit()
                logger.info("   Created default self-healing configuration (auto-approval)")
                
                # Create a stricter configuration (manual approval, high confidence)
                strict_config = SelfHealingConfig(
                    config_name="Strict Self-Healing Config (Manual Approval)",
                    enabled=True,
                    auto_update_on_success=False,
                    require_manual_approval=True,  # Require approval
                    max_healing_attempts=3,
                    healing_timeout_ms=20000,
                    use_ai_healing=True,
                    use_similar_elements=True,
                    use_xpath_alternatives=False,
                    use_text_content=True,
                    use_aria_labels=True,
                    use_image_recognition=False,
                    min_confidence_score=85,
                    ai_confidence_threshold=90,
                    notify_on_healing=True,
                    notify_on_failure=True,
                    learn_from_corrections=True,
                    share_learnings=False,
                    is_default=False,
                    created_at=datetime.now(UTC),
                )
                
                session.add(strict_config)
                session.commit()
                logger.info("   Created strict self-healing configuration (manual approval)")
                
                # Create a fast configuration (auto-approval, fewer strategies)
                fast_config = SelfHealingConfig(
                    config_name="Fast Self-Healing Config",
                    enabled=True,
                    auto_update_on_success=True,  # Auto-update test steps
                    require_manual_approval=False,
                    max_healing_attempts=3,
                    healing_timeout_ms=15000,
                    use_ai_healing=True,
                    use_similar_elements=False,
                    use_xpath_alternatives=False,
                    use_text_content=True,
                    use_aria_labels=True,
                    use_image_recognition=False,
                    min_confidence_score=60,
                    ai_confidence_threshold=70,
                    notify_on_healing=False,
                    notify_on_failure=True,
                    learn_from_corrections=True,
                    share_learnings=False,
                    is_default=False,
                    created_at=datetime.now(UTC),
                )
                
                session.add(fast_config)
                session.commit()
                logger.info("   Created fast self-healing configuration (auto-update enabled)")
                
                logger.info("Successfully created 3 default self-healing configurations")
            else:
                logger.info(f"Self-healing configurations already exist (count: {existing_config_count})")
                
        except Exception as e:
            logger.error(f"Failed to create default self-healing configurations: {e}")
            session.rollback()
        finally:
            session.close()
            
    except Exception as e:
        logger.error(f"Failed to initialize default self-healing configurations: {e}")

def ensure_database_initialized():
    """Ensure database tables exist - called on first database access"""
    global _initialized
    if not _initialized:
        logger.info("Checking database connection...")
        try:
            # Test connection first
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("Database connection successful")
            
            logger.info("Loading database models...")
            from app.models import models
            logger.info(f"Found {len(models.Base.metadata.tables)} table definitions")
            
            logger.info("Creating database tables (if needed)...")
            models.Base.metadata.create_all(bind=get_engine(), checkfirst=True)
            logger.info("Database tables initialized successfully")
            
            # Create default configurations
            logger.info("Initializing default configurations...")
            create_default_visual_regression_configs()
            create_default_self_healing_configs()
            
            _initialized = True
            logger.info("Database initialization complete")
        except Exception as e:
            logger.error(f"Database initialization failed: {e}")
            raise
