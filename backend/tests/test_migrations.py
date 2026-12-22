import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]
INITIAL = "96261821cd18"
INPUT_PROCESSING = "ad9f4467462f"


@pytest.fixture
def alembic_config(tmp_path: Path) -> tuple[Config, str]:
    url = f"sqlite:///{(tmp_path / 'migration_test.db').as_posix()}"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    return config, url


def table_names(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def input_columns(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return {column["name"] for column in inspect(engine).get_columns("investigation_inputs")}
    finally:
        engine.dispose()


def connect(url: str) -> sqlite3.Connection:
    conn = sqlite3.connect(url.removeprefix("sqlite:///"))
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def test_full_upgrade_downgrade_upgrade(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    assert table_names(url) == set(Base.metadata.tables)

    command.downgrade(config, "base")
    assert table_names(url) == set()

    command.upgrade(config, "head")
    assert table_names(url) == set(Base.metadata.tables)


def test_input_processing_migration_is_reversible(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    assert {"status", "processed_at"} <= input_columns(url)

    command.downgrade(config, INITIAL)
    assert not {"status", "processed_at"} & input_columns(url)

    command.upgrade(config, "head")
    assert {"status", "processed_at"} <= input_columns(url)


def test_input_processing_migration_canonicalizes_existing_usernames(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, INITIAL)
    conn = connect(url)
    conn.execute("INSERT INTO users (email, password_hash) VALUES ('a@example.com', 'h')")
    conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
    conn.execute("INSERT INTO investigation_inputs (investigation_id, input_type, input_value) VALUES (1, 'USERNAME', 'John_Doe')")
    conn.commit()
    conn.close()

    command.upgrade(config, INPUT_PROCESSING)
    conn = connect(url)
    try:
        assert conn.execute("SELECT input_value, status, processed_at FROM investigation_inputs").fetchall() == [
            ("john_doe", "PENDING", None)
        ]
    finally:
        conn.close()


def test_migration_matches_models(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == []


def test_migrated_schema_enforces_constraints(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    conn = connect(url)
    try:
        with pytest.raises(sqlite3.IntegrityError):  # enum CHECK
            conn.execute("INSERT INTO sources (name, source_type) VALUES ('X', 'NOT_A_TYPE')")
        with pytest.raises(sqlite3.IntegrityError):  # foreign key
            conn.execute("INSERT INTO investigations (owner_id, name) VALUES (42, 'Orphan')")

        conn.execute("INSERT INTO users (email, password_hash) VALUES ('a@example.com', 'h')")
        conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
        insert_input = "INSERT INTO investigation_inputs (investigation_id, input_type, input_value, status) VALUES (1, 'USERNAME', ?, ?)"
        conn.execute(insert_input, ("john_doe", "PENDING"))
        with pytest.raises(sqlite3.IntegrityError):  # input status CHECK
            conn.execute(insert_input, ("other", "SEARCHING"))
        with pytest.raises(sqlite3.IntegrityError):  # canonical username unique per investigation
            conn.execute(insert_input, ("john_doe", "PENDING"))
        # Pre-existing constraints survived the batch table rebuild.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO investigation_inputs (investigation_id, input_type, input_value) VALUES (1, 'IMAGE', 'x.jpg')")
    finally:
        conn.close()


OSINT_DISCOVERY = "9f8c6d3ef220"


def seed_discovered_profile(url: str) -> None:
    conn = connect(url)
    conn.execute("INSERT INTO users (email, password_hash) VALUES ('a@example.com', 'h')")
    conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
    conn.execute("INSERT INTO sources (name, source_type) VALUES ('GitHub', 'CODE_HOSTING')")
    conn.execute("INSERT INTO investigation_inputs (investigation_id, input_type, input_value, status) VALUES (1, 'USERNAME', 'john', 'FAILED')")
    conn.execute(
        "INSERT INTO profiles (investigation_id, source_id, input_id, connector, username, profile_url) "
        "VALUES (1, 1, 1, 'github', 'john', 'https://github.com/john')"
    )
    conn.execute(
        "INSERT INTO discovery_checks (input_id, connector, outcome, duration_ms, checked_at) "
        "VALUES (1, 'github', 'FOUND', 5, '2026-01-01 00:00:00')"
    )
    conn.commit()
    conn.close()


def test_osint_migration_downgrades_with_data_and_reupgrades(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, OSINT_DISCOVERY)
    seed_discovered_profile(url)

    command.downgrade(config, INPUT_PROCESSING)
    conn = connect(url)
    try:
        assert "discovery_checks" not in table_names(url)
        assert conn.execute("SELECT count(*) FROM profiles").fetchone() == (0,)
        assert conn.execute("SELECT status FROM investigation_inputs").fetchall() == [("READY",)]
    finally:
        conn.close()

    command.upgrade(config, "head")
    assert "discovery_checks" in table_names(url)


def test_osint_schema_constraints(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    seed_discovered_profile(url)
    conn = connect(url)
    try:
        with pytest.raises(sqlite3.IntegrityError):  # one row per profile URL per investigation
            conn.execute(
                "INSERT INTO profiles (investigation_id, source_id, input_id, connector, username, profile_url) "
                "VALUES (1, 1, 1, 'github', 'JOHN', 'https://github.com/john')"
            )
        with pytest.raises(sqlite3.IntegrityError):  # one latest check per username and connector
            conn.execute(
                "INSERT INTO discovery_checks (input_id, connector, outcome, duration_ms, checked_at) "
                "VALUES (1, 'github', 'NOT_FOUND', 5, '2026-01-02 00:00:00')"
            )
        with pytest.raises(sqlite3.IntegrityError):  # outcome CHECK
            conn.execute(
                "INSERT INTO discovery_checks (input_id, connector, outcome, duration_ms, checked_at) "
                "VALUES (1, 'gitlab', 'MAYBE', 5, '2026-01-02 00:00:00')"
            )
        conn.execute("DELETE FROM investigation_inputs")  # cascades to profiles and checks
        assert conn.execute("SELECT (SELECT count(*) FROM profiles) + (SELECT count(*) FROM discovery_checks)").fetchone() == (0,)
    finally:
        conn.close()


def test_image_status_constraint(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    conn = connect(url)
    try:
        conn.execute("INSERT INTO users (email, password_hash) VALUES ('a@example.com', 'h')")
        conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
        insert = (
            "INSERT INTO images (investigation_id, file_name, file_path, mime_type, sha256, file_size, source_type, status) "
            "VALUES (1, 'a.jpg', ?, 'image/jpeg', ?, 10, 'UPLOADED', ?)"
        )
        conn.execute(insert, ("images/inv-1/a.jpg", "a" * 64, "READY"))
        assert conn.execute("SELECT status FROM images").fetchone() == ("READY",)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(insert, ("images/inv-1/b.jpg", "b" * 64, "IDENTIFIED"))
        with pytest.raises(sqlite3.IntegrityError):  # same file twice in one investigation
            conn.execute(insert, ("images/inv-1/c.jpg", "a" * 64, "READY"))
    finally:
        conn.close()


def test_embedding_and_similarity_constraints(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    conn = connect(url)
    try:
        conn.execute("INSERT INTO users (email, password_hash) VALUES ('a@example.com', 'h')")
        conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
        conn.execute(
            "INSERT INTO images (investigation_id, file_name, file_path, mime_type, sha256, file_size, source_type) "
            "VALUES (1, 'a.jpg', 'images/inv-1/a.jpg', 'image/jpeg', ?, 10, 'UPLOADED')",
            ("a" * 64,),
        )
        conn.executemany("INSERT INTO faces (image_id, face_index, x, y, width, height) VALUES (1, ?, 0, 0, 5, 5)", [(0,), (1,)])
        insert = "INSERT INTO embeddings (face_id, model_name, model_version, dimension, status, vector) VALUES (?, 'sface', '2021dec', 2, ?, ?)"
        conn.execute(insert, (1, "READY", b"\x00" * 8))
        for face_id, status, vector in [(2, "READY", None), (2, "READY", b"\x00" * 4), (2, "UNKNOWN", None), (1, "READY", b"\x00" * 8)]:
            with pytest.raises(sqlite3.IntegrityError):  # vector rules, status CHECK, one per face+model
                conn.execute(insert, (face_id, status, vector))
        conn.execute(insert, (2, "FAILED", None))

        result = "INSERT INTO similarity_results (investigation_id, reference_face_id, candidate_face_id, similarity_score, model_name) VALUES (1, 1, 2, 0.5, 'sface_2021dec')"
        conn.execute(result)
        with pytest.raises(sqlite3.IntegrityError):  # no duplicate result rows
            conn.execute(result)
        conn.execute("DELETE FROM faces WHERE id = 2")  # cascades to its embedding and results
        assert conn.execute("SELECT (SELECT count(*) FROM embeddings) || '/' || (SELECT count(*) FROM similarity_results)").fetchone() == ("1/0",)
    finally:
        conn.close()


USER_NAMES = "4e606d618532"


def test_user_names_migration_keeps_existing_accounts_and_enforces_unique_username(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, OSINT_DISCOVERY)
    seed_discovered_profile(url)  # an account that investigations reference: the upgrade must not rebuild users
    command.upgrade(config, USER_NAMES)
    conn = connect(url)
    try:
        assert conn.execute("SELECT username, first_name FROM users").fetchall() == [(None, None)]
        conn.execute("UPDATE users SET username = 'ada'")
        with pytest.raises(sqlite3.IntegrityError):  # usernames are unique
            conn.execute("INSERT INTO users (email, password_hash, username) VALUES ('b@example.com', 'x', 'ada')")
        conn.execute("INSERT INTO users (email, password_hash) VALUES ('c@example.com', 'x')")  # NULLs don't clash
        conn.commit()
    finally:
        conn.close()

    command.downgrade(config, "-1")
    command.upgrade(config, "head")


EVIDENCE_ENGINE = "5b9a04794181"


def seed_evidence_and_correlation(url: str) -> None:
    conn = connect(url)
    try:
        conn.execute("INSERT INTO users (email, password_hash) VALUES ('e@example.com', 'h')")
        conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
        conn.executemany("INSERT INTO investigation_inputs (investigation_id, input_type, input_value) VALUES (1, 'USERNAME', ?)", [("a",), ("b",)])
        insert = "INSERT INTO evidence (investigation_id, evidence_type, input_id, title, observed_at) VALUES (1, 'USERNAME', ?, 't', CURRENT_TIMESTAMP)"
        conn.executemany(insert, [(1,), (2,)])
        conn.execute(
            "INSERT INTO correlations (investigation_id, correlation_type, evidence_a_id, evidence_b_id, strength, explanation) "
            "VALUES (1, 'SHARED_ATTRIBUTE', 1, 2, 0.4, 'x')"
        )
        conn.commit()
    finally:
        conn.close()


def test_evidence_engine_migration_is_reversible_and_guards_data(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, EVIDENCE_ENGINE)
    command.downgrade(config, USER_NAMES)
    command.upgrade(config, EVIDENCE_ENGINE)
    seed_evidence_and_correlation(url)
    with pytest.raises(RuntimeError, match="refusing"):  # never silently drops evidence on downgrade
        command.downgrade(config, USER_NAMES)
    conn = connect(url)
    try:
        assert conn.execute("SELECT count(*) FROM correlations").fetchone() == (1,)
    finally:
        conn.close()


def test_evidence_engine_constraints(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "head")
    seed_evidence_and_correlation(url)
    conn = connect(url)
    try:
        evidence = "INSERT INTO evidence (investigation_id, evidence_type, input_id, profile_id, title, observed_at) VALUES (1, ?, ?, ?, 't', CURRENT_TIMESTAMP)"
        for row in [("USERNAME", None, None), ("USERNAME", 1, None), ("TEXT", None, None), ("USERNAME", 99, None)]:
            with pytest.raises(sqlite3.IntegrityError):  # exactly one subject, one per subject, type CHECK, real FK
                conn.execute(evidence, row)
        correlation = "INSERT INTO correlations (investigation_id, correlation_type, evidence_a_id, evidence_b_id, strength, explanation, status) VALUES (1, ?, ?, ?, ?, 'x', ?)"
        for row in [("SHARED_ATTRIBUTE", 1, 2, 0.4, "UNREVIEWED"), ("PROFILE_LINK", 1, 1, 1.0, "UNREVIEWED"),
                    ("PROFILE_LINK", 1, 2, 1.5, "UNREVIEWED"), ("PROFILE_LINK", 1, 2, 1.0, "CONFIRMED"), ("SIMILAR", 1, 2, 1.0, "UNREVIEWED")]:  # fmt: skip
            with pytest.raises(sqlite3.IntegrityError):  # duplicate, self, range, review status, type
                conn.execute(correlation, row)
        conn.execute("DELETE FROM investigation_inputs WHERE id = 2")  # subject gone: its evidence and correlations go too
        assert conn.execute("SELECT (SELECT count(*) FROM evidence) || '/' || (SELECT count(*) FROM correlations)").fetchone() == ("1/0",)
    finally:
        conn.close()


REPORT_FILES = "e5a7c2b9d104"


def test_report_migration_keeps_rows_and_adds_xlsx(alembic_config: tuple[Config, str]) -> None:
    config, url = alembic_config
    command.upgrade(config, "c3d1f0a9e7b2")
    conn = connect(url)
    try:
        conn.execute("INSERT INTO users (email, password_hash) VALUES ('r@example.com', 'h')")
        conn.execute("INSERT INTO investigations (owner_id, name) VALUES (1, 'Case')")
        conn.execute("INSERT INTO reports (investigation_id, report_type) VALUES (1, 'PDF')")
        conn.commit()
    finally:
        conn.close()
    command.upgrade(config, REPORT_FILES)
    conn = connect(url)
    try:
        assert conn.execute("SELECT report_type, status, file_size FROM reports").fetchall() == [("PDF", "PENDING", None)]
        conn.execute("INSERT INTO reports (investigation_id, report_type) VALUES (1, 'XLSX')")
        for bad in ("UPDATE reports SET sha256 = 'short'", "UPDATE reports SET file_size = -1", "INSERT INTO reports (investigation_id, report_type) VALUES (1, 'DOCX')"):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(bad)
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(RuntimeError, match="XLSX"):  # downgrade would violate the old CHECK
        command.downgrade(config, "-1")
