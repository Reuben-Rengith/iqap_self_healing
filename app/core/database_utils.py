"""
Database utility functions for optimized startup and operations
"""
import logging
from sqlalchemy import text, inspect
from sqlalchemy.exc import SQLAlchemyError
from app.core.database import get_engine
from app.core.config import settings
from app.models import models

logger = logging.getLogger(__name__)

def check_database_connection():
    """Quick database connection check"""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as e:
        logger.error(f"Database connection failed: {e}")
        return False

def get_existing_tables():
    """Get list of existing tables in the database"""
    try:
        inspector = inspect(get_engine())
        return set(inspector.get_table_names())
    except SQLAlchemyError as e:
        logger.error(f"Failed to get existing tables: {e}")
        return set()

def create_missing_tables():
    """Create only the tables that don't exist"""
    try:
        existing_tables = get_existing_tables()
        expected_tables = set(models.Base.metadata.tables.keys())
        missing_tables = expected_tables - existing_tables
        
        if missing_tables:
            logger.info(f"Creating {len(missing_tables)} missing tables: {', '.join(missing_tables)}")
            models.Base.metadata.create_all(bind=get_engine(), checkfirst=True)
            logger.info("Missing tables created successfully")
        else:
            logger.info("All required tables already exist")
        
        return True
    except SQLAlchemyError as e:
        logger.error(f"Failed to create missing tables: {e}")
        return False

def optimize_database_startup():
    """Optimized database startup sequence"""
    logger.info("Starting database initialization...")
    
    # Step 1: Check connection
    if not check_database_connection():
        raise RuntimeError("Database connection failed")
    
    # Step 2: Create missing tables only
    if not create_missing_tables():
        raise RuntimeError("Failed to create missing tables")
    
    # Step 3: Initialize default configurations
    try:
        from app.core.database import create_default_visual_regression_configs
        create_default_visual_regression_configs()
    except Exception as e:
        logger.warning(f"Failed to initialize default configurations: {e}")
    
    logger.info("Database initialization completed successfully")
    return True

def fast_database_startup():
    """Ultra-fast database startup for development (skips some checks)"""
    if not settings.FAST_STARTUP:
        return optimize_database_startup()
    
    logger.info("Fast startup mode: minimal database checks...")
    
    try:
        # Just create tables without extensive checking
        models.Base.metadata.create_all(bind=get_engine(), checkfirst=True)
        
        # Initialize default configurations
        try:
            from app.core.database import create_default_visual_regression_configs
            create_default_visual_regression_configs()
        except Exception as e:
            logger.warning(f"Failed to initialize default configurations: {e}")
        
        logger.info("Fast database initialization completed")
        return True
    except SQLAlchemyError as e:
        logger.error(f"Fast database startup failed: {e}")
        # Fall back to full startup
        return optimize_database_startup()
