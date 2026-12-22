import sqlite3
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from app import models  # noqa: F401  (registers all tables on Base.metadata)
from app.core.config import get_settings
from app.db.base import Base


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
    # SQLite ignores FOREIGN KEY constraints (incl. ON DELETE CASCADE) unless enabled per connection.
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        # Under concurrent writes, wait for the lock (up to 30 s) instead of failing with "database is locked".
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()


def create_db_engine(database_url: str) -> Engine:
    if not database_url.startswith("sqlite"):
        return create_engine(database_url)
    # SQLite connections are thread-bound by default; FastAPI serves requests on a thread pool.
    connect_args = {"check_same_thread": False}
    if database_url in ("sqlite://", "sqlite:///:memory:"):
        # One shared connection, otherwise every thread would see its own empty in-memory database.
        return create_engine(database_url, connect_args=connect_args, poolclass=StaticPool)
    # No connection limit: each session opens its own SQLite connection (a cheap file handle) and closes it when
    # done. A capped pool deadlocked under load (load test, 100 users): finished requests keep their connection
    # until FastAPI's clean-up step, which needs a worker thread, while every worker thread was waiting for a
    # connection - all requests stalled 30 s (the pool timeout), then failed with 500.
    engine = create_engine(database_url, connect_args=connect_args, poolclass=NullPool)
    # WAL: reads keep running while a write is in progress (the default mode blocks every reader, and the load
    # test's writes failed with "database is locked"). It is stored in the database file, so it is set once here
    # rather than on every connection, where it took a lock per request.
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    return engine


engine = create_db_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a database session that is always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(db: Session) -> bool:
    try:
        db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def check_schema_loaded(db: Session) -> bool:
    """True when every table and column the ORM models use exists, i.e. all migrations have been applied.
    Columns matter too: a database one migration behind usually lacks a column, not a table."""
    try:
        inspector = inspect(db.connection())
        existing_tables = set(inspector.get_table_names())
        if not set(Base.metadata.tables).issubset(existing_tables):
            return False
        return all(
            {column.name for column in table.columns} <= {column["name"] for column in inspector.get_columns(name)}
            for name, table in Base.metadata.tables.items()
        )
    except Exception:
        return False
