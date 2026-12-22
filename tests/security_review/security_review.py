"""Security review of ReconVision AI: code checks + Bandit + pip-audit + npm audit -> Excel, Markdown and HTML.

    cd tests\\security_review
    ..\\..\\backend\\.venv\\Scripts\\python security_review.py            # write the reports
    ..\\..\\backend\\.venv\\Scripts\\python security_review.py --gate     # also exit 1 if any Critical finding

The score is computed from what is found (see SCORING); nothing is fixed in advance. In GitHub Actions the
executive summary is also written to the job summary ($GITHUB_STEP_SUMMARY).
"""

from __future__ import annotations

import argparse
import html
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from checks import endpoint_inventory, run_checks
from scanners import run_all

HERE = Path(__file__).resolve().parent
ORDER = ["Critical", "High", "Medium", "Low", "Info"]
WEIGHT = {"Critical": 25, "High": 10, "Medium": 5, "Low": 2, "Info": 0}
SCORING = ("Score = 100 - 25 per Critical - 10 per High - 5 per Medium - 2 per Low (minimum 0). Dependency advisories that "
           "reach only development/test tooling count one level lower, because they are not shipped to users.")  # fmt: skip
FILL = {"Critical": "C00000", "High": "FF6B6B", "Medium": "FFC000", "Low": "9BC2E6", "Info": "D9D9D9"}


def effective(finding) -> str:  # noqa: ANN001
    if finding.category == "Vulnerable dependency" and "dev/test tooling only" in finding.evidence:
        return ORDER[min(ORDER.index(finding.severity) + 1, len(ORDER) - 1)]
    return finding.severity


def risk_level(score: int, counts: Counter) -> str:
    if counts["Critical"]:
        return "Critical"
    return "Low" if score >= 85 else "Moderate" if score >= 65 else "High" if score >= 40 else "Critical"


# --- Excel ---------------------------------------------------------------------------------------------------

HEADER = (PatternFill("solid", fgColor="1F2937"), Font(bold=True, color="FFFFFF"))
THIN = Side(style="thin", color="D1D5DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")


def sheet_table(sheet, headers: list[str], rows: list[list], widths: list[int], severity_column: int | None = None) -> None:  # noqa: ANN001
    for column, text in enumerate(headers, start=1):
        cell = sheet.cell(1, column, text)
        cell.fill, cell.font, cell.border = *HEADER, BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = sheet.cell(r, c, value)
            cell.border, cell.alignment = BORDER, WRAP
        if severity_column and row[severity_column - 1] in FILL:
            cell = sheet.cell(r, severity_column)
            cell.fill = PatternFill("solid", fgColor=FILL[row[severity_column - 1]])
            cell.font = Font(bold=True, color="FFFFFF" if row[severity_column - 1] in ("Critical", "High") else "000000")
    if not rows:
        sheet.cell(2, 1, "None.").font = Font(italic=True, color="006100")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{chr(64 + len(headers))}{max(len(rows), 1) + 1}"
    for index, width in enumerate(widths):
        sheet.column_dimensions[chr(65 + index)].width = width


def write_excel(path: Path, review: dict) -> None:
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Risk Summary"
    summary["A1"] = "ReconVision AI - Security review"
    summary["A1"].font = Font(bold=True, size=16)
    rows = [("Date", review["date"]), ("Security score", f"{review['score']}/100"), ("Risk level", review["risk"]),
            ("Critical findings (gate)", review["counts"]["Critical"]), ("Gate", "PASS (no Critical findings)" if not review["counts"]["Critical"] else "FAIL"),
            ("Scoring", SCORING)]  # fmt: skip
    for r, (key, value) in enumerate(rows, start=3):
        summary.cell(r, 1, key).font = Font(bold=True)
        summary.cell(r, 2, value).alignment = WRAP
    r = len(rows) + 4
    for c, text in enumerate(["Severity", "Findings", "Counted as (score)"], start=1):
        cell = summary.cell(r, c, text)
        cell.fill, cell.font = HEADER
    for severity in ORDER:
        r += 1
        summary.cell(r, 1, severity).fill = PatternFill("solid", fgColor=FILL[severity])
        summary.cell(r, 2, review["raw_counts"][severity])
        summary.cell(r, 3, review["counts"][severity])
    r += 2
    for c, text in enumerate(["Tool", "Target", "Status", "Result"], start=1):
        cell = summary.cell(r, c, text)
        cell.fill, cell.font = HEADER
    for tool in review["tools"]:
        r += 1
        for c, value in enumerate([tool.name, tool.target, tool.status, tool.detail], start=1):
            summary.cell(r, c, value).alignment = WRAP
    for column, width in zip("ABCD", (30, 60, 18, 50), strict=True):
        summary.column_dimensions[column].width = width

    sheet_table(workbook.create_sheet("Security Findings"),
                ["ID", "Severity", "Counted as", "Title", "Category", "Location", "Evidence", "Impact", "Recommendation", "Source", "References"],
                [[f.id, f.severity, effective(f), f.title, f.category, f.location, f.evidence, f.impact, f.recommendation, f.source,
                  "\n".join(f.references)] for f in review["findings"]],
                [18, 10, 10, 45, 18, 30, 50, 50, 50, 12, 30], severity_column=2)  # fmt: skip
    sheet_table(workbook.create_sheet("Endpoint Inventory"), ["Method", "Path", "Authentication", "Expected", "Summary", "Tags"],
                [[e["method"], e["path"], e["auth"], "Yes" if e["expected"] else "NO - review", e["summary"], e["tags"]] for e in review["endpoints"]],
                [9, 60, 15, 12, 50, 25])  # fmt: skip
    sheet_table(workbook.create_sheet("Dependency Vulnerabilities"),
                ["Ecosystem", "Project", "Package", "Affected versions", "Advisory", "Title", "Severity", "Package entries", "Exposure", "Fix", "Link"],
                [[a.ecosystem, a.project, a.package, a.version, a.advisory_id, a.title, a.severity, a.affected_entries, a.exposure, a.fix, a.url]
                 for a in review["advisories"]], [10, 10, 22, 18, 12, 50, 10, 10, 26, 30, 45], severity_column=7)  # fmt: skip
    sheet_table(workbook.create_sheet("Static Analysis (Bandit)"), ["Test", "Name", "Severity", "Confidence", "Location", "Code", "Message", "Verdict", "Reason"],
                [[b.test_id, b.test_name, b.severity, b.confidence, b.location, b.code, b.text, b.verdict, b.reason] for b in review["bandit"]],
                [8, 24, 10, 11, 42, 50, 50, 26, 55], severity_column=3)  # fmt: skip
    sheet_table(workbook.create_sheet("Verified Controls"), ["Control", "Evidence"],
                [[c.name, c.evidence] for c in review["controls"]], [42, 100])
    workbook.save(path)


# --- Markdown ----------------------------------------------------------------------------------------------


def executive_summary(review: dict) -> str:
    counts, raw = review["counts"], review["raw_counts"]
    lines = [
        "# ReconVision AI - Security executive summary", "",
        f"**Date:** {review['date']}  ", f"**Security score:** {review['score']}/100  ", f"**Risk level:** {review['risk']}  ",
        f"**Gate (no Critical findings):** {'PASS' if not counts['Critical'] else 'FAIL'}", "",
        "| Severity | Findings | Counted as |", "|---|---|---|",
        *[f"| {s} | {raw[s]} | {counts[s]} |" for s in ORDER], "",
        f"_{SCORING}_", "",
        "## Top findings", "",
        *[f"{n}. **[{effective(f)}] {f.title}** - {f.recommendation}" for n, f in enumerate(review["findings"][:8], start=1)], "",
        "## Tools run", "", "| Tool | Result |", "|---|---|",
        *[f"| {t.name} | {t.status}: {t.detail} |" for t in review["tools"]], "",
        f"**Verified controls:** {len(review['controls'])}. **Endpoints:** {len(review['endpoints'])} "
        f"({sum(e['auth'] == 'Public' for e in review['endpoints'])} public, all expected)" if all(e["expected"] for e in review["endpoints"])
        else f"**Endpoints:** {len(review['endpoints'])} - some public endpoints need review (see the report).",
    ]  # fmt: skip
    return "\n".join(lines) + "\n"


def full_review(review: dict) -> str:
    lines = [executive_summary(review).replace("# ReconVision AI - Security executive summary", "# ReconVision AI - Security review"), "## Findings", ""]
    for f in review["findings"]:
        lines += [f"### [{f.severity}] {f.title}", "", f"- **ID:** {f.id}  ", f"- **Counted as:** {effective(f)}  ",
                  f"- **Category / source:** {f.category} / {f.source}  ", f"- **Location:** `{f.location}`  ",
                  f"- **Evidence:** {f.evidence}  ", f"- **Impact:** {f.impact}  ", f"- **Recommendation:** {f.recommendation}"]  # fmt: skip
        lines += [f"- **References:** {', '.join(f.references)}"] if f.references else []
        lines.append("")
    lines += ["## Verified controls", "", *[f"- **{c.name}:** {c.evidence}" for c in review["controls"]], "",
              "## Bandit results reviewed as not vulnerabilities", "", "| Test | Location | Reason |", "|---|---|---|",
              *[f"| {b.test_id} | `{b.location}` | {b.reason} |" for b in review["bandit"] if b.verdict != "Finding"], ""]  # fmt: skip
    return "\n".join(lines)


# --- HTML --------------------------------------------------------------------------------------------------

CSS = """body{font-family:Segoe UI,system-ui,sans-serif;background:#0b0b0d;color:#e4e4e7;margin:0;padding:24px;max-width:1200px;margin:auto}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px;color:#fafafa}.muted{color:#a1a1aa}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}
.card{background:#17171a;border:1px solid #27272b;border-radius:12px;padding:14px}.card b{display:block;font-size:26px;margin-top:4px}
table{width:100%;border-collapse:collapse;font-size:13px;background:#17171a;border-radius:10px;overflow:hidden}
th{background:#222226;text-align:left;padding:8px;color:#d4d4d8}td{padding:8px;border-top:1px solid #27272b;vertical-align:top}
.sev{padding:2px 8px;border-radius:6px;font-weight:600;font-size:12px;color:#000}code{color:#93c5fd;font-size:12px}
.pass{color:#6ee7b7}.fail{color:#fca5a5}"""


def write_html(path: Path, review: dict) -> None:
    def sev(value: str) -> str:
        return f'<span class="sev" style="background:#{FILL[value]};color:{"#fff" if value in ("Critical", "High") else "#000"}">{value}</span>'

    e = html.escape
    gate = "pass" if not review["counts"]["Critical"] else "fail"
    rows = "".join(f"<tr><td>{sev(f.severity)}</td><td>{sev(effective(f))}</td><td><b>{e(f.title)}</b><br><span class='muted'>{e(f.impact)}</span></td>"
                   f"<td><code>{e(f.location)}</code></td><td>{e(f.recommendation)}</td></tr>" for f in review["findings"])  # fmt: skip
    deps = "".join(f"<tr><td>{e(a.project)}</td><td>{e(a.package)}</td><td>{sev(a.severity)}</td><td>{e(a.title)}</td><td>{e(a.exposure)}</td><td>{e(a.fix)}</td></tr>"
                   for a in review["advisories"]) or "<tr><td colspan=6 class='pass'>No known vulnerable dependencies.</td></tr>"  # fmt: skip
    controls = "".join(f"<tr><td><b>{e(c.name)}</b></td><td>{e(c.evidence)}</td></tr>" for c in review["controls"])
    cards = "".join(f"<div class='card'>{s}<b>{review['raw_counts'][s]}</b></div>" for s in ORDER)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Security Review</title><style>{CSS}</style></head><body>
<h1>ReconVision AI - Security review</h1><div class="muted">{e(review['date'])}</div>
<div class="cards"><div class="card">Score<b>{review['score']}/100</b></div><div class="card">Risk level<b>{e(review['risk'])}</b></div>
<div class="card">Gate<b class="{gate}">{gate.upper()}</b></div>{cards}</div>
<p class="muted">{e(SCORING)}</p>
<h2>Findings</h2><table><tr><th>Severity</th><th>Counted as</th><th>Finding</th><th>Location</th><th>Recommendation</th></tr>{rows}</table>
<h2>Dependency vulnerabilities</h2><table><tr><th>Project</th><th>Package</th><th>Severity</th><th>Advisory</th><th>Exposure</th><th>Fix</th></tr>{deps}</table>
<h2>Verified controls</h2><table>{controls}</table>
<h2>Tools</h2><table>{''.join(f"<tr><td>{e(t.name)}</td><td>{e(t.status)}</td><td>{e(t.detail)}</td></tr>" for t in review['tools'])}</table>
</body></html>"""
    path.write_text(page, encoding="utf-8")


# --- main --------------------------------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="ReconVision AI security review")
    parser.add_argument("--gate", action="store_true", help="exit with code 1 if there is any Critical finding")
    parser.add_argument("--out", type=Path, default=HERE / "reports", help="output folder")
    args = parser.parse_args()

    print("Checking code and endpoints...")
    endpoints = endpoint_inventory()
    code_findings, controls = run_checks(endpoints)
    print("Running Bandit, pip-audit and npm audit (needs internet for advisories)...")
    scans = run_all()
    findings = sorted(code_findings + scans["findings"], key=lambda f: (ORDER.index(effective(f)), ORDER.index(f.severity), f.id))
    raw_counts = Counter({s: 0 for s in ORDER}) + Counter(f.severity for f in findings)
    counts = Counter({s: 0 for s in ORDER}) + Counter(effective(f) for f in findings)
    raw_counts.update({s: 0 for s in ORDER})
    counts.update({s: 0 for s in ORDER})
    score = max(0, 100 - sum(WEIGHT[s] * n for s, n in counts.items()))
    review = {**scans, "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "score": score, "risk": risk_level(score, counts),
              "counts": counts, "raw_counts": raw_counts, "findings": findings, "controls": controls, "endpoints": endpoints}  # fmt: skip

    args.out.mkdir(parents=True, exist_ok=True)
    write_excel(args.out / "security-findings.xlsx", review)
    (args.out / "security-review.md").write_text(full_review(review), encoding="utf-8")
    summary = executive_summary(review)
    (args.out / "executive-summary.md").write_text(summary, encoding="utf-8")
    write_html(args.out / "security-report.html", review)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write(summary + "\n")

    print(f"Score {score}/100, risk {review['risk']}: " + ", ".join(f"{s} {raw_counts[s]}" for s in ORDER))
    for tool in review["tools"]:
        print(f"  {tool.name}: {tool.status} - {tool.detail}")
    print(f"Reports: {args.out}")
    if args.gate and counts["Critical"]:
        print(f"GATE FAILED: {counts['Critical']} Critical finding(s).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
