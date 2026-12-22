"""Investigation graph: nodes are stored records, edges are stored relationships or Phase 8 correlations."""

# ruff: noqa: F811  (fixtures are shared by importing them from tests.test_correlations)

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Embedding, EmbeddingStatus, InputType, InvestigationInput, Source
from tests.conftest import API, AuthHeaders
from tests.test_correlations import add_image, add_input, add_profile, add_result, github, inv, process, user_a, user_b  # noqa: F401


def graph(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, **params) -> dict:
    response = client.get(f"{inv.url}/graph", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def seeded(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> SimpleNamespace:
    alice = add_input(db, inv.id, "alice")
    gh = add_profile(db, inv.id, github, "github", "alice", "https://github.com/alice", input_id=alice.id,
                     display_name="Alice", website_url="https://gitlab.com/alice")  # fmt: skip
    gl = add_profile(db, inv.id, github, "gitlab", "alice", "https://gitlab.com/alice", input_id=alice.id, display_name="Alice")
    image, (a, b) = add_image(db, inv.id, "pair.jpg", 2)
    result = add_result(db, inv.id, a, b, 0.73)
    db.add(Embedding(face_id=a.id, model_name="sface", model_version="2021dec", dimension=2, status=EmbeddingStatus.READY, vector=b"\x01" * 8))
    image_input = InvestigationInput(investigation_id=inv.id, input_type=InputType.IMAGE, input_value="pair.jpg", image_id=image.id)
    db.add(image_input)
    db.commit()
    process(client, inv, user_a)
    return SimpleNamespace(alice=alice, gh=gh, gl=gl, image=image, a=a, b=b, result=result, image_input=image_input)


def test_empty_investigation_has_an_empty_graph(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    body = graph(client, inv, user_a)
    assert (body["nodes"], body["edges"], body["node_count"], body["edge_count"]) == ([], [], 0, 0)
    assert "do not establish identity" in body["notice"]


def test_nodes_are_stored_records_with_stable_ids(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace, github: Source) -> None:
    body = graph(client, inv, user_a)
    nodes = {n["id"]: n for n in body["nodes"]}
    s = seeded
    for node_id in (f"input:{s.alice.id}", f"input:{s.image_input.id}", f"profile:{s.gh.id}", f"profile:{s.gl.id}", f"source:{github.id}",
                    f"image:{s.image.id}", f"face:{s.a.id}", f"face:{s.b.id}", f"similarity:{s.result.id}"):  # fmt: skip
        assert node_id in nodes, node_id
    assert {n["node_type"] for n in body["nodes"]} == {"input", "profile", "source", "image", "face", "similarity", "evidence", "correlation"}
    assert body["node_count"] == len(body["nodes"]) and body["edge_count"] == len(body["edges"])
    assert nodes[f"input:{s.alice.id}"]["data"] == {"input_type": "USERNAME", "value": "alice", "status": "PENDING"}
    profile = nodes[f"profile:{s.gh.id}"]["data"]
    assert (profile["platform"], profile["username"], profile["display_name"], profile["url"]) == ("GitHub", "alice", "Alice", "https://github.com/alice")
    assert nodes[f"source:{github.id}"]["data"]["connectors"] == ["github", "gitlab"]
    assert nodes[f"image:{s.image.id}"]["data"]["face_count"] == 2
    assert nodes[f"face:{s.a.id}"]["data"]["quality_score"] == 0.9
    sim = nodes[f"similarity:{s.result.id}"]["data"]
    assert (sim["similarity_score"], sim["model"], sim["target_face"], sim["matched_face"]) == (0.73, "sface_2021dec", "Face 1 · pair.jpg", "Face 2 · pair.jpg")
    labels = " ".join([n["label"] for n in body["nodes"]] + [e["label"] or "" for e in body["edges"]]).lower()
    assert not any(word in labels for word in ("identity", "same person", "confirmed", "verified person"))


def test_edges_follow_stored_relationships(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace, github: Source) -> None:
    s = seeded
    edges = {e["id"]: e for e in graph(client, inv, user_a)["edges"]}
    for edge_id in (
        f"discovered_for:input:{s.alice.id}->profile:{s.gh.id}",
        f"found_on:source:{github.id}->profile:{s.gh.id}",
        f"references:input:{s.image_input.id}->image:{s.image.id}",
        f"contains:image:{s.image.id}->face:{s.a.id}",
        f"query:face:{s.a.id}->similarity:{s.result.id}",
        f"candidate:similarity:{s.result.id}->face:{s.b.id}",
    ):
        assert edge_id in edges, edge_id
    assert {e["edge_type"] for e in edges.values()} == {
        "discovered_for", "found_on", "references", "contains", "query", "candidate", "evidence_of", "correlates", "correlation",
    }  # fmt: skip
    evidence_edges = [e for e in edges.values() if e["edge_type"] == "evidence_of"]
    assert {e["target"] for e in evidence_edges} >= {f"profile:{s.gh.id}", f"face:{s.a.id}", f"similarity:{s.result.id}", f"input:{s.alice.id}"}

    correlation_edges = {e["data"]["correlation_type"]: e for e in edges.values() if e["edge_type"] == "correlation"}
    link = next(e for e in edges.values() if e["edge_type"] == "correlation" and e["data"]["correlation_type"] == "PROFILE_LINK")
    assert (link["source"], link["target"], link["strength"], link["review_status"]) == (f"profile:{s.gh.id}", f"profile:{s.gl.id}", 1.0, "UNREVIEWED")
    weak = correlation_edges["SHARED_ATTRIBUTE"]
    assert (weak["strength"], weak["data"]["weak"]) == (0.4, True) and "weak" in weak["label"]
    visual = correlation_edges["VISUAL_SIMILARITY"]
    assert {visual["source"], visual["target"]} == {f"face:{s.a.id}", f"face:{s.b.id}"} and visual["strength"] == pytest.approx(0.73)
    # Every correlation node links to both of its evidence nodes.
    correlates = [e for e in edges.values() if e["edge_type"] == "correlates"]
    correlation_count = sum(1 for e in edges.values() if e["edge_type"] == "correlation")
    assert len(correlates) == 2 * correlation_count and all(e["target"].startswith("evidence:") for e in correlates)
    nodes = {n["id"] for n in graph(client, inv, user_a)["nodes"]}
    assert all(e["source"] in nodes and e["target"] in nodes for e in edges.values())


def test_graph_is_deterministic_and_read_only(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    first = graph(client, inv, user_a)
    timeline_before = client.get(f"{inv.url}/timeline", headers=user_a).json()["total"]
    assert graph(client, inv, user_a) == first
    assert client.get(f"{inv.url}/timeline", headers=user_a).json()["total"] == timeline_before


def test_node_type_filter(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    body = client.get(f"{inv.url}/graph?node_types=profile&node_types=source", headers=user_a).json()
    assert {n["node_type"] for n in body["nodes"]} == {"profile", "source"}
    assert {e["edge_type"] for e in body["edges"]} == {"found_on", "correlation"}  # profile-to-profile correlations stay
    assert client.get(f"{inv.url}/graph?node_types=embedding", headers=user_a).status_code == 422


def test_no_sensitive_fields(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    response = client.get(f"{inv.url}/graph", headers=user_a)
    assert "x/pair.jpg" not in response.text  # stored file path
    assert "password" not in response.text.lower()
    keys = {key for item in response.json()["nodes"] + response.json()["edges"] for key in item["data"]}
    assert not keys & {"file_path", "vector", "embedding", "sha256", "storage", "owner_id"}
    assert "embedding" not in {n["node_type"] for n in response.json()["nodes"]}


def test_ownership_and_isolation(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, user_b: AuthHeaders, seeded: SimpleNamespace) -> None:
    assert client.get(f"{inv.url}/graph", headers=user_b).status_code == 404
    assert client.get(f"{API}/investigations/999999/graph", headers=user_a).status_code == 404
    assert client.get(f"{inv.url}/graph").status_code == 401

    other_id = client.post(f"{API}/investigations", json={"name": "Other"}, headers=user_a).json()["id"]
    add_input(db, other_id, "bob")
    add_image(db, other_id, "other.jpg", 1)
    other_nodes = {n["id"] for n in client.get(f"{API}/investigations/{other_id}/graph", headers=user_a).json()["nodes"]}
    assert len(other_nodes) == 3
    assert not other_nodes & {n["id"] for n in graph(client, inv, user_a)["nodes"]}


def test_closed_investigation_graph_is_readable(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, seeded: SimpleNamespace) -> None:
    client.patch(inv.url, json={"status": "ARCHIVED"}, headers=user_a)
    assert graph(client, inv, user_a)["node_count"] > 0
