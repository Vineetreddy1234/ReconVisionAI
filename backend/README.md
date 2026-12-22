# ReconVision AI: Backend

FastAPI + SQLAlchemy + SQLite. All business logic for web and mobile lives here.

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
alembic upgrade head              # create the SQLite schema
python -m app.db.seed             # reference sources (optional)
uvicorn app.main:app --reload     # http://localhost:8000  (docs: /docs)
pytest                            # run tests
```

| Path | Purpose |
|------|---------|
| `app/main.py` | App factory, CORS, router registration |
| `app/core/config.py` | Environment-based settings |
| `app/api/system.py` | `GET /`, `GET /health` |
| `app/api/router.py` | `/api/v1` router (feature routers from Phase 3) |
| `app/db/base.py` | `Base`, constraint naming, enum helper, timestamp mixins |
| `app/db/database.py` | Engine (FK enforcement), sessions, `get_db`, health checks |
| `app/db/seed.py`, `app/db/inspect_db.py` | Explicit seed and inspection scripts |
| `app/models/` | 13 ORM models (see ../docs/database.md) |
| `app/schemas/` | Pydantic response models |
| `migrations/` | Alembic (bound to `DATABASE_URL`); `versions/` = schema history |
| `tests/` | pytest suite (isolated in-memory / temp SQLite) |

See [../docs/database.md](../docs/database.md), [../docs/architecture.md](../docs/architecture.md) and [../docs/development.md](../docs/development.md).
