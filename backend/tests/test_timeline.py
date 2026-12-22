"""Investigation timeline: events from real records, idempotent sync, ordering, filters, security."""

# ruff: noqa: F811  (fixtures are shared by importing them from tests.test_correlations)

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Source, TimelineEvent, TimelineEventType
from tests.conftest import API, AuthHeaders
from tests.test_correlations import (  # noqa: F401
    add_image,
    add_input,
    add_profile,
    add_result,
    correlations,
    github,
    inv,
    process,
    user_a,
    user_b,
)


def timeline(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, **params) -> dict:
    response = client.get(f"{inv.url}/timeline", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def sync(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders) -> dict:
    response = client.post(f"{inv.url}/timeline/sync", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def all_events(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, **params) -> list[dict]:
    return timeline(client, inv, headers, page_size=100, **params)["items"]


@pytest.fixture
def seeded(db: Session, inv: SimpleNamespace, github: Source) -> SimpleNamespace:
    alice = add_input(db, inv.id, "alice")
    profile = add_profile(db, inv.id, github, "github", "alice", "https://github.com/alice", input_id=alice.id)
    image, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    image.processed_at = datetime(2026, 9, 2, tzinfo=UTC)
    result = add_result(db, inv.id, a, b, 0.73)
    db.commit()
    return SimpleNamespace(alice=alice, profile=profile, image=image, a=a, b=b, result=result)


# --- Recording and backfill --------------------------------------------------------------------


def test_actions_through_the_api_are_recorded(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    assert [e["event_type"] for e in all_events(client, inv, user_a)] == ["INVESTIGATION_CREATED"]
    client.post(f"{inv.url}/inputs", json={"input_type": "USERNAME", "input_value": "Alice"}, headers=user_a)
    client.post(f"{inv.url}/process", headers=user_a)
    events = all_events(client, inv, user_a)
    assert {e["event_type"] for e in events} == {"INVESTIGATION_CREATED", "USERNAME_ADDED", "INPUT_PROCESSED"}
    added = next(e for e in events if e["event_type"] == "USERNAME_ADDED")
    assert (added["entity_type"], added["details"]) == ("INPUT", {"username": "alice"})


def test_sync_backfills_from_real_records_and_is_idempotent(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    first = sync(client, inv, user_a)
    # username, profile, image uploaded + processed, 2 faces, 1 result + 1 search (the creation event already existed)
    assert (first["created"], first["existing"]) == (8, 1)
    second = sync(client, inv, user_a)
    assert (second["created"], second["existing"], second["total"]) == (0, 9, 9)
    assert db.scalar(select(func.count()).select_from(TimelineEvent)) == 9

    events = {e["event_type"]: e for e in all_events(client, inv, user_a)}
    s = seeded
    assert (events["PROFILE_DISCOVERED"]["entity_type"], events["PROFILE_DISCOVERED"]["entity_id"]) == ("PROFILE", s.profile.id)
    assert "GitHub profile found for username: alice" in events["PROFILE_DISCOVERED"]["description"]
    assert events["IMAGE_PROCESSED"]["occurred_at"].startswith("2026-09-02")  # the record's own timestamp
    assert "2 faces detected" in events["IMAGE_PROCESSED"]["description"]
    assert (events["SIMILARITY_RESULT_CREATED"]["entity_type"], events["SIMILARITY_RESULT_CREATED"]["entity_id"]) == ("SIMILARITY_RESULT", s.result.id)
    assert "0.73" in events["SIMILARITY_RESULT_CREATED"]["description"]
    assert events["SIMILARITY_SEARCHED"]["details"] == {"results": 1, "model": "sface_2021dec"}
    assert "INPUT_PROCESSED" not in events and "EMBEDDING_GENERATED" not in events  # those never happened


def test_correlation_processing_records_evidence_and_correlations(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    process(client, inv, user_a)  # the API hook syncs the timeline
    types = {e["event_type"] for e in all_events(client, inv, user_a)}
    assert {"EVIDENCE_CREATED", "CORRELATION_CREATED", "PROFILE_DISCOVERED"} <= types
    created = all_events(client, inv, user_a, event_type="CORRELATION_CREATED")
    assert all("Requires human verification" in e["description"] for e in created)
    assert not any("identity confirmed" in (e["description"] or "").lower() for e in created)


def test_reviews_are_recorded_with_their_real_time(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    process(client, inv, user_a)
    item = correlations(client, inv, user_a)[0]
    url = f"{inv.url}/correlations/{item['id']}"
    accepted = client.patch(url, json={"status": "ACCEPTED"}, headers=user_a).json()
    client.patch(url, json={"status": "UNREVIEWED"}, headers=user_a)
    client.patch(url, json={"status": "DISMISSED"}, headers=user_a)
    sync(client, inv, user_a)
    reviews = all_events(client, inv, user_a, event_type="CORRELATION_REVIEWED")
    assert [r["details"]["status"] for r in reviews] == ["DISMISSED", "UNREVIEWED", "ACCEPTED"]  # newest first
    assert reviews[2]["occurred_at"][:23] == accepted["reviewed_at"][:23]
    assert all(r["entity_type"] == "CORRELATION" and r["entity_id"] == item["id"] for r in reviews)
    assert "does not establish identity" in reviews[2]["description"]


# --- Ordering, filters, pagination -------------------------------------------------------------


def test_ordering_is_newest_first_with_id_tiebreak(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    sync(client, inv, user_a)
    events = all_events(client, inv, user_a)
    keys = [(e["occurred_at"], e["id"]) for e in events]
    assert keys == sorted(keys, reverse=True)
    same_time = [e for e in events if e["event_type"] == "FACE_DETECTED"]  # both faces were created in one commit
    assert len(same_time) == 2 and same_time[0]["id"] > same_time[1]["id"]


def test_filters_and_pagination(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    sync(client, inv, user_a)
    vision = timeline(client, inv, user_a, event_type=["FACE_DETECTED", "IMAGE_PROCESSED"])
    assert vision["total"] == 3 and {e["event_type"] for e in vision["items"]} == {"FACE_DETECTED", "IMAGE_PROCESSED"}
    faces = timeline(client, inv, user_a, entity_type="FACE")
    assert {e["event_type"] for e in faces["items"]} == {"FACE_DETECTED", "SIMILARITY_SEARCHED"}

    assert timeline(client, inv, user_a, **{"from": "2026-09-02T00:00:00Z", "to": "2026-09-02T23:59:59Z"})["total"] == 1
    assert timeline(client, inv, user_a, **{"from": "2100-01-01T00:00:00Z"})["total"] == 0

    page1 = timeline(client, inv, user_a, page=1, page_size=4)
    page2 = timeline(client, inv, user_a, page=2, page_size=4)
    page3 = timeline(client, inv, user_a, page=3, page_size=4)
    assert (page1["total"], len(page1["items"]), len(page2["items"]), len(page3["items"])) == (9, 4, 4, 1)
    assert not {e["id"] for e in page1["items"]} & {e["id"] for e in page2["items"]}
    assert timeline(client, inv, user_a, page=9, page_size=4)["items"] == []
    for bad in ({"page_size": 101}, {"page": 0}, {"event_type": "SEARCH_STARTED"}, {"entity_type": "EMBEDDING"}):
        assert client.get(f"{inv.url}/timeline", params=bad, headers=user_a).status_code == 422
    assert timeline(client, inv, user_a)["page_size"] == 50


# --- Integrity ---------------------------------------------------------------------------------


def test_deleting_a_record_removes_its_events(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    sync(client, inv, user_a)
    assert client.delete(f"{inv.url}/images/{seeded.image.id}", headers=user_a).status_code == 204
    types = {e["event_type"] for e in all_events(client, inv, user_a)}
    assert types == {"INVESTIGATION_CREATED", "USERNAME_ADDED", "PROFILE_DISCOVERED"}
    assert db.execute(text("PRAGMA foreign_key_check")).fetchall() == []


def test_sync_only_uses_this_investigations_records(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    other = client.post(f"{API}/investigations", json={"name": "Other"}, headers=user_a).json()["id"]
    foreign = add_input(db, other, "mallory")
    sync(client, inv, user_a)
    ids = {(e["entity_type"], e["entity_id"]) for e in all_events(client, inv, user_a)}
    assert ("INPUT", foreign.id) not in ids


def test_database_rejects_invalid_events(db: Session, investigation, source: Source) -> None:
    now = datetime.now(UTC)

    def event(key: str, **refs) -> TimelineEvent:
        return TimelineEvent(investigation_id=investigation.id, event_type=TimelineEventType.FACE_DETECTED, event_key=key, title="t", occurred_at=now, **refs)

    for bad in (event("a", face_id=999999), event("b", input_id=1, face_id=1)):
        db.add(bad)
        with pytest.raises(IntegrityError):  # missing record / two entities
            db.commit()
        db.rollback()
    db.add(TimelineEvent(investigation_id=999999, event_type=TimelineEventType.FACE_DETECTED, event_key="c", title="t", occurred_at=now))
    with pytest.raises(IntegrityError):  # missing investigation
        db.commit()


# --- Security and closed investigations ---------------------------------------------------------


def test_ownership(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    assert client.get(f"{inv.url}/timeline", headers=user_b).status_code == 404
    assert client.post(f"{inv.url}/timeline/sync", headers=user_b).status_code == 404
    assert client.get(f"{API}/investigations/999999/timeline", headers=user_a).status_code == 404
    assert client.get(f"{inv.url}/timeline").status_code == 401
    assert client.post(f"{inv.url}/timeline/sync").status_code == 401


@pytest.mark.parametrize("status", ["COMPLETED", "ARCHIVED"])
def test_closed_investigation_reads_but_does_not_sync(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace, status: str) -> None:
    client.patch(inv.url, json={"status": status}, headers=user_a)
    assert client.post(f"{inv.url}/timeline/sync", headers=user_a).status_code == 409
    assert timeline(client, inv, user_a)["total"] == 1  # reading works; nothing was added


def test_no_sensitive_fields(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    sync(client, inv, user_a)
    body = client.get(f"{inv.url}/timeline?page_size=100", headers=user_a).text
    assert "x/pair.jpg" not in body and "file_path" not in body and "vector" not in body


def test_timestamps_use_records_not_sync_time(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    sync(client, inv, user_a)
    discovered = all_events(client, inv, user_a, event_type="PROFILE_DISCOVERED")[0]["occurred_at"]
    stored = seeded.profile.discovered_at.replace(tzinfo=UTC)
    assert abs(datetime.fromisoformat(discovered) - stored) < timedelta(seconds=1)
