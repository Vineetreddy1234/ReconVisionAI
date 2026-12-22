"""Read k6's --summary-export JSON and report RPS and response times (Markdown, Excel, job summary).

    python parse_k6_summary.py summary.json [--xlsx out.xlsx] [--md out.md]

k6 has written this file in two shapes over its versions: metric values nested under "values" or placed
directly on the metric, and rates as "rate" or "value". get_metric_value() accepts both, and a missing
metric (e.g. no requests at all) gives None instead of crashing the report step.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def get_metric_value(metric: dict | None, key: str) -> float | None:
    """`key` from a k6 metric, whether nested (metric["values"][key]) or flat (metric[key])."""
    if not isinstance(metric, dict):
        return None
    for source in (metric.get("values"), metric):
        if isinstance(source, dict) and isinstance(source.get(key), (int, float)):
            return float(source[key])
    return None


def first(metric: dict | None, *keys: str) -> float | None:
    for key in keys:
        value = get_metric_value(metric, key)
        if value is not None:
            return value
    return None


def extract(summary: dict) -> dict:
    metrics = summary.get("metrics", {})
    duration = metrics.get("http_req_duration")
    failed = metrics.get("http_req_failed")
    checks = metrics.get("checks")
    requests = metrics.get("http_reqs")
    passes, fails = first(checks, "passes"), first(checks, "fails")
    check_rate = first(checks, "rate", "value")
    if check_rate is None and passes is not None and fails is not None and passes + fails:
        check_rate = passes / (passes + fails)
    return {
        "rps": first(requests, "rate"),
        "requests": first(requests, "count"),
        "avg": first(duration, "avg"),
        "min": first(duration, "min"),
        "max": first(duration, "max"),
        "median": first(duration, "med"),
        "p90": first(duration, "p(90)"),
        "p95": first(duration, "p(95)"),
        "p99": first(duration, "p(99)"),
        "error_rate": first(failed, "rate", "value"),
        "check_rate": check_rate,
        "vus_max": first(metrics.get("vus_max"), "max", "value"),
        "iterations": first(metrics.get("iterations"), "count"),
    }


def fmt(value: float | None, unit: str = "", digits: int = 0) -> str:
    if value is None:
        return "n/a"
    if unit == "%":
        return f"{value:.2%}"
    return f"{value:,.{digits}f}{(' ' + unit) if unit else ''}"


def thresholds(summary: dict) -> list[tuple[str, str, bool]]:
    """(metric, threshold, passed) for every threshold k6 evaluated; both export shapes are handled."""
    rows = []
    for name, metric in summary.get("metrics", {}).items():
        for expression, result in (metric.get("thresholds") or {}).items():
            ok = (result.get("ok") is not False) if isinstance(result, dict) else (result is False)  # flat shape: True means "crossed"
            rows.append((name, expression, ok))
    return rows


def markdown(stats: dict, checks: list[tuple[str, str, bool]]) -> str:
    verdict = "PASSED" if all(ok for *_, ok in checks) else "FAILED"
    lines = [
        f"## k6 load test ({fmt(stats['vus_max'])} virtual users): {verdict}", "",
        "| Metric | Result |", "|---|---|",
        f"| Requests per second (RPS) | {fmt(stats['rps'], 'req/s', 1)} |",
        f"| Total requests | {fmt(stats['requests'])} |",
        f"| Failed requests | {fmt(stats['error_rate'], '%')} |",
        f"| Average response | {fmt(stats['avg'], 'ms')} |",
        f"| Min response (fastest) | {fmt(stats['min'], 'ms')} |",
        f"| Max response (slowest) | {fmt(stats['max'], 'ms')} |",
        f"| Median / p90 / p95 / p99 | {fmt(stats['median'], 'ms')} / {fmt(stats['p90'], 'ms')} / {fmt(stats['p95'], 'ms')} / {fmt(stats['p99'], 'ms')} |",
        f"| Checks passed | {fmt(stats['check_rate'], '%')} |", "",
        "| Threshold | Result |", "|---|---|",
        *[f"| `{name}: {expression}` | {'PASS' if ok else 'FAIL'} |" for name, expression, ok in checks], "",
    ]  # fmt: skip
    return "\n".join(lines)


def write_xlsx(path: Path, stats: dict, checks: list[tuple[str, str, bool]]) -> None:
    from openpyxl import Workbook  # noqa: PLC0415
    from openpyxl.styles import Font, PatternFill  # noqa: PLC0415

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "k6 Summary"
    sheet["A1"] = "ReconVision AI - k6 load test"
    sheet["A1"].font = Font(bold=True, size=16)
    rows = [("Requests per second (RPS)", stats["rps"], "req/s"), ("Total requests", stats["requests"], ""),
            ("Failed requests", stats["error_rate"], "%"), ("Average response", stats["avg"], "ms"),
            ("Min response (fastest)", stats["min"], "ms"), ("Max response (slowest)", stats["max"], "ms"),
            ("Median", stats["median"], "ms"), ("p90", stats["p90"], "ms"), ("p95", stats["p95"], "ms"), ("p99", stats["p99"], "ms"),
            ("Checks passed", stats["check_rate"], "%"), ("Max virtual users", stats["vus_max"], ""), ("Iterations", stats["iterations"], "")]  # fmt: skip
    header = PatternFill("solid", fgColor="1F2937")
    for column, text in enumerate(["Metric", "Value", "Unit"], start=1):
        cell = sheet.cell(3, column, text)
        cell.fill, cell.font = header, Font(bold=True, color="FFFFFF")
    for row, (label, value, unit) in enumerate(rows, start=4):
        sheet.cell(row, 1, label)
        cell = sheet.cell(row, 2, value)
        cell.number_format = "0.00%" if unit == "%" else "#,##0.0"
        sheet.cell(row, 3, "" if unit == "%" else unit)
    row = len(rows) + 5
    for column, text in enumerate(["Metric", "Threshold", "Result"], start=1):
        cell = sheet.cell(row, column, text)
        cell.fill, cell.font = header, Font(bold=True, color="FFFFFF")
    for name, expression, ok in checks:
        row += 1
        sheet.cell(row, 1, name)
        sheet.cell(row, 2, expression)
        result = sheet.cell(row, 3, "PASS" if ok else "FAIL")
        result.fill = PatternFill("solid", fgColor="C6EFCE" if ok else "FFC7CE")
    for column, width in zip("ABC", (30, 22, 12), strict=True):
        sheet.column_dimensions[column].width = width
    workbook.save(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarise a k6 --summary-export file")
    parser.add_argument("summary", type=Path)
    parser.add_argument("--xlsx", type=Path)
    parser.add_argument("--md", type=Path)
    args = parser.parse_args()
    try:
        summary = json.loads(args.summary.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"Could not read {args.summary}: {error}")
        return 1
    stats = extract(summary)
    checks = thresholds(summary)
    text = markdown(stats, checks)
    print(text)
    if args.md:
        args.md.write_text(text, encoding="utf-8")
    if args.xlsx:
        write_xlsx(args.xlsx, stats, checks)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
