"""JSON, CSV (ZIP) and XLSX renderings of a report snapshot. Pure functions: snapshot in, bytes out.

JSON is the lossless structured export. CSV and XLSX are tabular extracts that share one column
definition per table. Text that a spreadsheet would run as a formula (=, +, -, @, tab or CR first) is
prefixed with "'" in CSV and stored as plain text in XLSX. JSON keeps the original value.
"""

import csv
import io
import json
import zipfile
from collections.abc import Callable
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

Row = dict[str, Any]
Column = tuple[str, Callable[[Row], Any]]


def _get(key: str) -> Callable[[Row], Any]:
    return lambda row: row.get(key)


def _detail(key: str) -> Callable[[Row], Any]:
    return lambda row: (row.get("details") or {}).get(key)


def _cols(*names: str) -> list[Column]:
    return [(name, _get(name)) for name in names]


# One definition per table: (sheet/CSV name, snapshot key, columns). Column order is the file order.
TABLES: list[tuple[str, str, list[Column]]] = [
    ("inputs", "inputs", _cols("id", "input_type", "value", "status", "image_id", "created_at", "processed_at")),
    ("sources", "sources", _cols("id", "name", "source_type", "base_url")),
    ("profiles", "profiles", [
        ("profile_id", _get("id")), *_cols("source", "connector", "platform", "username", "display_name", "profile_url"),
        ("website_url", lambda r: r["public_metadata"].get("website_url")), ("location", lambda r: r["public_metadata"].get("location")),
        *_cols("searched_username", "input_id", "discovered_at", "last_seen_at"),
    ]),
    ("images", "images", [("image_id", _get("id")), *_cols("file_name", "sha256", "mime_type", "status", "width", "height", "file_size", "face_count", "source_type", "processing_error", "processed_at", "created_at")]),
    ("faces", "faces", [("face_id", _get("id")), *_cols("image_id", "image_file_name", "face_number", "x", "y", "width", "height", "quality_score", "created_at")]),
    ("similarity_results", "similarity_results", [("similarity_result_id", _get("id")), *_cols("query_face_id", "matched_face_id", "score", "distance", "model", "created_at")]),
    ("evidence", "evidence", [
        ("evidence_id", _get("id")), *_cols("evidence_type", "status", "title", "description", "source", "url", "observed_at", "entity_type", "entity_id"),
        ("image_sha256", _get("sha256")), ("platform", _detail("platform")), ("face_number", lambda r: (r["details"].get("face_index") + 1) if isinstance(r["details"].get("face_index"), int) else None),
        ("similarity_score", _detail("similarity_score")), ("model", _detail("model")), *_cols("reviewed_at", "created_at", "updated_at"),
    ]),
    ("correlations", "correlations", [
        ("correlation_id", _get("id")), *_cols("correlation_type", "record_a_type", "record_a_id", "record_a", "record_b_type", "record_b_id", "record_b",
                                             "strength", "weak", "directed", "status", "explanation", "notice", "reviewed_at", "created_at", "updated_at"),
    ]),
    ("timeline", "timeline_events", [("event_id", _get("id")), *_cols("event_type", "title", "description", "occurred_at", "entity_type", "entity_id", "created_at")]),
]  # fmt: skip
GRAPH_NODE_COLUMNS = _cols("id", "node_type", "label")
GRAPH_EDGE_COLUMNS = _cols("id", "source", "target", "edge_type", "label", "strength", "review_status")

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def render_json(snapshot: dict[str, Any]) -> bytes:
    return json.dumps(snapshot, indent=2, ensure_ascii=False).encode("utf-8")


def _csv(rows: list[Row], columns: list[Column]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([name for name, _ in columns])
    for row in rows:
        writer.writerow([_csv_value(get(row)) for _, get in columns])
    return buffer.getvalue().encode("utf-8")


def render_csv_zip(snapshot: dict[str, Any]) -> bytes:
    """A ZIP of UTF-8 CSV files. Archive member names are fixed constants, never derived from data."""
    files = [(f"{name}.csv", _csv(snapshot[key], columns)) for name, key, columns in TABLES]
    files.append(("graph_nodes.csv", _csv(snapshot["graph"]["nodes"], GRAPH_NODE_COLUMNS)))
    files.append(("graph_edges.csv", _csv(snapshot["graph"]["edges"], GRAPH_EDGE_COLUMNS)))
    files.append(("README.txt", _readme(snapshot).encode("utf-8")))
    stamp = _parse(snapshot["exported_at"])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files:
            info = zipfile.ZipInfo(name, date_time=stamp.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    return buffer.getvalue()


def _readme(snapshot: dict[str, Any]) -> str:
    inv = snapshot["investigation"]
    return (
        f"ReconVision AI export ({snapshot['format']} {snapshot['version']})\n"
        f"Investigation: {inv['name']} (id {inv['id']})\nExported: {snapshot['exported_at']}\n\n"
        f"{snapshot['notice']}\n{snapshot['similarity_note']}\n\n"
        "Rows are ordered by id; timeline.csv is oldest first. Empty cells mean no value was stored.\n"
        "Text starting with = + - @ is prefixed with ' so spreadsheets do not run it. The JSON export keeps every value as stored.\n"
    )


def _parse(value: str | None) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None) if value else datetime(1980, 1, 1)


HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="27272A")


def _cell_value(name: str, value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)  # control characters are not allowed in XLSX cells
    if isinstance(value, str) and (name.endswith("_at") or name == "exported_at") and value[:4].isdigit() and "T" in value:
        return _parse(value)  # a real date cell (UTC, shown without zone)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _sheet(workbook: Workbook, title: str, rows: list[Row], columns: list[Column]) -> None:
    sheet = workbook.create_sheet(title[:31])
    sheet.append([name for name, _ in columns])
    for cell in sheet[1]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
    widths = [len(name) for name, _ in columns]
    for row in rows:
        values = [_cell_value(name, get(row)) for name, get in columns]
        sheet.append(values)
        for index, value in enumerate(values):
            if value is not None:
                widths[index] = max(widths[index], min(len(str(value)), 60))
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, datetime):
                cell.number_format = "yyyy-mm-dd hh:mm:ss"
            elif cell.data_type == "f":  # text that looks like a formula is stored as text, never evaluated
                cell.data_type = "s"
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width + 2
    sheet.freeze_panes = "A2"
    if rows:
        sheet.auto_filter.ref = sheet.dimensions


def render_xlsx(snapshot: dict[str, Any]) -> bytes:
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    inv, counts = snapshot["investigation"], snapshot["counts"]
    lines: list[tuple[str, Any]] = [
        ("ReconVision AI investigation workbook", None),
        ("Investigation name", inv["name"]), ("Investigation id", inv["id"]), ("Status", inv["status"]),
        ("Created (UTC)", _parse(inv["created_at"])), ("Updated (UTC)", _parse(inv["updated_at"])),
        ("Exported (UTC)", _parse(snapshot["exported_at"])), ("Report id", snapshot["report_id"]),
        ("Export format", f"{snapshot['format']} {snapshot['version']}"), ("", None),
        ("Username inputs", counts["username_inputs"]), ("Sources", counts["sources"]), ("Profiles", counts["profiles"]),
        ("Images", counts["images"]), ("Faces", counts["faces"]), ("Similarity results", counts["similarity_results"]),
        ("Evidence", counts["evidence"]), ("Correlations", counts["correlations"]), ("Timeline events", counts["timeline_events"]),
        ("Graph nodes", counts["graph_nodes"]), ("Graph edges", counts["graph_edges"]), ("", None),
        ("Note", snapshot["notice"]), ("", snapshot["similarity_note"]),
    ]  # fmt: skip
    for label, value in lines:
        summary.append([label, _cell_value("", value)])
    summary["A1"].font = Font(bold=True, size=14)
    for row in summary.iter_rows(min_row=2):
        row[0].font = Font(bold=True)
        if isinstance(row[1].value, datetime):
            row[1].number_format = "yyyy-mm-dd hh:mm:ss"
        if row[1].data_type == "f":
            row[1].data_type = "s"
    summary.column_dimensions["A"].width = 26
    summary.column_dimensions["B"].width = 100
    for cell in ("B23", "B24"):
        summary[cell].alignment = Alignment(wrap_text=True, vertical="top")

    titles = {"inputs": "Inputs", "sources": "Sources", "profiles": "Profiles", "images": "Images", "faces": "Faces",
              "similarity_results": "Similarity", "evidence": "Evidence", "correlations": "Correlations", "timeline": "Timeline"}  # fmt: skip
    for name, key, columns in TABLES:
        _sheet(workbook, titles[name], snapshot[key], columns)
    _sheet(workbook, "Graph Nodes", snapshot["graph"]["nodes"], GRAPH_NODE_COLUMNS)
    _sheet(workbook, "Graph Edges", snapshot["graph"]["edges"], GRAPH_EDGE_COLUMNS)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
