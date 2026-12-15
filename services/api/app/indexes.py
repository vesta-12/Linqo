"""Idempotent API list-query indexes only; no replica deployment or Worker indexes."""
import asyncio
import logging.config
import json
from pathlib import Path
from pymongo import IndexModel
from .config import load_settings
from .repository import MongoLinkRepository


async def ensure_indexes(repository):
    async with asyncio.timeout(10):
        await repository.collection.create_indexes([IndexModel([('created_at',-1),('_id',-1)],name='links_created_id_desc',collation={'locale':'simple'})])
        jobs = repository.client[repository.collection.database.name].report_jobs
        await jobs.create_indexes([
            IndexModel([('requested_at',-1),('_id',-1)],name='reports_requested_id_desc',collation={'locale':'simple'}),
            IndexModel([('code',1),('requested_at',-1),('_id',-1)],name='reports_code_requested_id_desc',collation={'locale':'simple'})])


async def main():
    repository = MongoLinkRepository(load_settings())
    try:
        await ensure_indexes(repository)
    finally:
        await repository.close()


if __name__ == '__main__':
    logging.config.dictConfig(json.loads((Path(__file__).resolve().parents[1]/'logging.json').read_text()))
    try:
        asyncio.run(main())
    except Exception:
        raise SystemExit('API query index initialization failed; check database availability and index permissions.') from None
