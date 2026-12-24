"""Database initialization and default user seeding for MongoDB or SQLite."""

from typing import Any, Optional
from backend.app.core.logging import logger
from backend.app.db.store import as_store, get_mongo_store


def init_db(db: Optional[Any] = None) -> None:
    """Initializes active database collections/tables & indexes and seeds default RBAC accounts."""
    if db is not None:
        store = as_store(db)
        if store is not None:
            store.init_and_seed()
            return

    mongo_store = get_mongo_store()
    if mongo_store is not None:
        mongo_store.init_and_seed()
        return

    from backend.app.db.session import SessionLocal
    session = SessionLocal()
    try:
        as_store(session).init_and_seed()
        logger.warning(
            "MONGODB_URI is not set; using local SQLite fallback. "
            "Set MONGODB_URI in .env to save uploaded documents and metadata in MongoDB."
        )
    finally:
        session.close()
