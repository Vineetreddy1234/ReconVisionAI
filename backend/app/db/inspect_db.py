"""Print the development database's migration revision, tables and row counts.

Run: `python -m app.db.inspect_db` (uses DATABASE_URL). Read-only; prints counts, never row contents.
"""

from sqlalchemy import inspect, text

from app.db.base import Base
from app.db.database import engine


def main() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.connect() as conn:
        revision = (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            if "alembic_version" in tables
            else None
        )
        print(f"Database: {engine.url.render_as_string(hide_password=True)}")
        print(f"Alembic revision: {revision or 'none (run: alembic upgrade head)'}\n")
        for name in sorted(Base.metadata.tables):
            if name not in tables:
                print(f"  {name:<22} MISSING")
                continue
            rows = conn.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar_one()
            columns = len(inspector.get_columns(name))
            foreign_keys = len(inspector.get_foreign_keys(name))
            print(f"  {name:<22} {rows:>6} rows  {columns:>2} cols  {foreign_keys} FKs")


if __name__ == "__main__":
    main()
