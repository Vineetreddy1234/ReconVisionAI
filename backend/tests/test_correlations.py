"""Evidence and correlation engine: generation, provenance, deterministic rules, review, security.

Records are seeded directly (no network, no CV models), then processed through the real API.
"""

import math
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Correlation,
    CorrelationType,
    Evidence,
    EvidenceType,
    Face,
    Image,
    ImageSourceType,
    ImageStatus,
    InputType,
    InvestigationInput,
    Profile,
    SimilarityResult,
    Source,
    User,
)
from app.core.security import create_access_token
from app.services.correlation_service import Proposed, correlation_guard, normalize_url, proposed
from tests.conftest import API, AuthHeaders

MODEL = "sface_2021dec"


def _account(db: Session, email: str) -> AuthHeaders:
    # Users are created directly (not via sign-up) so these tests don't depend on the registration flow.
    account = User(email=email, password_hash="not-a-real-hash")
    db.add(account)
    db.commit()
    return {"Authorization": f"Bearer {create_access_token(account.id)}"}


@pytest.fixture
def user_a(db: Session) -> AuthHeaders:
    return _account(db, "user.a@example.com")


@pytest.fixture
def user_b(db: Session) -> AuthHeaders:
    return _account(db, "user.b@example.com")


@pytest.fixture
def inv(client: TestClient, user_a: AuthHeaders) -> SimpleNamespace:
    investigation_id = client.post(f"{API}/investigations", json={"name": "Correlations"}, headers=user_a).json()["id"]
    return SimpleNamespace(id=investigation_id, url=f"{API}/investigations/{investigation_id}")


@pytest.fixture
def github(db: Session, source: Source) -> Source:
    return source


def add_input(db: Session, investigation_id: int, value: str) -> InvestigationInput:
    item = InvestigationInput(investigation_id=investigation_id, input_type=InputType.USERNAME, input_value=value)
    db.add(item)
    db.commit()
    return item


def add_profile(db: Session, investigation_id: int, source: Source, connector: str, username: str, url: str, *, input_id: int | None = None, display_name: str | None = None, **metadata) -> Profile:
    profile = Profile(
        investigation_id=investigation_id, source_id=source.id, connector=connector, username=username, profile_url=url,
        input_id=input_id, display_name=display_name, metadata_=metadata or None, last_seen_at=datetime(2026, 9, 1, tzinfo=UTC),
    )  # fmt: skip
    db.add(profile)
    db.commit()
    return profile


def add_image(db: Session, investigation_id: int, name: str, faces: int, status: ImageStatus = ImageStatus.READY) -> tuple[Image, list[Face]]:
    image = Image(
        investigation_id=investigation_id, file_name=name, file_path=f"x/{name}", mime_type="image/jpeg",
        sha256=(name.encode().hex() * 64)[:64], width=640, height=480, file_size=1, source_type=ImageSourceType.UPLOADED, status=status,
    )  # fmt: skip
    db.add(image)
    db.flush()
    found = [Face(image_id=image.id, face_index=i, x=10 * i, y=0, width=50, height=50, quality_score=0.9) for i in range(faces)]
    db.add_all(found)
    db.commit()
    return image, found


def add_result(db: Session, investigation_id: int, query: Face, candidate: Face, score: float, model: str = MODEL) -> SimilarityResult:
    result = SimilarityResult(
        investigation_id=investigation_id, reference_face_id=query.id, candidate_face_id=candidate.id,
        similarity_score=score, distance=1 - score, model_name=model,
    )  # fmt: skip
    db.add(result)
    db.commit()
    return result


def process(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders) -> dict:
    response = client.post(f"{inv.url}/correlations/process", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def correlations(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, **params) -> list[dict]:
    response = client.get(f"{inv.url}/correlations", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def evidence(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, **params) -> list[dict]:
    response = client.get(f"{inv.url}/evidence", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


# --- Evidence generation and provenance ----------------------------------------------------------


def test_empty_investigation_processes_to_nothing(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    run = process(client, inv, user_a)
    assert (run["evidence_total"], run["correlations_total"], run["correlations_created"]) == (0, 0, 0)
    assert run["by_type"] == {"USERNAME_MATCH": 0, "VISUAL_SIMILARITY": 0, "SHARED_ATTRIBUTE": 0, "PROFILE_LINK": 0}
    assert "human verification" in run["notice"]


def test_evidence_references_records_with_provenance(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    alice = add_input(db, inv.id, "alice")
    profile = add_profile(db, inv.id, github, "github", "alice", "https://github.com/alice", input_id=alice.id, display_name="Alice A")
    image, (face,) = add_image(db, inv.id, "one.jpg", 1)
    add_image(db, inv.id, "pending.jpg", 1, status=ImageStatus.PENDING)  # not analysed: no evidence yet
    other, (other_face,) = add_image(db, inv.id, "two.jpg", 1)
    result = add_result(db, inv.id, face, other_face, 0.42)

    run = process(client, inv, user_a)
    assert (run["evidence_total"], run["evidence_created"]) == (7, 7)  # username, profile, 2 images, 2 faces, 1 result
    items = {(e["evidence_type"], e["subject"]["id"]): e for e in evidence(client, inv, user_a)}
    assert {e["status"] for e in items.values()} == {"UNREVIEWED"}

    username = items[("USERNAME", alice.id)]
    assert username["subject"] == {"type": "USERNAME_INPUT", "id": alice.id} and username["source"] is None

    found = items[("PROFILE", profile.id)]
    assert found["subject"]["type"] == "PROFILE" and found["url"] == "https://github.com/alice"
    assert found["source"] == {"id": github.id, "name": "GitHub"}
    assert found["observed_at"].startswith("2026-09-01") and found["details"]["platform"] == "GitHub"
    assert "not an identity" in found["description"]

    assert items[("IMAGE", image.id)]["sha256"] == image.sha256
    assert items[("IMAGE", image.id)]["details"]["face_count"] == 1
    assert items[("FACE", face.id)]["details"]["image_id"] == image.id

    similarity = items[("SIMILARITY_RESULT", result.id)]["details"]
    assert (similarity["similarity_score"], similarity["model"], similarity["model_version"]) == (0.42, MODEL, "2021dec")
    assert (similarity["query_face_id"], similarity["candidate_face_id"]) == (face.id, other_face.id)


def test_evidence_is_not_duplicated_and_follows_new_records(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    add_input(db, inv.id, "alice")
    process(client, inv, user_a)
    again = process(client, inv, user_a)
    assert (again["evidence_total"], again["evidence_created"], again["evidence_updated"]) == (1, 0, 0)

    add_profile(db, inv.id, github, "github", "bob", "https://github.com/bob")
    later = process(client, inv, user_a)
    assert (later["evidence_total"], later["evidence_created"]) == (2, 1)
    assert db.scalar(select(func.count()).select_from(Evidence)) == 2


def test_evidence_of_other_models_is_not_generated(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    _, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    add_result(db, inv.id, a, b, 0.99, model="other_v1")
    assert process(client, inv, user_a)["by_type"]["VISUAL_SIMILARITY"] == 0
    assert evidence(client, inv, user_a, evidence_type="SIMILARITY_RESULT") == []


def test_deleting_a_subject_removes_its_evidence_and_correlations(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    image, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    add_result(db, inv.id, a, b, 0.8)
    process(client, inv, user_a)
    assert len(correlations(client, inv, user_a)) == 1
    assert client.delete(f"{inv.url}/images/{image.id}", headers=user_a).status_code == 204
    assert evidence(client, inv, user_a) == [] and correlations(client, inv, user_a) == []


# --- Rules -----------------------------------------------------------------------------------------


def test_username_match(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    alice = add_input(db, inv.id, "alice")
    match = add_profile(db, inv.id, github, "github", "Alice", "https://github.com/alice", input_id=alice.id)
    add_profile(db, inv.id, github, "gitlab", "alice2", "https://gitlab.com/alice2", input_id=alice.id)  # different username
    process(client, inv, user_a)
    [item] = correlations(client, inv, user_a, correlation_type="USERNAME_MATCH")
    assert item["strength"] == 1.0 and item["directed"] is True
    assert (item["evidence_a"]["evidence_type"], item["evidence_b"]["evidence_type"]) == ("USERNAME", "PROFILE")
    assert item["evidence_b"]["url"] == match.profile_url
    assert "does not show that the same person" in item["explanation"]
    assert "human verification" in item["notice"]


def test_profile_link_from_captured_website_only(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    linking = add_profile(db, inv.id, github, "github", "alice", "https://github.com/alice", website_url="http://www.GitLab.com/alice/")
    add_profile(db, inv.id, github, "gitlab", "alice", "https://gitlab.com/alice")
    add_profile(db, inv.id, github, "codeberg", "alice", "https://codeberg.org/alice", website_url="https://example.org/blog")  # not a profile
    process(client, inv, user_a)
    [item] = correlations(client, inv, user_a, correlation_type="PROFILE_LINK")
    assert item["evidence_a"]["url"] == linking.profile_url and item["evidence_b"]["url"] == "https://gitlab.com/alice"
    assert item["strength"] == 1.0 and item["details"]["website_url"] == "http://www.GitLab.com/alice/"
    assert "not followed or verified" in item["explanation"]


def test_shared_attributes_are_exact_and_weak_ones_are_marked(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    add_profile(db, inv.id, github, "github", "a1", "https://github.com/a1", website_url="https://alice.dev/", display_name="Alice  Smith")
    add_profile(db, inv.id, github, "gitlab", "a2", "https://gitlab.com/a2", website_url="https://ALICE.dev", display_name="alice smith")
    add_profile(db, inv.id, github, "devto", "a3", "https://dev.to/a3", display_name="Alice Smith")
    add_profile(db, inv.id, github, "keybase", "a4", "https://keybase.io/a4", display_name="Alice Smyth", location="Chennai")
    add_profile(db, inv.id, github, "codeberg", "a5", "https://codeberg.org/a5", location="Chennai")  # same city only: nothing
    process(client, inv, user_a)
    items = correlations(client, inv, user_a, correlation_type="SHARED_ATTRIBUTE")
    pairs = {(i["evidence_a"]["url"], i["evidence_b"]["url"]): i for i in items}
    assert set(pairs) == {
        ("https://github.com/a1", "https://gitlab.com/a2"),
        ("https://github.com/a1", "https://dev.to/a3"),
        ("https://gitlab.com/a2", "https://dev.to/a3"),
    }  # "Alice Smyth" (similar, not equal) and the shared location never correlate
    both = pairs[("https://github.com/a1", "https://gitlab.com/a2")]
    assert both["strength"] == 0.8 and [a["attribute"] for a in both["details"]["attributes"]] == ["website_url", "display_name"]
    name_only = pairs[("https://github.com/a1", "https://dev.to/a3")]
    assert name_only["strength"] == 0.4 and "weak signal" in name_only["explanation"]
    assert all(i["directed"] is False and i["evidence_a"]["id"] < i["evidence_b"]["id"] for i in items)


def test_visual_similarity_threshold_symmetry_and_score(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    _, (a, b, c) = add_image(db, inv.id, "three.jpg", 3)
    add_result(db, inv.id, b, a, 0.62)
    add_result(db, inv.id, a, b, 0.60)  # reverse direction: one correlation, the higher score
    add_result(db, inv.id, a, c, 0.30)  # below the 0.5 threshold
    run = process(client, inv, user_a)
    assert run["similarity_threshold"] == 0.5 and run["by_type"]["VISUAL_SIMILARITY"] == 1
    [item] = correlations(client, inv, user_a, correlation_type="VISUAL_SIMILARITY")
    assert item["strength"] == pytest.approx(0.62) and item["evidence_a"]["id"] < item["evidence_b"]["id"]
    assert {item["evidence_a"]["evidence_type"], item["evidence_b"]["evidence_type"]} == {"FACE"}
    details = item["details"]
    assert (details["similarity_score"], details["model"], details["metric"], details["threshold"]) == (0.62, MODEL, "cosine", 0.5)
    assert (details["query_face_id"], details["candidate_face_id"], details["same_image"]) == (b.id, a.id, True)
    assert "not identity" in item["explanation"]


def test_threshold_is_configurable(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "correlation_similarity_threshold", 0.25)
    _, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    add_result(db, inv.id, a, b, 0.30)
    assert process(client, inv, user_a)["by_type"]["VISUAL_SIMILARITY"] == 1


# --- Repeat runs and review --------------------------------------------------------------------


def test_repeat_runs_keep_ids_and_review_status(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    alice = add_input(db, inv.id, "alice")
    add_profile(db, inv.id, github, "github", "alice", "https://github.com/alice", input_id=alice.id)
    first = process(client, inv, user_a)
    assert (first["correlations_created"], first["correlations_total"]) == (1, 1)
    [item] = correlations(client, inv, user_a)
    accepted = client.patch(f"{inv.url}/correlations/{item['id']}", json={"status": "ACCEPTED"}, headers=user_a).json()
    assert accepted["status"] == "ACCEPTED" and accepted["reviewed_at"] is not None

    again = process(client, inv, user_a)
    assert (again["correlations_created"], again["correlations_existing"], again["correlations_unchanged"], again["correlations_total"]) == (0, 1, 1, 1)
    [same] = correlations(client, inv, user_a)
    assert (same["id"], same["status"]) == (item["id"], "ACCEPTED")
    assert db.scalar(select(func.count()).select_from(Correlation)) == 1


def test_stale_correlations_removed_unless_reviewed(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    first = add_profile(db, inv.id, github, "github", "a1", "https://github.com/a1", display_name="Same Name")
    add_profile(db, inv.id, github, "gitlab", "a2", "https://gitlab.com/a2", display_name="Same Name")
    third = add_profile(db, inv.id, github, "devto", "a3", "https://dev.to/a3", display_name="Same Name")
    process(client, inv, user_a)
    items = correlations(client, inv, user_a)
    assert len(items) == 3
    kept = next(i for i in items if {i["evidence_a"]["url"], i["evidence_b"]["url"]} == {first.profile_url, third.profile_url})
    client.patch(f"{inv.url}/correlations/{kept['id']}", json={"status": "DISMISSED"}, headers=user_a)

    third.display_name = "Changed"
    db.commit()
    run = process(client, inv, user_a)
    assert (run["correlations_removed"], run["correlations_total"]) == (1, 2)  # the unreviewed stale one went
    assert kept["id"] in {i["id"] for i in correlations(client, inv, user_a)}  # the reviewed one stays


def test_evidence_review(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    add_input(db, inv.id, "alice")
    process(client, inv, user_a)
    [item] = evidence(client, inv, user_a)
    url = f"{inv.url}/evidence/{item['id']}"
    accepted = client.patch(url, json={"status": "ACCEPTED"}, headers=user_a).json()
    assert accepted["status"] == "ACCEPTED" and accepted["reviewed_at"] and accepted["title"] == item["title"]
    assert client.get(url, headers=user_a).json()["status"] == "ACCEPTED"
    assert evidence(client, inv, user_a, status="UNREVIEWED") == []
    process(client, inv, user_a)
    assert client.get(url, headers=user_a).json()["status"] == "ACCEPTED"  # re-sync keeps the decision
    cleared = client.patch(url, json={"status": "UNREVIEWED"}, headers=user_a).json()
    assert cleared["status"] == "UNREVIEWED" and cleared["reviewed_at"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"status": "CONFIRMED"},
        {"status": "ACCEPTED", "title": "edited"},
        {"status": "ACCEPTED", "strength": 1.0},
        {"status": "ACCEPTED", "profile_id": 1},
        {},
    ],
)
def test_review_only_accepts_a_valid_status(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, body: dict) -> None:
    _, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    add_result(db, inv.id, a, b, 0.9)
    process(client, inv, user_a)
    [corr] = correlations(client, inv, user_a)
    first_evidence = evidence(client, inv, user_a)[0]
    assert client.patch(f"{inv.url}/correlations/{corr['id']}", json=body, headers=user_a).status_code == 422
    assert client.patch(f"{inv.url}/evidence/{first_evidence['id']}", json=body, headers=user_a).status_code == 422


def test_no_endpoint_creates_evidence_or_correlations_from_client_input(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    assert client.post(f"{inv.url}/evidence", json={"title": "x"}, headers=user_a).status_code == 405
    assert client.post(f"{inv.url}/correlations", json={"strength": 1}, headers=user_a).status_code == 405


def test_filters_and_pagination(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    _, faces = add_image(db, inv.id, "four.jpg", 4)
    for other in faces[1:]:
        add_result(db, inv.id, faces[0], other, 0.7)
    process(client, inv, user_a)
    page = client.get(f"{inv.url}/evidence", params={"evidence_type": "FACE", "limit": 2, "offset": 1}, headers=user_a).json()
    assert (page["total"], len(page["items"]), page["limit"], page["offset"]) == (4, 2, 2, 1)
    assert client.get(f"{inv.url}/evidence", params={"evidence_type": "TEXT"}, headers=user_a).status_code == 422
    assert client.get(f"{inv.url}/evidence", params={"limit": 0}, headers=user_a).status_code == 422

    items = correlations(client, inv, user_a)
    client.patch(f"{inv.url}/correlations/{items[0]['id']}", json={"status": "DISMISSED"}, headers=user_a)
    assert [i["id"] for i in correlations(client, inv, user_a, status="DISMISSED")] == [items[0]["id"]]
    assert len(correlations(client, inv, user_a, status="UNREVIEWED")) == 2
    face_ev = items[0]["evidence_b"]["id"]
    assert [i["id"] for i in correlations(client, inv, user_a, evidence_id=face_ev)] == [items[0]["id"]]


@pytest.mark.parametrize("status", ["COMPLETED", "ARCHIVED"])
def test_closed_investigation_is_read_only(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, status: str) -> None:
    add_input(db, inv.id, "alice")
    process(client, inv, user_a)
    [item] = evidence(client, inv, user_a)
    client.patch(inv.url, json={"status": status}, headers=user_a)
    assert client.post(f"{inv.url}/correlations/process", headers=user_a).status_code == 409
    assert client.patch(f"{inv.url}/evidence/{item['id']}", json={"status": "ACCEPTED"}, headers=user_a).status_code == 409
    assert len(evidence(client, inv, user_a)) == 1  # reading stays allowed


def test_concurrent_run_conflicts(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    with correlation_guard.exclusive(inv.id):
        response = client.post(f"{inv.url}/correlations/process", headers=user_a)
    assert response.status_code == 409 and "already running" in response.json()["detail"]
    assert process(client, inv, user_a)["evidence_total"] == 0  # released afterwards


# --- Security --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/correlations/process"), ("get", "/evidence"), ("get", "/evidence/1"), ("patch", "/evidence/1"),
     ("get", "/correlations"), ("get", "/correlations/1"), ("patch", "/correlations/1")],
)  # fmt: skip
def test_routes_require_auth(client: TestClient, inv: SimpleNamespace, method: str, path: str) -> None:
    assert client.request(method, f"{inv.url}{path}", json={"status": "ACCEPTED"}).status_code == 401


def test_other_users_and_other_investigations_get_404(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, user_b: AuthHeaders) -> None:
    _, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    add_result(db, inv.id, a, b, 0.9)
    process(client, inv, user_a)
    ev_id = evidence(client, inv, user_a)[0]["id"]
    corr_id = correlations(client, inv, user_a)[0]["id"]

    for method, path in [("post", "/correlations/process"), ("get", "/evidence"), ("get", f"/evidence/{ev_id}"),
                         ("patch", f"/evidence/{ev_id}"), ("get", "/correlations"), ("get", f"/correlations/{corr_id}"),
                         ("patch", f"/correlations/{corr_id}")]:  # fmt: skip
        response = client.request(method, f"{inv.url}{path}", json={"status": "DISMISSED"}, headers=user_b)
        assert response.status_code == 404, (method, path)

    own_other = client.post(f"{API}/investigations", json={"name": "Other"}, headers=user_a).json()["id"]
    other_url = f"{API}/investigations/{own_other}"
    assert client.get(f"{other_url}/evidence/{ev_id}", headers=user_a).status_code == 404
    assert client.patch(f"{other_url}/correlations/{corr_id}", json={"status": "ACCEPTED"}, headers=user_a).status_code == 404
    assert client.get(f"{inv.url}/evidence/{ev_id}", headers=user_a).json()["status"] == "UNREVIEWED"


# --- Rule validation and storage constraints -----------------------------------------------------


def _ev(id_: int) -> Evidence:
    item = Evidence(evidence_type=EvidenceType.FACE, title="f")
    item.id = id_
    return item


def test_proposals_are_validated_and_normalized() -> None:
    def make(kind: CorrelationType, a: int, b: int, strength: float = 0.5) -> Proposed:
        return Proposed(kind, _ev(a), _ev(b), strength, "x", {})

    assert proposed(make(CorrelationType.VISUAL_SIMILARITY, 9, 3)).key == (CorrelationType.VISUAL_SIMILARITY, 3, 9)
    assert proposed(make(CorrelationType.SHARED_ATTRIBUTE, 9, 3)).key == (CorrelationType.SHARED_ATTRIBUTE, 3, 9)
    assert proposed(make(CorrelationType.PROFILE_LINK, 9, 3)).key == (CorrelationType.PROFILE_LINK, 9, 3)  # directed
    with pytest.raises(ValueError, match="itself"):
        proposed(make(CorrelationType.SHARED_ATTRIBUTE, 4, 4))
    for bad in (math.nan, math.inf, -0.1, 1.01):
        with pytest.raises(ValueError, match="strength"):
            proposed(make(CorrelationType.SHARED_ATTRIBUTE, 1, 2, bad))


def test_normalize_url() -> None:
    assert normalize_url("https://www.GitHub.com/Alice/?tab=repos#x") == normalize_url("http://github.com/alice") == "github.com/alice"
    assert normalize_url("https://alice.dev/") == "alice.dev"
    assert normalize_url("ftp://example.org/x") is None and normalize_url("not a url") is None and normalize_url(None) is None


def test_database_enforces_evidence_and_correlation_invariants(db: Session, investigation, source: Source) -> None:
    profile = Profile(investigation_id=investigation.id, source_id=source.id, username="a", profile_url="https://github.com/a")
    db.add(profile)
    db.commit()
    now = datetime.now(UTC)

    def evidence_row(**subject) -> Evidence:
        return Evidence(investigation_id=investigation.id, evidence_type=EvidenceType.PROFILE, title="t", observed_at=now, **subject)

    for bad in ({}, {"profile_id": profile.id, "input_id": None, "image_id": 999}):
        db.add(evidence_row(**bad))
        with pytest.raises(IntegrityError):  # zero or two subjects / unknown subject
            db.commit()
        db.rollback()

    first = evidence_row(profile_id=profile.id)
    db.add(first)
    db.commit()
    db.add(evidence_row(profile_id=profile.id))
    with pytest.raises(IntegrityError):  # one evidence item per subject
        db.commit()
    db.rollback()

    other_profile = Profile(investigation_id=investigation.id, source_id=source.id, username="b", profile_url="https://github.com/b")
    db.add(other_profile)
    db.flush()
    second = evidence_row(profile_id=other_profile.id)
    db.add(second)
    db.commit()
    for strength, b_id in ((0.5, first.id), (1.5, second.id), (-0.1, second.id), (math.nan, second.id)):
        db.add(Correlation(investigation_id=investigation.id, correlation_type=CorrelationType.SHARED_ATTRIBUTE,
                           evidence_a_id=first.id, evidence_b_id=b_id, strength=strength, explanation="x"))  # fmt: skip
        with pytest.raises(IntegrityError):  # self-correlation / out-of-range strength
            db.commit()
        db.rollback()
