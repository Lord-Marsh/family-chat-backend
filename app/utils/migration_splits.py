from datetime import datetime
import pytz

IST = pytz.timezone('Asia/Kolkata')
MIGRATION_ID = 'mark_old_splits_removed_20261217'


def run_splits_cleanup_migration(db):
    """One-time migration to mark all existing splits as 'removed' for a fresh start."""
    try:
        if db.migrations.find_one({'_id': MIGRATION_ID}):
            return

        now_iso = datetime.now(IST).isoformat()
        result = db.splits.update_many(
            {'status': {'$ne': 'removed'}},
            {'$set': {'status': 'removed', 'removedAt': now_iso}}
        )
        db.migrations.insert_one({
            '_id': MIGRATION_ID,
            'modifiedCount': result.modified_count,
            'appliedAt': now_iso
        })
        print(f"Splits cleanup migration complete: marked {result.modified_count} splits as removed.")
    except Exception as e:
        print(f"Splits cleanup migration failed: {e}")
