"""Database session & active storage backend lifecycle (MongoDB primary or SQLite fallback)."""

from typing import Any, Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from backend.app.core.config import settings

# Configure SQLite for thread safety when running in local fallback mode
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db() -> Generator[Any, None, None]:
    """FastAPI dependency yielding MongoDataStore when MongoDB is active, else SQLAlchemy Session."""
    from backend.app.db.store import get_mongo_store

    mongo_store = get_mongo_store()
    if mongo_store is not None:
        yield mongo_store
        return

    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
