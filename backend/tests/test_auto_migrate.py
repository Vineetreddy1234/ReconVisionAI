"""The backend creates or updates its tables by itself on startup (AUTO_MIGRATE)."""

from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from app.core.config import get_settings
from app.db.migrate import upgrade_database


def test_an_empty_database_gets_every_table_and_a_second_run_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}"
    monkeypatch.setattr(get_settings(), "database_url", url)

    upgrade_database()
    tables = set(inspect(create_engine(url)).get_table_names())
    assert {"users", "investigations", "profiles", "images", "audit_logs", "alembic_version"} <= tables

    upgrade_database()  # already current: nothing to do, no error
    assert set(inspect(create_engine(url)).get_table_names()) == tables
