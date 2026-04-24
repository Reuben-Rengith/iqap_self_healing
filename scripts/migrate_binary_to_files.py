"""
Data Migration Script: Move Binary Data to File Storage

This script migrates binary data (screenshots, baselines) from database columns
to the file storage system for better performance.

Usage:
    python scripts/migrate_binary_to_files.py [--dry-run] [--batch-size 100]
"""
import sys
import os
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import argparse
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models.models import Screenshot, VisualBaseline, VisualRegression
from app.models.file_storage_models import FileStorage
from app.services.file_storage_service import FileStorageService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def migrate_screenshots(session, file_service: FileStorageService, dry_run: bool = False, batch_size: int = 100):
    """
    Migrate screenshots from binary column to file storage
    """
    logger.info("Starting screenshot migration...")
    
    # Get all screenshots with binary data but no file reference
    screenshots = session.query(Screenshot).filter(
        Screenshot.screenshot_data != None,
        Screenshot.file_storage_id == None
    ).limit(batch_size).all()
    
    total = len(screenshots)
    logger.info(f"Found {total} screenshots to migrate")
    
    migrated = 0
    errors = 0
    
    for screenshot in screenshots:
        try:
            if screenshot.screenshot_data:
                # Save to file storage
                file_metadata = file_service.save_file(
                    file_data=screenshot.screenshot_data,
                    original_filename=f"screenshot_{screenshot.id}.png",
                    mime_type="image/png",
                    subfolder="screenshots"
                )
                
                if not dry_run:
                    # Create file storage record
                    file_storage = FileStorage(
                        filename=file_metadata['filename'],
                        original_filename=file_metadata['original_filename'],
                        file_path=file_metadata['file_path'],
                        file_size=file_metadata['file_size'],
                        mime_type=file_metadata['mime_type'],
                        storage_type=file_metadata['storage_type'],
                        s3_bucket=file_metadata.get('s3_bucket'),
                        s3_key=file_metadata.get('s3_key'),
                    )
                    session.add(file_storage)
                    session.flush()
                    
                    # Update screenshot reference
                    screenshot.file_storage_id = file_storage.id
                    # Don't delete binary data yet - will do in separate step
                    
                migrated += 1
                
                if migrated % 10 == 0:
                    logger.info(f"Migrated {migrated}/{total} screenshots...")
                    if not dry_run:
                        session.commit()
                        
        except Exception as e:
            logger.error(f"Failed to migrate screenshot {screenshot.id}: {e}")
            errors += 1
            session.rollback()
    
    if not dry_run:
        session.commit()
    
    logger.info(f"Screenshot migration complete: {migrated} migrated, {errors} errors")
    return migrated, errors


def migrate_baselines(session, file_service: FileStorageService, dry_run: bool = False, batch_size: int = 100):
    """
    Migrate visual baselines from binary column to file storage
    """
    logger.info("Starting baseline migration...")
    
    # Get all baselines with binary data but no file reference
    baselines = session.query(VisualBaseline).filter(
        VisualBaseline.baseline_image != None,
        VisualBaseline.file_storage_id == None
    ).limit(batch_size).all()
    
    total = len(baselines)
    logger.info(f"Found {total} baselines to migrate")
    
    migrated = 0
    errors = 0
    
    for baseline in baselines:
        try:
            if baseline.baseline_image:
                # Save to file storage
                file_metadata = file_service.save_file(
                    file_data=baseline.baseline_image,
                    original_filename=f"baseline_{baseline.id}.png",
                    mime_type="image/png",
                    subfolder="baselines"
                )
                
                if not dry_run:
                    # Create file storage record
                    file_storage = FileStorage(
                        filename=file_metadata['filename'],
                        original_filename=file_metadata['original_filename'],
                        file_path=file_metadata['file_path'],
                        file_size=file_metadata['file_size'],
                        mime_type=file_metadata['mime_type'],
                        storage_type=file_metadata['storage_type'],
                        s3_bucket=file_metadata.get('s3_bucket'),
                        s3_key=file_metadata.get('s3_key'),
                    )
                    session.add(file_storage)
                    session.flush()
                    
                    # Update baseline reference
                    baseline.file_storage_id = file_storage.id
                    
                migrated += 1
                
                if migrated % 10 == 0:
                    logger.info(f"Migrated {migrated}/{total} baselines...")
                    if not dry_run:
                        session.commit()
                        
        except Exception as e:
            logger.error(f"Failed to migrate baseline {baseline.id}: {e}")
            errors += 1
            session.rollback()
    
    if not dry_run:
        session.commit()
    
    logger.info(f"Baseline migration complete: {migrated} migrated, {errors} errors")
    return migrated, errors


def main():
    parser = argparse.ArgumentParser(description="Migrate binary data to file storage")
    parser.add_argument("--dry-run", action="store_true", help="Perform a dry run without making changes")
    parser.add_argument("--batch-size", type=int, default=100, help="Number of records to process per batch")
    parser.add_argument("--storage-type", default="local", help="Storage type (local, s3, minio)")
    
    args = parser.parse_args()
    
    logger.info("=" * 80)
    logger.info("Binary Data Migration Script")
    logger.info("=" * 80)
    logger.info(f"Mode: {'DRY RUN' if args.dry_run else 'LIVE'}")
    logger.info(f"Batch size: {args.batch_size}")
    logger.info(f"Storage type: {args.storage_type}")
    logger.info("=" * 80)
    
    # Create database session
    engine = create_engine(settings.DATABASE_URL)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    
    # Create file storage service
    file_service = FileStorageService(storage_type=args.storage_type)
    
    try:
        # Migrate screenshots
        screenshot_migrated, screenshot_errors = migrate_screenshots(
            session, file_service, args.dry_run, args.batch_size
        )
        
        # Migrate baselines
        baseline_migrated, baseline_errors = migrate_baselines(
            session, file_service, args.dry_run, args.batch_size
        )
        
        logger.info("=" * 80)
        logger.info("Migration Summary:")
        logger.info(f"Screenshots: {screenshot_migrated} migrated, {screenshot_errors} errors")
        logger.info(f"Baselines: {baseline_migrated} migrated, {baseline_errors} errors")
        logger.info(f"Total: {screenshot_migrated + baseline_migrated} migrated, {screenshot_errors + baseline_errors} errors")
        logger.info("=" * 80)
        
        if args.dry_run:
            logger.info("DRY RUN COMPLETE - No changes were made")
        else:
            logger.info("MIGRATION COMPLETE")
            logger.info("Next steps:")
            logger.info("1. Verify files were created in uploads directory")
            logger.info("2. Test that screenshots/baselines display correctly")
            logger.info("3. Run migration again if there are remaining records")
            logger.info("4. Once verified, run cleanup script to remove binary columns")
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        session.rollback()
        return 1
    finally:
        session.close()
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
