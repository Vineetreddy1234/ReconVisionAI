"""Bring the database schema up to date (`alembic upgrade head`), run automatically when the backend starts."""

from pathlib import Path

from alembic import command
from alembic.config import Config

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def upgrade_database() -> None:
    """Create missing tables / apply new migrations; does nothing when the schema is already current.
    No alembic.ini here, so Alembic leaves the app's logging configuration alone."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    command.upgrade(config, "head")  # the URL comes from DATABASE_URL (migrations/env.py)
