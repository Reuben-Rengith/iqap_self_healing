"""
Migration: Fix existing goto steps without URLs

This script updates existing test steps with action='goto' but url=NULL
by setting the URL from the test_run's target_url.

Usage:
    python backend/migrations/fix_existing_goto_steps.py
"""

import os
import sys
from pathlib import Path

# Add backend directory to Python path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text
from app.core.database import engine, SessionLocal
from app.models.models import TestRun, TestStep
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def fix_goto_steps_without_urls():
    """Update goto steps that have NULL urls with the test run's target_url."""
    
    logger.info("Finding goto steps without URLs...")
    
    db = SessionLocal()
    
    try:
        # Find all goto steps with NULL or empty URLs
        goto_steps = db.query(TestStep).filter(
            TestStep.action == 'goto',
            (TestStep.url == None) | (TestStep.url == '')
        ).all()
        
        if not goto_steps:
            logger.info("No goto steps found without URLs. All good!")
            return True
        
        logger.info(f"Found {len(goto_steps)} goto steps without URLs")
        
        updated_count = 0
        for step in goto_steps:
            # Get the test run's target_url
            test_run = db.query(TestRun).filter(TestRun.id == step.test_run_id).first()
            
            if test_run and test_run.target_url:
                logger.info(f"   Updating step {step.id} (test_run {test_run.id}): {test_run.target_url}")
                step.url = test_run.target_url
                updated_count += 1
            else:
                logger.warning(f"   Could not find target_url for test_run {step.test_run_id}")
        
        db.commit()
        logger.info(f"Updated {updated_count} goto steps with URLs")
        
        return True
        
    except Exception as e:
        logger.error(f"Error fixing goto steps: {e}")
        db.rollback()
        import traceback
        logger.error(traceback.format_exc())
        return False
        
    finally:
        db.close()


def main():
    """Run the fix."""
    logger.info("Starting fix: Update goto steps without URLs")
    logger.info("=" * 60)
    
    try:
        success = fix_goto_steps_without_urls()
        
        if success:
            logger.info("Fix completed successfully!")
            return 0
        else:
            logger.error("Fix failed")
            return 1
            
    except Exception as e:
        logger.error(f"Fix failed with error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())

