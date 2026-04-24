"""
Migration script to fix approval_status for failed healing events.

This script updates all SelfHealingEvent records where:
- healing_status = 'failed' 
- approval_status = 'pending'

Changes their approval_status to 'not_applicable' since there's no selector to approve.

Run this once to clean up existing data.
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.core.database import get_db
from app.models.models import SelfHealingEvent
from sqlalchemy import update


def main():
    """Fix approval_status for failed healing events"""
    
    print("Fixing approval_status for failed healing events...")
    
    db = next(get_db())
    
    try:
        # Update all failed healing events with pending approval to not_applicable
        result = db.execute(
            update(SelfHealingEvent)
            .where(
                SelfHealingEvent.healing_status == 'failed',
                SelfHealingEvent.approval_status == 'pending'
            )
            .values(approval_status='not_applicable')
        )
        
        db.commit()
        
        count = result.rowcount
        print(f"Updated {count} healing event(s)")
        print(f"   - Changed approval_status from 'pending' to 'not_applicable'")
        print(f"   - These events had healing_status='failed' (no selector to approve)")
        
        return 0
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    exit(main())

