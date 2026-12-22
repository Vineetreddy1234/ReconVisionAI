"""Audit trail: what is recorded, with which result, by whom; append-only; safe content; owner-only access."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import AuditAction, AuditLog, AuditResult
from app.services import audit_service, report_service
from tests.conftest import API, DEFAULT_PASSWORD, AuthHeaders
from tests.image_fixtures import face_jpeg

A = AuditAction


def records(db: Session, action: AuditAction | None = None) -> list[AuditLog]:
    db.expire_all()
    query = select(AuditLog).order_by(AuditLog.id)
    return list(db.scalars(query.where(AuditLog.action == action) if action else query))


def user_id(client: TestClient, headers: AuthHeaders) -> int:
    return client.get(f"{API}/auth/me", headers=headers).json()["id"]


@pytest.fixture
def inv(client: TestClient, user_a: AuthHeaders) -> dict:
    return client.post(f"{API}/investigations", json={"name": "Audited"}, headers=user_a).json()


# --- Authentication --------------------------------------------------------------------------------


def test_login_success_and_failure(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    me = user_id(client, user_a)
    [success] = records(db, A.LOGIN_SUCCESS)  # the fixture's own sign-in
    assert (success.result, success.user_id, success.resource_type, success.resource_id) == (AuditResult.SUCCESS, me, "user", me)
    assert success.ip_address == "testclient" and success.details is None

    client.post(f"{API}/auth/login", json={"email": "user.a@example.com", "password": "Wrong-password-9"})
    client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "Wrong-password-9"})
    failures = records(db, A.LOGIN_FAILURE)
    assert [(f.result, f.user_id) for f in failures] == [(AuditResult.DENIED, None), (AuditResult.DENIED, None)]
    assert all(f.details == {"status_code": 401} for f in failures)  # no email, no password


def test_registration_success_is_recorded(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    [registered] = records(db, A.REGISTRATION_SUCCESS)
    assert (registered.result, registered.user_id) == (AuditResult.SUCCESS, user_id(client, user_a))


def test_registration_failures_are_recorded(client: TestClient, db: Session) -> None:
    client.post(f"{API}/auth/register/verify-code", json={"email": "x@example.com", "code": "123456"})
    [failure] = records(db, A.REGISTRATION_FAILURE)
    assert (failure.result, failure.details) == (AuditResult.FAILED, {"status_code": 400})


def test_token_failures_are_recorded_but_missing_tokens_are_not(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    me = user_id(client, user_a)
    client.get(f"{API}/investigations", headers={"Authorization": f"Bearer {create_access_token(me, timedelta(seconds=-1))}"})
    client.get(f"{API}/investigations", headers={"Authorization": "Bearer not.a.jwt"})
    client.get(f"{API}/investigations")  # no token at all: just a 401, not an audit event
    assert [(r.action, r.result) for r in records(db) if r.action in (A.TOKEN_EXPIRED, A.TOKEN_FAILURE)] == [
        (A.TOKEN_EXPIRED, AuditResult.DENIED),
        (A.TOKEN_FAILURE, AuditResult.DENIED),
    ]


# --- Investigation actions -------------------------------------------------------------------------


def test_investigation_lifecycle(client: TestClient, db: Session, user_a: AuthHeaders, inv: dict) -> None:
    me = user_id(client, user_a)
    url = f"{API}/investigations/{inv['id']}"
    [created] = records(db, A.INVESTIGATION_CREATED)
    assert (created.user_id, created.investigation_id, created.resource_id, created.result) == (me, inv["id"], inv["id"], AuditResult.SUCCESS)

    client.patch(url, json={"name": "Renamed"}, headers=user_a)
    client.patch(url, json={"status": "ARCHIVED"}, headers=user_a)
    assert [r.action for r in records(db) if r.action in (A.INVESTIGATION_UPDATED, A.INVESTIGATION_STATUS_CHANGED)] == [
        A.INVESTIGATION_UPDATED, A.INVESTIGATION_STATUS_CHANGED,
    ]  # fmt: skip
    assert records(db, A.INVESTIGATION_STATUS_CHANGED)[0].details == {"status": "ARCHIVED"}

    assert client.delete(url, headers=user_a).status_code == 204
    [deleted] = records(db, A.INVESTIGATION_DELETED)
    assert (deleted.investigation_id, deleted.result) == (inv["id"], AuditResult.SUCCESS)
    assert len(records(db)) >= 4  # the trail outlives the investigation (no cascade)


def test_username_actions_and_failed_duplicate(client: TestClient, db: Session, user_a: AuthHeaders, inv: dict) -> None:
    url = f"{API}/investigations/{inv['id']}/inputs"
    added = client.post(url, json={"input_type": "USERNAME", "input_value": "alice"}, headers=user_a).json()
    client.post(url, json={"input_type": "USERNAME", "input_value": "ALICE"}, headers=user_a)  # 409 duplicate
    client.delete(f"{url}/{added['id']}", headers=user_a)
    adds = records(db, A.USERNAME_ADDED)
    assert [(r.result, r.details) for r in adds] == [(AuditResult.SUCCESS, None), (AuditResult.FAILED, {"status_code": 409})]
    assert adds[0].resource_id == added["id"]
    [removed] = records(db, A.USERNAME_REMOVED)
    assert (removed.resource_type, removed.resource_id) == ("input", added["id"])


def test_image_upload_similarity_and_reviews(client: TestClient, db: Session, user_a: AuthHeaders, inv: dict) -> None:
    url = f"{API}/investigations/{inv['id']}"
    image = client.post(f"{url}/images", files={"file": ("pair.jpg", face_jpeg(2), "image/jpeg")}, headers=user_a).json()
    [upload] = records(db, A.IMAGE_UPLOADED)
    assert (upload.resource_id, upload.details) == (image["id"], {"faces": 2, "image_status": "READY"})

    face = client.get(f"{url}/faces", headers=user_a).json()[0]
    assert client.post(f"{url}/faces/{face['id']}/similarity", json={"top_k": 5}, headers=user_a).status_code == 200
    [search] = records(db, A.SIMILARITY_SEARCH_COMPLETED)
    assert (search.resource_type, search.resource_id, search.result) == ("face", face["id"], AuditResult.SUCCESS)

    client.post(f"{url}/correlations/process", headers=user_a)
    evidence = client.get(f"{url}/evidence", headers=user_a).json()["items"][0]
    client.patch(f"{url}/evidence/{evidence['id']}", json={"status": "ACCEPTED"}, headers=user_a)
    correlation = client.get(f"{url}/correlations", headers=user_a).json()["items"][0]
    client.patch(f"{url}/correlations/{correlation['id']}", json={"status": "DISMISSED"}, headers=user_a)
    [ev] = records(db, A.EVIDENCE_REVIEWED)
    [co] = records(db, A.CORRELATION_REVIEWED)
    assert (ev.resource_id, ev.details) == (evidence["id"], {"status": "ACCEPTED"})
    assert (co.resource_id, co.details) == (correlation["id"], {"status": "DISMISSED"})
    assert records(db, A.CORRELATIONS_PROCESSED)[0].result is AuditResult.SUCCESS


def test_report_actions_and_denied_access(client: TestClient, db: Session, user_a: AuthHeaders, user_b: AuthHeaders, inv: dict) -> None:
    url = f"{API}/investigations/{inv['id']}/reports"
    report = client.post(url, json={"format": "pdf"}, headers=user_a).json()
    client.get(f"{url}/{report['id']}/download", headers=user_a)
    client.get(f"{url}/{report['id']}/download", headers=user_b)  # another account: 404, recorded as DENIED
    client.delete(f"{url}/{report['id']}", headers=user_a)
    [created] = records(db, A.REPORT_CREATED)
    assert (created.resource_id, created.details) == (report["id"], {"format": "pdf", "status": "COMPLETED"})
    downloads = records(db, A.REPORT_DOWNLOADED)
    assert [(d.result, d.user_id) for d in downloads] == [
        (AuditResult.SUCCESS, user_id(client, user_a)), (AuditResult.DENIED, user_id(client, user_b)),
    ]  # fmt: skip
    assert downloads[1].investigation_id == inv["id"] and downloads[1].details == {"status_code": 404}
    [deleted] = records(db, A.REPORT_DELETED)
    assert (deleted.resource_id, deleted.result) == (report["id"], AuditResult.SUCCESS)


def test_failed_report_generation_is_not_recorded_as_success(client: TestClient, db: Session, user_a: AuthHeaders, inv: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_snapshot):  # noqa: ANN001, ANN202
        raise RuntimeError("boom")

    monkeypatch.setattr(report_service, "render_json", boom)
    assert client.post(f"{API}/investigations/{inv['id']}/reports", json={"format": "json"}, headers=user_a).json()["status"] == "FAILED"
    [created] = records(db, A.REPORT_CREATED)
    assert (created.result, created.details) == (AuditResult.FAILED, {"format": "json", "status": "FAILED"})


def test_plain_reads_are_not_recorded_but_graph_and_timeline_views_are(client: TestClient, db: Session, user_a: AuthHeaders, inv: dict) -> None:
    before = len(records(db))
    url = f"{API}/investigations/{inv['id']}"
    for path in ("", "/summary", "/evidence", "/reports", "/images"):
        client.get(f"{url}{path}", headers=user_a)
    assert len(records(db)) == before
    client.get(f"{url}/graph", headers=user_a)
    client.get(f"{url}/timeline", headers=user_a)
    assert [r.action for r in records(db)[before:]] == [A.GRAPH_VIEWED, A.TIMELINE_VIEWED]


# --- Integrity and privacy -------------------------------------------------------------------------


def test_audit_log_is_append_only_in_the_database(client: TestClient, db: Session, user_a: AuthHeaders) -> None:
    assert records(db)
    for statement in ("UPDATE audit_logs SET result = 'SUCCESS'", "DELETE FROM audit_logs"):
        with pytest.raises(DatabaseError, match="append-only"):
            db.execute(text(statement))
        db.rollback()


def test_records_never_contain_secrets(client: TestClient, db: Session, user_a: AuthHeaders, inv: dict) -> None:
    client.post(f"{API}/investigations/{inv['id']}/inputs", json={"input_type": "USERNAME", "input_value": "alice"}, headers=user_a)
    client.post(f"{API}/investigations/{inv['id']}/reports", json={"format": "json"}, headers=user_a)
    dump = " ".join(repr((r.details, r.user_agent, r.resource_type)) for r in records(db))
    for secret in (DEFAULT_PASSWORD, user_a["Authorization"].split()[1], "Bearer", "alice", "storage", "reports/inv-", "password"):
        assert secret not in dump, secret


def test_audit_write_failure_does_not_break_the_request(client: TestClient, db: Session, user_a: AuthHeaders, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def broken(_overrides, record):  # noqa: ANN001, ANN202
        audit_service.logger.error("audit_write_failed action=%s result=%s", record.action, record.result)

    monkeypatch.setattr(audit_service, "write", broken)
    response = client.post(f"{API}/investigations", json={"name": "Still works"}, headers=user_a)
    assert response.status_code == 201
    assert "audit_write_failed action=INVESTIGATION_CREATED" in caplog.text


# --- Read access -----------------------------------------------------------------------------------


def test_owner_can_read_filter_and_page_the_trail(client: TestClient, db: Session, user_a: AuthHeaders, user_b: AuthHeaders, inv: dict) -> None:
    url = f"{API}/investigations/{inv['id']}"
    for name in ("a1", "a2", "a3"):
        client.post(f"{url}/inputs", json={"input_type": "USERNAME", "input_value": name}, headers=user_a)
    client.get(f"{url}/graph", headers=user_b)  # another account probing: DENIED
    body = client.get(f"{url}/audit-logs", headers=user_a).json()
    assert body["total"] == 5 and body["page_size"] == 50
    times = [(i["occurred_at"], i["id"]) for i in body["items"]]
    assert times == sorted(times, reverse=True)
    assert body["items"][0]["action"] == "GRAPH_VIEWED" and body["items"][0]["actor"] == "another account"
    assert body["items"][-1]["action"] == "INVESTIGATION_CREATED" and body["items"][-1]["actor"] == "you"
    assert all(set(i) == {"id", "occurred_at", "action", "result", "resource_type", "resource_id", "actor", "details"} for i in body["items"])

    denied = client.get(f"{url}/audit-logs", params={"result": "DENIED"}, headers=user_a).json()
    assert [i["action"] for i in denied["items"]] == ["GRAPH_VIEWED"]
    inputs = client.get(f"{url}/audit-logs", params={"category": "investigation", "page_size": 2, "page": 2}, headers=user_a).json()
    assert (inputs["total"], len(inputs["items"])) == (5, 2)
    for bad in ({"category": "everything"}, {"result": "MAYBE"}, {"page_size": 101}, {"page": 0}):
        assert client.get(f"{url}/audit-logs", params=bad, headers=user_a).status_code == 422


def test_audit_logs_are_owner_only_and_read_only(client: TestClient, user_a: AuthHeaders, user_b: AuthHeaders, inv: dict) -> None:
    url = f"{API}/investigations/{inv['id']}/audit-logs"
    assert client.get(url, headers=user_b).status_code == 404
    assert client.get(url).status_code == 401
    for method in ("post", "put", "patch", "delete"):
        assert client.request(method, url, json={"action": "LOGIN_SUCCESS"}, headers=user_a).status_code == 405
