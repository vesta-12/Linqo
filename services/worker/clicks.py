"""Atomic click accounting using a majority committed MongoDB transaction."""
from datetime import datetime, timezone
from bson.int64 import Int64
from pymongo import ReadPreference, timeout
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from .events import Conflict, InvalidEvent, digest, timestamp

class Retryable(RuntimeError):
    pass

class ClickStore:
    def __init__(self, client, database, deadline=15):
        self.client = client
        self.deadline = deadline
        self.db = client.get_database(database, read_preference=ReadPreference.PRIMARY,
            read_concern=ReadConcern('majority'), write_concern=WriteConcern('majority', wtimeout=5000))

    def available(self, budget=3):
        # Cheap liveness check: only a writable primary can commit a click.
        try:
            with timeout(budget):
                return bool(self.client.admin.command('hello').get('isWritablePrimary'))
        except PyMongoError:
            return False

    def process(self, event):
        key = event['event_id']
        code = event['payload']['code']
        day = timestamp(event['payload']['clicked_at']).date().isoformat()
        fingerprint = digest(event)
        now = datetime.now(timezone.utc)
        def transaction(session):
            if self.db.links.find_one({'_id':code}, {'_id':1}, session=session) is None:
                raise InvalidEvent('unknown link')
            self.db.processed_clicks.insert_one({'_id':key,'event_hash':fingerprint,'event':event,'processed_at':now},session=session)
            self.db.link_totals.update_one({'_id':code}, {'$inc':{'total_clicks':Int64(1)},'$max':{'last_processed_at':now}},upsert=True,session=session)
            self.db.daily_counts.update_one({'code':code,'date':day}, {'$inc':{'clicks':Int64(1)}},upsert=True,session=session)
            return 'processed'
        with timeout(self.deadline):
            try:
                with self.client.start_session() as session:
                    return session.with_transaction(transaction,read_concern=ReadConcern('snapshot'),write_concern=WriteConcern('majority',wtimeout=5000),read_preference=ReadPreference.PRIMARY,max_commit_time_ms=5000)
            except DuplicateKeyError:
                # A competing aggregate upsert may also raise DuplicateKeyError.
                # Only a majority-visible marker proves a committed duplicate.
                marker = self.db.processed_clicks.find_one({'_id':key})
                if marker is None:
                    raise Retryable('concurrent aggregate upsert') from None
                if marker.get('event_hash') != fingerprint or marker.get('event') != event:
                    raise Conflict('event identity reused') from None
                return 'duplicate'
            except PyMongoError:
                raise Retryable('database operation unavailable') from None
