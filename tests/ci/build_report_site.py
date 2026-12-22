"""Build the GitHub Pages site from the CI report artifacts: an index page linking every HTML report.

    python tests/ci/build_report_site.py site/        (site/ holds one folder per downloaded artifact)
"""

from __future__ import annotations

import html
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from e2e_common.html_report import page  # noqa: E402

TITLES = {
    "web-e2e-report": "Web end-to-end tests (Selenium)",
    "security-report": "Security review",
    "load-test-report": "Load test (Locust, 100 users / 1 min)",
    "k6-load-test": "Load test (k6, 100 users / 1 min)",
}


def main() -> int:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
    reports = sorted(p for p in site.rglob("*.html") if p.name != "index.html")
    items = []
    for report in reports:
        kind = next((title for prefix, title in TITLES.items() if report.name.startswith(prefix)), report.stem)
        items.append(f'<tr><td><a href="{html.escape(report.relative_to(site).as_posix())}">{html.escape(kind)}</a></td>'
                     f"<td class='muted'>{html.escape(report.relative_to(site).parent.as_posix())}</td></tr>")  # fmt: skip
    run = os.environ.get("GITHUB_RUN_NUMBER", "local")
    commit = os.environ.get("GITHUB_SHA", "")[:7]
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    link = f'<a href="https://github.com/{repository}/actions/runs/{os.environ.get("GITHUB_RUN_ID", "")}">run #{run}</a>' if repository else f"run {run}"
    body = (f"<h1>ReconVision AI - test reports</h1><p class='muted'>Latest CI {link}"
            f"{f' for commit {commit}' if commit else ''}, built {datetime.now(UTC):%Y-%m-%d %H:%M} UTC.</p>"
            + ("<table><tr><th>Report</th><th>Folder</th></tr>" + "".join(items) + "</table>" if items
               else "<p>No reports were produced in this run.</p>")
            + "<p class='muted'>Excel versions of each report are in the run's artifacts.</p>")  # fmt: skip
    site.mkdir(parents=True, exist_ok=True)
    (site / "index.html").write_text(page("Test reports", body), encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Index with {len(items)} report(s): {site / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
