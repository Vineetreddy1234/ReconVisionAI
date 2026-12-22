"""Export content: PDF, JSON, CSV (ZIP) and XLSX render the same stored snapshot, completely and safely."""

# ruff: noqa: F811  (fixtures are shared by importing them from tests.test_correlations)

import base64
import csv
import io
import json
import re
import zipfile
import zlib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Correlation, Embedding, Evidence, Face, Image, SimilarityResult, Source, TimelineEvent
from tests.conftest import AuthHeaders
from tests.image_fixtures import face_jpeg
from tests.test_correlations import add_image, add_input, add_profile, add_result, github, inv, process, user_a, user_b  # noqa: F401

FORBIDDEN = ("confirmed identity", "same person", "identity confirmed", "person identified", "identity probability",
             "identity confidence", "most likely person", "best match", "primary suspect", "likely identity")  # fmt: skip


def identity_claims(text: str) -> list[str]:
    """Forbidden phrases used affirmatively. Negated methodology text ("does not show that the same person",
    "are not identity probabilities") is allowed: a "not" within the preceding 40 characters negates it."""
    lowered = " ".join(text.lower().split())
    return [
        f"...{lowered[max(0, m.start() - 40) : m.end()]}"
        for phrase in FORBIDDEN
        for m in re.finditer(re.escape(phrase), lowered)
        if " not " not in lowered[max(0, m.start() - 40) : m.start()]
    ]


def test_identity_claim_check_is_negation_aware() -> None:
    assert identity_claims("This does not show that the same person controls it. Scores are not identity probabilities.") == []
    assert identity_claims("Result: same person.") and identity_claims("Identity confirmed for this account")


def pdf_text(data: bytes) -> str:
    """Text drawn in a ReportLab PDF: decode each content stream (ASCII85, then Flate); no PDF library needed."""
    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\n?endstream", data, re.S):
        raw = match.group(1).strip()
        try:
            if raw.endswith(b"~>"):
                raw = base64.a85decode(raw[:-2].replace(b"\n", b""))
            chunks.append(zlib.decompress(raw).decode("latin-1"))
        except (ValueError, zlib.error):
            continue  # images and other binary streams
    # Text-showing operands look like "(Some text) Tj"; undo PDF string escapes.
    return " ".join(m.replace("\\(", "(").replace("\\)", ")") for m in re.findall(r"\((.*?)(?<!\\)\) Tj", " ".join(chunks)))


def generate(client: TestClient, inv: SimpleNamespace, headers: AuthHeaders, fmt: str) -> tuple[dict, bytes]:
    meta = client.post(f"{inv.url}/reports", json={"format": fmt}, headers=headers)
    assert meta.status_code == 201, meta.text
    assert meta.json()["status"] == "COMPLETED", meta.json()
    download = client.get(f"{inv.url}/reports/{meta.json()['id']}/download", headers=headers)
    assert download.status_code == 200
    return meta.json(), download.content


@pytest.fixture
def populated(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> SimpleNamespace:
    """Records across every table: inputs, profiles, a real stored image with faces, an image whose file is
    missing, embeddings (with a vector), similarity, evidence, correlations, timeline and graph."""
    alice = add_input(db, inv.id, "alice")
    add_profile(db, inv.id, github, "github", "alice", "https://github.com/alice", input_id=alice.id, display_name="Alice",
                website_url="https://gitlab.com/alice", bio="=HYPERLINK(\"http://x\")")  # fmt: skip
    add_profile(db, inv.id, github, "gitlab", "alice", "https://gitlab.com/alice", input_id=alice.id, display_name="Alice")
    uploaded = client.post(f"{inv.url}/images", files={"file": ("pair.jpg", face_jpeg(2), "image/jpeg")}, headers=user_a)
    assert uploaded.status_code == 201, uploaded.text
    faces = list(db.scalars(select(Face).where(Face.image_id == uploaded.json()["id"]).order_by(Face.face_index)))
    assert len(faces) == 2
    add_result(db, inv.id, faces[0], faces[1], 0.73)
    assert db.scalar(select(func.count()).select_from(Embedding).where(Embedding.vector.is_not(None))) == 2  # vectors are stored
    add_image(db, inv.id, "gone.jpg", 1)  # its file does not exist: the PDF must still build
    process(client, inv, user_a)
    assert client.post(f"{inv.url}/timeline/sync", headers=user_a).status_code == 200
    return SimpleNamespace(faces=faces)


def counts(db: Session) -> dict[str, int]:
    models = {"evidence": Evidence, "correlations": Correlation, "similarity_results": SimilarityResult, "timeline_events": TimelineEvent, "images": Image}
    return {name: db.scalar(select(func.count()).select_from(model)) or 0 for name, model in models.items()}


# --- JSON ----------------------------------------------------------------------------------------


def test_json_export_is_complete_deterministic_and_safe(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, populated: SimpleNamespace) -> None:
    before = counts(db)
    meta, data = generate(client, inv, user_a, "json")
    export = json.loads(data)
    assert (export["format"], export["version"], export["report_id"], export["investigation"]["id"]) == ("reconvision-investigation", "1.0", meta["id"], inv.id)
    for key in ("investigation", "inputs", "sources", "profiles", "images", "faces", "embeddings", "similarity_results",
                "evidence", "correlations", "timeline_events", "graph", "graph_summary", "counts"):  # fmt: skip
        assert key in export, key
    db_counts = counts(db)
    for key in ("evidence", "correlations", "similarity_results", "timeline_events", "images"):
        assert len(export[key]) == db_counts[key], key
    assert counts(db) == before  # generating an export changed nothing (no new evidence/correlations/events)

    for key in ("inputs", "profiles", "images", "faces", "similarity_results", "evidence", "correlations"):
        ids = [item["id"] for item in export[key]]
        assert ids == sorted(ids), key
    times = [(e["occurred_at"], e["id"]) for e in export["timeline_events"]]
    assert times == sorted(times)  # oldest first
    assert export["embeddings"][0] == export["embeddings"][0] | {"model_name": "sface", "dimension": 128, "status": "READY"}
    assert "vector" not in export["embeddings"][0]
    assert export["graph_summary"]["node_count"] == len(export["graph"]["nodes"]) == client.get(f"{inv.url}/graph", headers=user_a).json()["node_count"]
    assert all(c["notice"] == "Potential correlation · Requires human verification" for c in export["correlations"])

    text = data.decode()
    for secret in ("password", "hash", "file_path", "x/gone.jpg", "images/inv-", "Bearer", "jwt", "sqlite", "storage", "\\u0007"):
        assert secret not in text, secret
    assert user_a["Authorization"].split()[1] not in text

    _, again = generate(client, inv, user_a, "json")
    strip = lambda d: {k: v for k, v in json.loads(d).items() if k not in ("report_id", "exported_at")}  # noqa: E731
    assert strip(again) == strip(data)  # same state -> same export, apart from id and time


# --- CSV ZIP ---------------------------------------------------------------------------------------


def test_csv_package(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, populated: SimpleNamespace) -> None:
    _, data = generate(client, inv, user_a, "csv")
    export = json.loads(generate(client, inv, user_a, "json")[1])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        assert names == ["inputs.csv", "sources.csv", "profiles.csv", "images.csv", "faces.csv", "similarity_results.csv",
                         "evidence.csv", "correlations.csv", "timeline.csv", "graph_nodes.csv", "graph_edges.csv", "README.txt"]  # fmt: skip
        assert all(not n.startswith(("/", "..")) and "/" not in n for n in names)
        tables = {n: list(csv.DictReader(io.StringIO(archive.read(n).decode("utf-8")))) for n in names if n.endswith(".csv")}
    assert len(tables["evidence.csv"]) == len(export["evidence"])
    assert len(tables["correlations.csv"]) == len(export["correlations"])
    assert len(tables["timeline.csv"]) == len(export["timeline_events"])
    assert len(tables["graph_nodes.csv"]) == export["graph_summary"]["node_count"]
    assert list(tables["similarity_results.csv"][0]) == ["similarity_result_id", "query_face_id", "matched_face_id", "score", "distance", "model", "created_at"]
    assert tables["similarity_results.csv"][0]["score"] == "0.73"
    assert [int(r["evidence_id"]) for r in tables["evidence.csv"]] == sorted(int(r["evidence_id"]) for r in tables["evidence.csv"])
    profile = tables["profiles.csv"][0]
    assert profile["location"] == ""  # empty, never "None"
    assert all("None" not in row.values() for rows in tables.values() for row in rows)
    assert all(row["notice"] == "Potential correlation · Requires human verification" for row in tables["correlations.csv"])


def test_csv_neutralizes_formula_text(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders, github: Source) -> None:
    add_profile(db, inv.id, github, "github", "eve", "https://github.com/eve", display_name="=1+1")
    _, data = generate(client, inv, user_a, "csv")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        row = next(csv.DictReader(io.StringIO(archive.read("profiles.csv").decode())))
    assert row["display_name"] == "'=1+1"
    assert json.loads(generate(client, inv, user_a, "json")[1])["profiles"][0]["display_name"] == "=1+1"  # JSON keeps the stored value


# --- XLSX -------------------------------------------------------------------------------------------


def test_xlsx_workbook(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, populated: SimpleNamespace) -> None:
    meta, data = generate(client, inv, user_a, "xlsx")
    assert meta["mime_type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    export = json.loads(generate(client, inv, user_a, "json")[1])
    book = load_workbook(io.BytesIO(data))
    assert book.sheetnames == ["Summary", "Inputs", "Sources", "Profiles", "Images", "Faces", "Similarity", "Evidence",
                               "Correlations", "Timeline", "Graph Nodes", "Graph Edges"]  # fmt: skip
    summary = {row[0]: row[1] for row in book["Summary"].iter_rows(values_only=True) if row[0]}
    assert summary["Correlations"] == len(export["correlations"]) and summary["Graph nodes"] == export["graph_summary"]["node_count"]
    assert book["Correlations"].max_row - 1 == len(export["correlations"])
    assert book["Evidence"].max_row - 1 == len(export["evidence"])
    assert book["Timeline"].max_row - 1 == len(export["timeline_events"])
    assert book["Evidence"].freeze_panes == "A2" and book["Evidence"].auto_filter.ref
    assert [c.value for c in book["Similarity"][1]][:4] == ["similarity_result_id", "query_face_id", "matched_face_id", "score"]
    for sheet in book.worksheets:  # no formulas anywhere: formula-looking text is stored as text
        assert all(cell.data_type != "f" for row in sheet.iter_rows() for cell in row), sheet.title
    assert not book._external_links


# --- PDF --------------------------------------------------------------------------------------------


def test_pdf_report_contents(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, populated: SimpleNamespace) -> None:
    meta, data = generate(client, inv, user_a, "pdf")
    assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF") and meta["mime_type"] == "application/pdf"
    assert meta["file_size"] == len(data)
    assert len(re.findall(rb"/Type /Page\b", data)) >= 5
    assert b"/Subtype /Image" in data  # the stored image produced a preview
    text = pdf_text(data)
    for heading in ("Investigation Report", "1. Investigation Overview", "2. Investigation Inputs", "3. Sources", "4. Discovered Profiles",
                    "5. Images and Faces", "6. Similarity Results", "7. Evidence", "8. Potential Correlations", "9. Timeline",
                    "10. Investigation Graph Summary", "11. Methodology and Report Information"):  # fmt: skip
        assert heading in text, heading
    assert "Requires human verification" in text and "not identity probabilities" in text
    assert "Image preview unavailable." in text  # the image whose file is missing
    assert "0.7300" in text  # the stored similarity score
    assert not identity_claims(text)
    assert "x/gone.jpg" not in text and "images/inv-" not in text


def test_empty_investigation_reports(client: TestClient, db: Session, inv: SimpleNamespace, user_a: AuthHeaders) -> None:
    add_input(db, inv.id, "solo")
    _, pdf = generate(client, inv, user_a, "pdf")
    text = pdf_text(pdf)
    for empty in ("No profiles have been discovered.", "No images have been uploaded.", "No evidence has been created.",
                  "No correlations have been generated.", "No similarity results have been stored."):  # fmt: skip
        assert empty in text, empty
    export = json.loads(generate(client, inv, user_a, "json")[1])
    assert (len(export["inputs"]), export["profiles"], export["evidence"]) == (1, [], [])
    for fmt in ("xlsx", "csv"):
        generate(client, inv, user_a, fmt)


def test_all_formats_agree(client: TestClient, inv: SimpleNamespace, user_a: AuthHeaders, populated: SimpleNamespace) -> None:
    export = json.loads(generate(client, inv, user_a, "json")[1])
    book = load_workbook(io.BytesIO(generate(client, inv, user_a, "xlsx")[1]))
    with zipfile.ZipFile(io.BytesIO(generate(client, inv, user_a, "csv")[1])) as archive:
        csv_profiles = list(csv.DictReader(io.StringIO(archive.read("profiles.csv").decode())))
    pdf = pdf_text(generate(client, inv, user_a, "pdf")[1])
    assert len(csv_profiles) == book["Profiles"].max_row - 1 == len(export["profiles"]) == export["counts"]["profiles"]
    assert f"{export['counts']['correlations']} stored correlation(s)" in pdf
    assert f"graph has {export['graph_summary']['node_count']} node(s)" in pdf
