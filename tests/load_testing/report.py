"""Excel workbook for a load-test run: Summary (with charts), Endpoints, Timeline, Errors and every request."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

if TYPE_CHECKING:
    from load_test import Sample

# Targets for a baseline test: typical requests stay fast, almost all are under a second, nothing fails.
TARGETS = (
    ("Average response time", "avg", 500, "ms", "≤ 500 ms"),
    ("95% of requests answered within (p95)", "p95", 1000, "ms", "≤ 1000 ms"),
    ("Error rate", "error_rate", 0.01, "%", "< 1%"),
)

HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF")
GOOD = PatternFill("solid", fgColor="C6EFCE")
BAD = PatternFill("solid", fgColor="FFC7CE")
NOTE = PatternFill("solid", fgColor="F3F4F6")
THIN = Side(style="thin", color="D1D5DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")


def _header(sheet: Worksheet, row: int, headers: list[str]) -> None:
    for column, text in enumerate(headers, start=1):
        cell = sheet.cell(row, column, text)
        cell.font, cell.fill, cell.border = HEADER_FONT, HEADER_FILL, BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _row(sheet: Worksheet, row: int, values: list, formats: dict[int, str] | None = None) -> None:
    for column, value in enumerate(values, start=1):
        cell = sheet.cell(row, column, value)
        cell.border, cell.alignment = BORDER, WRAP
        if formats and column in formats:
            cell.number_format = formats[column]


def _widths(sheet: Worksheet, widths: list[float]) -> None:
    for index, width in enumerate(widths):
        sheet.column_dimensions[chr(ord("A") + index)].width = width


def _passes(totals: dict) -> list[tuple[str, str, str, bool]]:
    results = []
    for label, key, limit, unit, target in TARGETS:
        actual = totals[key]
        ok = actual < limit if unit == "%" else actual <= limit
        shown = f"{actual:.2%}" if unit == "%" else f"{actual:.0f} ms"
        results.append((label, target, shown, ok))
    return results


def write_report(path: Path, *, config: dict, totals: dict, endpoints: dict[str, dict], samples: list[Sample],
                 users_by_second: list[tuple[int, int]], duration: int) -> Path:  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    timeline = workbook.create_sheet("Timeline")
    timeline_rows = _timeline(timeline, samples, users_by_second, duration)
    _summary(workbook.active, config, totals, timeline, timeline_rows)
    _endpoints(workbook.create_sheet("Endpoints", 1), endpoints)
    _errors(workbook.create_sheet("Errors"), samples)
    _requests(workbook.create_sheet("All requests"), samples)
    workbook.save(path)
    return path


def _summary(sheet: Worksheet, config: dict, totals: dict, timeline: Worksheet, timeline_rows: int) -> None:
    sheet.title = "Summary"
    checks = _passes(totals)
    passed = all(ok for *_, ok in checks)
    sheet["A1"] = "ReconVision AI - Baseline load test"
    sheet["A1"].font = Font(bold=True, size=16)
    sheet["A2"] = "PASSED: response times stayed within the targets" if passed else "FAILED: some targets were missed (see Pass criteria)"
    sheet["A2"].font = Font(bold=True, size=12, color="006100" if passed else "9C0006")

    row = 4
    sheet.cell(row, 1, "Test configuration").font = Font(bold=True, size=12)
    for key, value in config.items():
        row += 1
        sheet.cell(row, 1, key).font = Font(bold=True)
        sheet.cell(row, 2, value).alignment = WRAP

    row += 2
    sheet.cell(row, 1, "What you will see").font = Font(bold=True, size=12)
    row += 1
    _header(sheet, row, ["Metric", "Result", "What it means"])
    lines = [
        ("Requests per second (RPS)", f"{totals['rps']:.0f} req/sec",
         f"The API handled about {totals['rps']:.0f} requests every second, on average over the test."),
        ("Peak RPS", f"{totals['peak_rps']} req/sec", "The busiest single second of the test."),
        ("Total requests", f"{totals['requests']:,}", "Requests sent by all virtual users during the test."),
        ("Failed requests", f"{totals['failures']:,} ({totals['error_rate']:.2%})", "Errors, timeouts or refused requests."),
        ("Average response time", f"{totals['avg']:.0f} ms", "The typical wait for an answer."),
        ("Min response time", f"{totals['min']:.0f} ms", "Fastest response."),
        ("Max response time", f"{totals['max']:.0f} ms", "Slowest response (a one-off can be much higher than the rest)."),
        ("Median (p50)", f"{totals['median']:.0f} ms", "Half of all requests were faster than this."),
        ("p90", f"{totals['p90']:.0f} ms", "90% of requests were faster than this."),
        ("p95", f"{totals['p95']:.0f} ms", "95% of requests were faster than this: the usual 'worst normal' figure."),
        ("p99", f"{totals['p99']:.0f} ms", "99% of requests were faster than this."),
    ]  # fmt: skip
    for metric, value, meaning in lines:
        row += 1
        _row(sheet, row, [metric, value, meaning])
        sheet.cell(row, 1).font = Font(bold=True)
        sheet.cell(row, 2).font = Font(bold=True, size=12)
        sheet.cell(row, 2).alignment = Alignment(horizontal="center", vertical="top")

    row += 2
    sheet.cell(row, 1, "Pass criteria").font = Font(bold=True, size=12)
    row += 1
    _header(sheet, row, ["Criterion", "Target", "Actual", "Result"])
    for label, target, actual, ok in checks:
        row += 1
        _row(sheet, row, [label, target, actual, "PASS" if ok else "FAIL"])
        sheet.cell(row, 4).fill = GOOD if ok else BAD
        sheet.cell(row, 4).font = Font(bold=True, color="006100" if ok else "9C0006")

    row += 2
    note = sheet.cell(row, 1, "Note: run against a single development backend process with SQLite on this computer. A production "
                              "setup (several workers, PostgreSQL) handles more; compare runs on the same machine.")  # fmt: skip
    note.alignment, note.fill = WRAP, NOTE
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
    sheet.row_dimensions[row].height = 32

    # Charts from the Timeline sheet: throughput and response time, second by second.
    last = timeline_rows + 1
    rps = LineChart()
    rps.title, rps.y_axis.title, rps.x_axis.title = "Requests per second", "req/sec", "second"
    rps.add_data(Reference(timeline, min_col=4, min_row=1, max_row=last), titles_from_data=True)
    rps.add_data(Reference(timeline, min_col=2, min_row=1, max_row=last), titles_from_data=True)
    rps.set_categories(Reference(timeline, min_col=1, min_row=2, max_row=last))
    rps.height, rps.width = 7.5, 17
    sheet.add_chart(rps, "E4")

    latency = LineChart()
    latency.title, latency.y_axis.title, latency.x_axis.title = "Response time per second", "ms", "second"
    for column in (6, 9):  # average, p95
        latency.add_data(Reference(timeline, min_col=column, min_row=1, max_row=last), titles_from_data=True)
    latency.set_categories(Reference(timeline, min_col=1, min_row=2, max_row=last))
    latency.height, latency.width = 7.5, 17
    sheet.add_chart(latency, "E20")
    _widths(sheet, [34, 26, 62])


def _endpoints(sheet: Worksheet, endpoints: dict[str, dict]) -> None:
    headers = ["Endpoint", "Requests", "Failed", "Error rate", "RPS", "Avg (ms)", "Min (ms)", "Max (ms)",
               "Median (ms)", "p90 (ms)", "p95 (ms)", "p99 (ms)"]  # fmt: skip
    _header(sheet, 1, headers)
    ordered = sorted(endpoints.items(), key=lambda item: item[1]["avg"], reverse=True)
    for row, (name, s) in enumerate(ordered, start=2):
        _row(sheet, row, [name, s["requests"], s["failures"], s["error_rate"], round(s["rps"], 1), round(s["avg"]),
                          round(s["min"]), round(s["max"]), round(s["median"]), round(s["p90"]), round(s["p95"]),
                          round(s["p99"])], {4: "0.00%"})  # fmt: skip
        sheet.cell(row, 6).fill = GOOD if s["avg"] <= 500 else BAD
        sheet.cell(row, 11).fill = GOOD if s["p95"] <= 1000 else BAD
        if s["failures"]:
            sheet.cell(row, 3).fill = BAD
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:L{len(ordered) + 1}"
    _widths(sheet, [38, 10, 8, 10, 8, 9, 9, 9, 11, 9, 9, 9])

    chart = BarChart()
    chart.type, chart.title = "bar", "Response time by endpoint (slowest first)"
    chart.x_axis.title, chart.y_axis.title = "", "ms"
    chart.add_data(Reference(sheet, min_col=6, min_row=1, max_row=len(ordered) + 1), titles_from_data=True)
    chart.add_data(Reference(sheet, min_col=11, min_row=1, max_row=len(ordered) + 1), titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=len(ordered) + 1))
    chart.height, chart.width = max(8, 0.9 * len(ordered) + 3), 20
    sheet.add_chart(chart, f"A{len(ordered) + 4}")


def _timeline(sheet: Worksheet, samples: list[Sample], users_by_second: list[tuple[int, int]], duration: int) -> int:
    _header(sheet, 1, ["Second", "Active users", "Requests", "Requests/sec", "Failed", "Avg (ms)", "Min (ms)", "Max (ms)", "p95 (ms)"])
    buckets: list[list[Sample]] = [[] for _ in range(duration)]
    for sample in samples:
        buckets[min(int(sample.at), duration - 1)].append(sample)
    users = dict(users_by_second)
    for second, bucket in enumerate(buckets, start=1):
        times = sorted(s.ms for s in bucket)
        p95 = times[max(0, int(len(times) * 0.95 + 0.999) - 1)] if times else 0
        _row(sheet, second + 1, [second, users.get(second, 0), len(bucket), len(bucket), sum(not s.ok for s in bucket),
                                 round(sum(times) / len(times)) if times else 0, round(times[0]) if times else 0,
                                 round(times[-1]) if times else 0, round(p95)])  # fmt: skip
    sheet.freeze_panes = "A2"
    _widths(sheet, [8, 12, 10, 12, 8, 9, 9, 9, 9])
    return duration


def _errors(sheet: Worksheet, samples: list[Sample]) -> None:
    _header(sheet, 1, ["Endpoint", "Error", "Count"])
    counts = Counter((s.name, s.error) for s in samples if not s.ok)
    if not counts:
        cell = sheet.cell(2, 1, "No failed requests.")
        cell.font = Font(italic=True, color="006100")
    for row, ((name, error), count) in enumerate(counts.most_common(), start=2):
        _row(sheet, row, [name, error, count])
    _widths(sheet, [40, 30, 10])


def _requests(sheet: Worksheet, samples: list[Sample]) -> None:
    _header(sheet, 1, ["Time (s)", "Endpoint", "Response (ms)", "HTTP status", "Result"])
    for row, s in enumerate(samples[:200_000], start=2):
        sheet.cell(row, 1, round(s.at, 3))
        sheet.cell(row, 2, s.name)
        sheet.cell(row, 3, round(s.ms, 1))
        sheet.cell(row, 4, s.status)
        sheet.cell(row, 5, "OK" if s.ok else s.error)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:E{min(len(samples), 200_000) + 1}"
    _widths(sheet, [10, 40, 14, 12, 14])


# --- HTML ----------------------------------------------------------------------------------------------------


def _svg_line(values: list[float], colour: str, label: str, unit: str) -> str:
    """A small inline line chart (no external libraries, so the page works offline and when published)."""
    width, height, pad = 520, 180, 34
    top = max(values or [1]) or 1
    step = (width - 2 * pad) / max(len(values) - 1, 1)
    points = " ".join(f"{pad + i * step:.1f},{height - pad - (v / top) * (height - 2 * pad):.1f}" for i, v in enumerate(values))
    return (f'<figure><figcaption>{label}</figcaption><svg viewBox="0 0 {width} {height}" role="img" aria-label="{label}">'
            f'<line x1="{pad}" y1="{height - pad}" x2="{width - pad}" y2="{height - pad}" stroke="#3f3f46"/>'
            f'<text x="{pad}" y="{pad - 10}" fill="#a1a1aa" font-size="11">{top:.0f} {unit}</text>'
            f'<text x="{pad}" y="{height - 12}" fill="#a1a1aa" font-size="11">0 s</text>'
            f'<text x="{width - pad}" y="{height - 12}" fill="#a1a1aa" font-size="11" text-anchor="end">{len(values)} s</text>'
            f'<polyline fill="none" stroke="{colour}" stroke-width="2" points="{points}"/></svg></figure>')  # fmt: skip


def write_html(path: Path, *, config: dict, totals: dict, endpoints: dict[str, dict], samples: list[Sample], duration: int) -> Path:
    import html as h  # noqa: PLC0415

    from e2e_common.html_report import cards, page  # noqa: PLC0415

    buckets: list[list[float]] = [[] for _ in range(duration)]
    for s in samples:
        buckets[min(int(s.at), duration - 1)].append(s.ms)
    rps = [float(len(b)) for b in buckets]
    avg = [sum(b) / len(b) if b else 0.0 for b in buckets]
    checks = _passes(totals)
    passed = all(ok for *_, ok in checks)
    rows = "".join(
        f"<tr><td>{h.escape(name)}</td><td>{s['requests']}</td><td class='{'fail' if s['failures'] else ''}'>{s['failures']}</td>"
        f"<td>{s['rps']:.1f}</td><td class='{'pass' if s['avg'] <= 500 else 'fail'}'>{s['avg']:.0f}</td><td>{s['min']:.0f}</td>"
        f"<td>{s['max']:.0f}</td><td class='{'pass' if s['p95'] <= 1000 else 'fail'}'>{s['p95']:.0f}</td></tr>"
        for name, s in sorted(endpoints.items(), key=lambda item: item[1]["avg"], reverse=True)
    )
    criteria = "".join(f"<tr><td>{h.escape(label)}</td><td>{h.escape(target)}</td><td>{h.escape(actual)}</td>"
                       f"<td class='{'pass' if ok else 'fail'}'><b>{'PASS' if ok else 'FAIL'}</b></td></tr>" for label, target, actual, ok in checks)  # fmt: skip
    settings = "".join(f"<tr><td>{h.escape(str(k))}</td><td>{h.escape(str(v))}</td></tr>" for k, v in config.items())
    body = (
        "<h1>ReconVision AI - Baseline load test</h1>"
        f'<div class="verdict {"pass" if passed else "fail"}">{"PASSED: response times stayed within the targets" if passed else "FAILED: some targets were missed"}</div>'
        + cards([("Requests per second", f"{totals['rps']:.0f} req/s", ""), ("Peak RPS", f"{totals['peak_rps']} req/s", ""),
                 ("Total requests", f"{totals['requests']:,}", ""), ("Failed", f"{totals['error_rate']:.2%}", "fail" if totals["failures"] else "pass"),
                 ("Average", f"{totals['avg']:.0f} ms", ""), ("Min (fastest)", f"{totals['min']:.0f} ms", ""),
                 ("Max (slowest)", f"{totals['max']:.0f} ms", ""), ("p95", f"{totals['p95']:.0f} ms", "")])
        + f"<p class='muted'>The API handled about {totals['rps']:.0f} requests every second. Fastest response {totals['min']:.0f} ms, "
          f"average {totals['avg']:.0f} ms, slowest {totals['max'] / 1000:.1f} s; 95% of requests took {totals['p95']:.0f} ms or less.</p>"
        + f"<h2>Pass criteria</h2><table><tr><th>Criterion</th><th>Target</th><th>Actual</th><th>Result</th></tr>{criteria}</table>"
        + '<h2>Over the run</h2><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px">'
        + _svg_line(rps, "#60a5fa", "Requests per second", "req/s") + _svg_line(avg, "#f59e0b", "Average response time", "ms") + "</div>"
        + "<h2>Endpoints (slowest first)</h2><div class='wrap'><table><tr><th>Endpoint</th><th>Requests</th><th>Failed</th><th>RPS</th>"
          f"<th>Avg (ms)</th><th>Min</th><th>Max</th><th>p95</th></tr>{rows}</table></div>"
        + f"<h2>Test configuration</h2><table>{settings}</table>"
    )  # fmt: skip
    path.write_text(page("Load test report", body.replace("<figure>", '<figure style="margin:0;background:#17171a;border:1px solid #27272b;border-radius:12px;padding:12px">')), encoding="utf-8")
    return path


def markdown_summary(totals: dict, config: dict) -> str:
    checks = _passes(totals)
    verdict = "PASSED" if all(ok for *_, ok in checks) else "FAILED"
    return "\n".join([
        f"## Load test ({config['Virtual users']} users, {config['Duration']}): {verdict}", "",
        "| Requests/sec | Total requests | Failed | Average | Min | Max | p95 |", "|---|---|---|---|---|---|---|",
        f"| {totals['rps']:.0f} | {totals['requests']:,} | {totals['error_rate']:.2%} | {totals['avg']:.0f} ms | {totals['min']:.0f} ms "
        f"| {totals['max']:.0f} ms | {totals['p95']:.0f} ms |", "",
        *[f"- {'PASS' if ok else 'FAIL'}: {label} {actual} (target {target})" for label, target, actual, ok in checks], "",
    ])  # fmt: skip
