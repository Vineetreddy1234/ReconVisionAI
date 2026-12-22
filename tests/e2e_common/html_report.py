"""Self-contained HTML pages for the test reports (no external files, so they open anywhere and can be published)."""

from __future__ import annotations

import html
import os
from pathlib import Path

CSS = """*{box-sizing:border-box}body{font-family:Segoe UI,system-ui,sans-serif;background:#0b0b0d;color:#e4e4e7;margin:0}
main{max-width:1200px;margin:auto;padding:24px 16px}h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px;color:#fafafa}
.muted{color:#a1a1aa}.verdict{font-weight:700;font-size:15px;margin-top:6px}.pass{color:#6ee7b7}.fail{color:#fca5a5}.skip{color:#fcd34d}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin:18px 0}
.card{background:#17171a;border:1px solid #27272b;border-radius:12px;padding:14px;color:#a1a1aa;font-size:13px}
.card b{display:block;font-size:26px;margin-top:4px;color:#fafafa}
.bar{display:flex;height:10px;border-radius:6px;overflow:hidden;background:#222226;margin:6px 0 18px}
table{width:100%;border-collapse:collapse;font-size:13px;background:#17171a;border:1px solid #27272b;border-radius:10px;overflow:hidden}
th{background:#222226;text-align:left;padding:8px;color:#d4d4d8;font-weight:600}td{padding:8px;border-top:1px solid #27272b;vertical-align:top}
.badge{padding:2px 8px;border-radius:6px;font-weight:600;font-size:12px}.b-Passed{background:#064e3b;color:#6ee7b7}
.b-Failed{background:#7f1d1d;color:#fecaca}.b-Error{background:#7c2d12;color:#fdba74}.b-Skipped{background:#713f12;color:#fde68a}
pre{white-space:pre-wrap;background:#0f0f12;border:1px solid #27272b;border-radius:8px;padding:10px;font-size:12px;max-height:320px;overflow:auto}
details{margin:8px 0}summary{cursor:pointer}a{color:#93c5fd}.wrap{overflow-x:auto}"""

e = html.escape


def page(title: str, body: str) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{e(title)}</title><style>{CSS}</style></head><body><main>{body}</main></body></html>")  # fmt: skip


def cards(items: list[tuple[str, object, str]]) -> str:
    return '<div class="cards">' + "".join(f'<div class="card">{e(label)}<b class="{cls}">{e(str(value))}</b></div>' for label, value, cls in items) + "</div>"


def e2e_html(path: Path, suite: str, environment: dict[str, str], results: list, elapsed: float) -> None:
    """Results of an end-to-end run (rows from ExcelReport)."""
    total = len(results)
    counts = {s: sum(r.status == s for r in results) for s in ("Passed", "Failed", "Error", "Skipped")}
    executed = total - counts["Skipped"]
    rate = counts["Passed"] / executed if executed else 0.0
    ok = counts["Failed"] + counts["Error"] == 0
    colours = {"Passed": "#10b981", "Failed": "#ef4444", "Error": "#f97316", "Skipped": "#eab308"}
    bar = "".join(f'<span style="width:{100 * n / total:.2f}%;background:{colours[s]}"></span>' for s, n in counts.items() if n and total)

    modules: dict[str, list] = {}
    for result in results:
        modules.setdefault(result.module, []).append(result)
    module_rows = "".join(
        f"<tr><td>{e(name)}</td><td>{len(items)}</td>"
        + "".join(f"<td>{sum(r.status == s for r in items)}</td>" for s in counts)
        + f"<td>{sum(r.duration for r in items):.1f} s</td></tr>"
        for name, items in modules.items()
    )
    test_rows = "".join(
        f"<tr><td>{r.number}</td><td>{e(r.module)}</td><td>{e(r.description)}</td><td><span class='badge b-{r.status}'>{r.status}</span></td>"
        f"<td>{r.duration:.2f} s</td><td>{e(r.message[:300])}</td></tr>"
        for r in results
    )
    failures = "".join(
        f"<details><summary><span class='badge b-{r.status}'>{r.status}</span> <b>{e(r.description)}</b> - {e(r.message[:200])}</summary>"
        + ("<p><b>Last steps:</b></p><ol>" + "".join(f"<li>{e(s)}</li>" for s in r.steps[-6:]) + "</ol>" if r.steps else "")
        + (f'<p><a href="{e(Path(r.screenshot).relative_to(path.parent).as_posix())}">Screenshot</a></p>' if r.screenshot and _inside(r.screenshot, path.parent) else "")
        + f"<pre>{e(r.details[-6000:])}</pre></details>"
        for r in results if r.status in ("Failed", "Error")
    ) or "<p class='pass'>No failures.</p>"  # fmt: skip
    environment_rows = "".join(f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in environment.items())

    body = (f"<h1>ReconVision AI - {e(suite)} end-to-end report</h1>"
            f'<div class="verdict {"pass" if ok else "fail"}">{"PASSED" if ok else "FAILED"}</div>'
            + cards([("Total", total, ""), ("Passed", counts["Passed"], "pass"), ("Failed", counts["Failed"], "fail" if counts["Failed"] else ""),
                     ("Errors", counts["Error"], "fail" if counts["Error"] else ""), ("Skipped", counts["Skipped"], "skip" if counts["Skipped"] else ""),
                     ("Pass rate", f"{rate:.1%}", "pass" if ok else "fail"), ("Duration", f"{elapsed:.0f} s", "")])
            + f'<div class="bar">{bar}</div>'
            + f"<h2>By module</h2><div class='wrap'><table><tr><th>Module</th><th>Tests</th><th>Passed</th><th>Failed</th><th>Errors</th><th>Skipped</th><th>Time</th></tr>{module_rows}</table></div>"
            + f"<h2>Failures</h2>{failures}"
            + f"<h2>All tests</h2><div class='wrap'><table><tr><th>#</th><th>Module</th><th>Test</th><th>Status</th><th>Time</th><th>Reason</th></tr>{test_rows}</table></div>"
            + f"<h2>Environment</h2><table>{environment_rows}</table>")  # fmt: skip
    path.write_text(page(f"{suite} E2E report", body), encoding="utf-8")


def _inside(file: str, folder: Path) -> bool:
    try:
        Path(file).resolve().relative_to(folder.resolve())
        return True
    except ValueError:
        return False


def step_summary(markdown: str) -> None:
    """Append to the GitHub Actions job summary when running in Actions; no-op locally."""
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(markdown + "\n")
