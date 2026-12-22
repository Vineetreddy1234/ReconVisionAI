import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.database import SessionLocal, check_database_connection, check_schema_loaded, create_db_engine, engine
from app.models import Investigation


def test_engine_initializes_as_sqlite() -> None:
    assert engine.dialect.name == "sqlite"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1


def test_session_can_be_created() -> None:
    with SessionLocal() as db:
        assert check_database_connection(db)


def test_tests_never_use_the_development_database() -> None:
    assert engine.url.database in (None, "", ":memory:")


def test_foreign_keys_are_enforced(db: Session) -> None:
    assert db.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    db.add(Investigation(owner_id=9999, name="Orphan"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_all_core_tables_exist(db: Session) -> None:
    expected = {
        "users", "investigations", "investigation_inputs", "sources", "profiles", "images", "faces",
        "embeddings", "similarity_results", "evidence", "correlations", "timeline_events", "reports",
        "discovery_checks", "audit_logs",
    }  # fmt: skip
    assert set(inspect(db.connection()).get_table_names()) == expected
    assert set(Base.metadata.tables) == expected
    assert check_schema_loaded(db)


def test_schema_not_loaded_on_empty_database() -> None:
    empty_engine = create_db_engine("sqlite://")
    with Session(empty_engine) as session:
        assert not check_schema_loaded(session)
    empty_engine.dispose()


def test_schema_not_loaded_when_a_column_is_missing(tmp_path) -> None:
    """A database one migration behind usually lacks a column (e.g. profiles.photo_status), not a table."""
    behind = create_db_engine(f"sqlite:///{(tmp_path / 'behind.db').as_posix()}")
    Base.metadata.create_all(behind)
    with behind.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE profiles DROP COLUMN photo_status")
    with Session(behind) as session:
        assert not check_schema_loaded(session)
    behind.dispose()
