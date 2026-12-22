"""The human-readable PDF report (ReportLab), rendered from a report snapshot.

Every value from the database is escaped before ReportLab's mini-markup sees it. Long text is
truncated for layout and the appendix says so; the JSON export keeps every value. Image previews are
derived in memory from the stored file (EXIF orientation applied, metadata dropped, stored face boxes
drawn); the stored file is never modified, and a missing or unreadable file just shows a notice.
"""

import io
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from PIL import ImageDraw, ImageOps
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.report_data_service import SIMILARITY_NOTE, VERIFICATION_NOTICE

ImageLoader = Callable[[int], bytes | None]  # image id -> stored bytes, or None if unavailable

TEXT_LIMIT = 280  # characters per table cell before truncation (full value in the JSON export)
PREVIEW_LIMIT = 24  # image previews in the PDF; every image is still listed in the tables
PREVIEW_PX = 360

_styles = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontSize=9, leading=12)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.5, leading=9.5)
CELL_HEAD = ParagraphStyle("cellhead", parent=SMALL, fontName="Helvetica-Bold", textColor=colors.white)
H1 = ParagraphStyle("h1", parent=_styles["Heading1"], fontSize=15, spaceAfter=6, textColor=colors.HexColor("#18181b"))
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], fontSize=11, spaceBefore=6, spaceAfter=4)
NOTICE = ParagraphStyle("notice", parent=BODY, backColor=colors.HexColor("#fef3c7"), borderPadding=6, borderColor=colors.HexColor("#f59e0b"), borderWidth=0.5)
TAG = ParagraphStyle("tag", parent=SMALL, textColor=colors.HexColor("#92400e"), fontName="Helvetica-Oblique")
COVER_TITLE = ParagraphStyle("cover", parent=_styles["Title"], fontSize=28, leading=34, alignment=TA_CENTER)
COVER_SUB = ParagraphStyle("coversub", parent=BODY, fontSize=12, leading=16, alignment=TA_CENTER)

PAGE_WIDTH = A4[0] - 30 * mm


class _Text:
    """Escapes and (if needed) truncates database text; counts truncations for the appendix."""

    def __init__(self) -> None:
        self.truncated = 0

    def __call__(self, value: Any, limit: int = TEXT_LIMIT) -> str:
        if value is None or value == "":
            return "—"
        text = str(value)
        if len(text) > limit:
            self.truncated += 1
            text = text[: limit - 1] + "…"
        # Escaped for ReportLab's markup; long unbroken URLs/hashes get break opportunities.
        return escape(text).replace("/", "/​").replace("_", "_​")


def _when(value: str | None) -> str:
    if not value:
        return "—"
    return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")


def _table(headers: list[str], rows: list[list[str]], widths: list[float]) -> Table:
    """A page-spanning table (header repeated on each page); cells are pre-escaped markup strings."""
    data = [[Paragraph(h, CELL_HEAD) for h in headers]] + [[Paragraph(c, SMALL) for c in row] for row in rows]
    table = Table(data, colWidths=[w * PAGE_WIDTH for w in widths], repeatRows=1, splitByRow=True)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#27272a")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f5")]),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d4d4d8")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


def _section(story: list[Any], title: str, rows_present: bool, empty: str, *content: Any) -> None:
    story.append(Paragraph(escape(title), H1))
    story.extend(content if rows_present else [Paragraph(escape(empty), BODY)])
    story.append(Spacer(1, 6 * mm))


def _preview(data: bytes, faces: list[dict[str, Any]]) -> Image | None:
    try:
        with PILImage.open(io.BytesIO(data)) as source:
            picture = ImageOps.exif_transpose(source).convert("RGB")  # same orientation as the stored face boxes
    except Exception:  # noqa: BLE001 - any unreadable/corrupt file: no preview, never a failed report
        return None
    draw = ImageDraw.Draw(picture)
    line = max(2, picture.width // 200)
    for face in faces:
        box = (face["x"], face["y"], face["x"] + face["width"], face["y"] + face["height"])
        draw.rectangle(box, outline=(245, 158, 11), width=line)
    picture.thumbnail((PREVIEW_PX, PREVIEW_PX))
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")  # re-encoded: no EXIF/GPS or other metadata carried over
    buffer.seek(0)
    scale = min(55 * mm / picture.width, 45 * mm / picture.height)
    return Image(buffer, width=picture.width * scale, height=picture.height * scale)


def render_pdf(snapshot: dict[str, Any], load_image: ImageLoader) -> bytes:
    text = _Text()
    inv, counts = snapshot["investigation"], snapshot["counts"]
    faces_by_image: dict[int, list[dict[str, Any]]] = {}
    for face in snapshot["faces"]:
        faces_by_image.setdefault(face["image_id"], []).append(face)
    face_label = {f["id"]: f"Face {f['face_number']} · {f['image_file_name']}" for f in snapshot["faces"]}
    story: list[Any] = []

    # Cover
    story += [
        Spacer(1, 45 * mm), Paragraph("ReconVision AI", COVER_SUB), Spacer(1, 4 * mm),
        Paragraph("Investigation Report", COVER_TITLE), Spacer(1, 6 * mm),
        Paragraph(text(inv["name"], 200), COVER_SUB), Spacer(1, 14 * mm),
        Paragraph(f"Generated: {_when(snapshot['exported_at'])}", COVER_SUB),
        Paragraph(f"Report ID: {snapshot['report_id']} · Investigation ID: {inv['id']}", COVER_SUB),
        Spacer(1, 20 * mm), Paragraph(f"<b>Methodology.</b> {escape(snapshot['notice'])}", NOTICE), PageBreak(),
    ]  # fmt: skip

    # 1. Overview
    summary = (
        f"The investigation contains {counts['username_inputs']} username input(s), {counts['profiles']} discovered profile(s), "
        f"{counts['images']} image(s) with {counts['faces']} detected face(s), {counts['similarity_results']} visual similarity "
        f"result(s), {counts['evidence']} evidence item(s) and {counts['correlations']} stored correlation(s). "
        "The correlations and similarity results are investigative leads requiring human verification."
    )
    overview = [
        ["Investigation", text(inv["name"])], ["Status", inv["status"].title()], ["Created", _when(inv["created_at"])],
        ["Last updated", _when(inv["updated_at"])], ["Description", text(inv["description"])],
        ["Username inputs", str(counts["username_inputs"])], ["Profiles discovered", str(counts["profiles"])],
        ["Images", str(counts["images"])], ["Faces", str(counts["faces"])], ["Similarity results", str(counts["similarity_results"])],
        ["Evidence items", str(counts["evidence"])], ["Correlations", str(counts["correlations"])], ["Timeline events", str(counts["timeline_events"])],
    ]  # fmt: skip
    _section(story, "1. Investigation Overview", True, "", Paragraph(escape(summary), BODY), Spacer(1, 3 * mm),
             _table(["Field", "Value"], overview, [0.3, 0.7]))  # fmt: skip

    # 2. Inputs
    _section(story, "2. Investigation Inputs", bool(snapshot["inputs"]), "No inputs have been added.",
             _table(["Value", "Input type", "Status", "Created", "Processed"],
                    [[text(i["value"]), i["input_type"].title(), i["status"].title(), _when(i["created_at"]), _when(i["processed_at"])] for i in snapshot["inputs"]],
                    [0.3, 0.14, 0.12, 0.22, 0.22]))  # fmt: skip

    # 3. Sources (only those this investigation's profiles came from)
    per_source = Counter(p["source_id"] for p in snapshot["profiles"])
    _section(story, "3. Sources", bool(snapshot["sources"]), "No sources are referenced: no profiles have been discovered.",
             Paragraph("Sources that returned at least one stored profile for this investigation.", SMALL), Spacer(1, 2 * mm),
             _table(["Source", "Type", "Base URL", "Profiles"],
                    [[text(s["name"]), s["source_type"].replace("_", " ").title(), text(s["base_url"]), str(per_source[s["id"]])] for s in snapshot["sources"]],
                    [0.25, 0.2, 0.4, 0.15]))  # fmt: skip

    # 4. Profiles
    _section(story, "4. Discovered Profiles", bool(snapshot["profiles"]), "No profiles have been discovered.",
             Paragraph("Potential public profiles returned by OSINT connectors for the searched usernames. A username match is not an identity.", SMALL),
             Spacer(1, 2 * mm),
             _table(["Platform", "Username", "Display name", "Profile URL", "Discovered"],
                    [[text(p["platform"]), text(p["username"]), text(p["display_name"]), text(p["profile_url"]), _when(p["discovered_at"])] for p in snapshot["profiles"]],
                    [0.14, 0.17, 0.17, 0.34, 0.18]))  # fmt: skip

    # 5. Images and faces
    images = snapshot["images"]
    image_content: list[Any] = [
        _table(["File", "SHA-256", "Status", "Created", "Faces"],
               [[text(i["file_name"]), text(i["sha256"]), i["status"].title(), _when(i["created_at"]), str(i["face_count"])] for i in images],
               [0.22, 0.42, 0.1, 0.18, 0.08]),
        Spacer(1, 4 * mm),
    ]  # fmt: skip
    if images:
        cells = []
        for image in images[:PREVIEW_LIMIT]:
            data = load_image(image["id"])
            preview = _preview(data, faces_by_image.get(image["id"], [])) if data else None
            caption = Paragraph(f"{text(image['file_name'], 60)}<br/>{image['face_count']} face(s)", SMALL)
            cells.append([preview or Paragraph("Image preview unavailable.", SMALL), caption])
        grid = [cells[i : i + 3] for i in range(0, len(cells), 3)]
        grid[-1] += [["", ""]] * (3 - len(grid[-1]))
        rows = [[Table([[c[0]], [c[1]]]) for c in row] for row in grid]
        image_content += [Paragraph("Image previews (derived renderings; stored face boxes outlined)", H2), Table(rows, colWidths=[PAGE_WIDTH / 3] * 3)]
        if len(images) > PREVIEW_LIMIT:
            image_content.append(Paragraph(f"Previews are shown for the first {PREVIEW_LIMIT} of {len(images)} images; every image is listed above.", SMALL))
    if snapshot["faces"]:
        image_content += [
            Paragraph("Detected faces", H2),
            Paragraph("A detected face is an image region, not an identification. Quality is a technical image-quality value.", SMALL),
            _table(["Face", "Image", "Detection quality", "Bounding box (px)"],
                   [[str(f["face_number"]), text(f["image_file_name"]), f"{f['quality_score']:.2f}" if f["quality_score"] is not None else "—",
                     f"x {f['x']}, y {f['y']}, {f['width']} x {f['height']}"] for f in snapshot["faces"]],
                   [0.12, 0.38, 0.2, 0.3]),
        ]  # fmt: skip
    _section(story, "5. Images and Faces", bool(images), "No images have been uploaded.", *image_content)

    # 6. Similarity
    _section(story, "6. Similarity Results", bool(snapshot["similarity_results"]), "No similarity results have been stored.",
             Paragraph(escape(SIMILARITY_NOTE), NOTICE), Spacer(1, 3 * mm),
             _table(["Query face", "Matched face", "Similarity score", "Model", "Created"],
                    [[text(face_label.get(r["query_face_id"], r["query_face_id"])), text(face_label.get(r["matched_face_id"], r["matched_face_id"])),
                      f"{r['score']:.4f}", text(r["model"]), _when(r["created_at"])] for r in snapshot["similarity_results"]],
                    [0.27, 0.27, 0.14, 0.14, 0.18]))  # fmt: skip

    # 7. Evidence
    _section(story, "7. Evidence", bool(snapshot["evidence"]), "No evidence has been created.",
             Paragraph("System-generated evidence referencing stored records, with provenance. Review status is the investigator's; "
                       "Accepted means useful for this investigation, not an identity finding.", SMALL), Spacer(1, 2 * mm),
             _table(["Type", "Description", "Status", "Source", "URL", "Observed", "Related record"],
                    [[e["evidence_type"].replace("_", " ").title(), f"<b>{text(e['title'], 120)}</b><br/>{text(e['description'])}",
                      e["status"].title(), text(e["source"]), text(e["url"]), _when(e["observed_at"]),
                      f"{e['entity_type'].replace('_', ' ').title()} #{e['entity_id']}"] for e in snapshot["evidence"]],
                    [0.11, 0.3, 0.09, 0.1, 0.17, 0.12, 0.11]))  # fmt: skip

    # 8. Correlations
    _section(story, "8. Potential Correlations", bool(snapshot["correlations"]), "No correlations have been generated.",
             Paragraph(f"<b>{escape(VERIFICATION_NOTICE)}.</b> Each row is a deterministic, explainable relationship between two "
                       "evidence items. Strength is the strength of the observed relationship, not a probability.", NOTICE),
             Spacer(1, 3 * mm),
             _table(["Type", "Record A", "Record B", "Strength", "Status", "Explanation"],
                    [[c["correlation_type"].replace("_", " ").title(), text(c["record_a"], 100), text(c["record_b"], 100),
                      f"{c['strength']:.2f}{' (weak)' if c['weak'] else ''}", c["status"].title(),
                      f"{text(c['explanation'])}<br/><font color='#92400e'><i>{escape(VERIFICATION_NOTICE)}</i></font>"] for c in snapshot["correlations"]],
                    [0.12, 0.17, 0.17, 0.09, 0.1, 0.35]))  # fmt: skip

    # 9. Timeline (oldest first: the order the investigation unfolded)
    _section(story, "9. Timeline", bool(snapshot["timeline_events"]), "No timeline events have been recorded.",
             Paragraph("Chronological, oldest first. Each event is derived from a stored record and its own timestamp.", SMALL), Spacer(1, 2 * mm),
             _table(["Date/time", "Event", "Description", "Related entity"],
                    [[_when(t["occurred_at"]), text(t["title"]), text(t["description"]),
                      f"{t['entity_type'].replace('_', ' ').title()} #{t['entity_id']}" if t["entity_type"] else "Investigation"] for t in snapshot["timeline_events"]],
                    [0.17, 0.18, 0.47, 0.18]))  # fmt: skip

    # 10. Graph summary
    graph = snapshot["graph_summary"]
    _section(story, "10. Investigation Graph Summary", True, "",
             Paragraph(f"The investigation graph has {graph['node_count']} node(s) (stored records) and {graph['edge_count']} "
                       "relationship(s) (stored links and Phase 8 correlations). Nothing in the graph is inferred.", BODY), Spacer(1, 2 * mm),
             KeepTogether([_table(["Node type", "Count"], [[k.title(), str(v)] for k, v in graph["nodes_by_type"].items()] or [["—", "0"]], [0.5, 0.5])]),
             Spacer(1, 2 * mm),
             KeepTogether([_table(["Relationship type", "Count"], [[k.replace("_", " "), str(v)] for k, v in graph["edges_by_type"].items()] or [["—", "0"]], [0.5, 0.5])]))  # fmt: skip

    # 11. Methodology / appendix
    appendix = [
        ["Report generated", _when(snapshot["exported_at"])], ["Report ID", str(snapshot["report_id"])],
        ["Investigation ID", str(inv["id"])], ["Report format", f"{escape(snapshot['format'])} {snapshot['version']}"],
        ["Sections", "Overview, inputs, sources, profiles, images and faces, similarity, evidence, correlations, timeline, graph summary"],
        ["Ordering", "Records by id; timeline oldest first"],
    ]
    notes = [Paragraph(escape(snapshot["notice"]), BODY), Spacer(1, 2 * mm), Paragraph(escape(SIMILARITY_NOTE), BODY)]
    if text.truncated:
        notes += [Spacer(1, 2 * mm), Paragraph(f"{text.truncated} long value(s) were truncated for report layout; complete values are available in the JSON export.", BODY)]
    _section(story, "11. Methodology and Report Information", True, "", _table(["Field", "Value"], appendix, [0.3, 0.7]), Spacer(1, 4 * mm), *notes)

    buffer = io.BytesIO()

    def frame(canvas, document) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#71717a"))
        canvas.drawString(15 * mm, 10 * mm, "ReconVision AI · Investigation Report · leads require human verification")
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {document.page}")
        if document.page > 1:
            canvas.drawString(15 * mm, A4[1] - 10 * mm, f"Investigation {inv['id']}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Investigation Report: {inv['name'][:80]}", author="ReconVision AI", subject="Investigation report", creator="ReconVision AI",
    )  # fmt: skip
    document.build(story, onFirstPage=frame, onLaterPages=frame)
    return buffer.getvalue()
