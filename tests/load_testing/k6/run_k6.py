"""Run the k6 load test against an isolated backend and report the results.

    cd tests\\load_testing\\k6
    ..\\..\\..\\backend\\.venv\\Scripts\\python run_k6.py                  # 100 users, 1 minute
    ..\\..\\..\\backend\\.venv\\Scripts\\python run_k6.py --users 200 --duration 2m

Starts a backend on a test port with a throwaway database, creates one account per virtual user (k6 cannot read
the emailed sign-up codes, so accounts are made here), runs k6, then writes summary.json, a Markdown summary and
an Excel sheet to reports/. Exits with k6's code, so a crossed threshold fails a CI job.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # tests/ -> e2e_common

from e2e_common.api import add_username, create_investigation, register  # noqa: E402
from e2e_common.servers import Servers  # noqa: E402

import parse_k6_summary  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="k6 baseline load test for the ReconVision AI API")
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--duration", default="1m", help="k6 duration, e.g. 60s, 1m, 5m")
    args = parser.parse_args()

    k6 = shutil.which("k6")
    if not k6:
        print("k6 is not installed: https://grafana.com/docs/k6/latest/set-up/install-k6/ (Windows: winget install k6)")
        return 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = HERE / "reports" / f"run-{stamp}"
    servers = Servers(run_dir=run_dir)
    print(f"Starting an isolated backend on port {servers.backend_port} (throwaway database)...")
    servers.start_backend()
    try:
        print(f"Creating {args.users} test accounts...")
        accounts = []
        for number in range(args.users):
            account = register(servers, "k6")
            investigation = create_investigation(servers, account, f"k6 case {number + 1}", "Load-test data")
            for username in ("octocat", f"user_{number}"):
                add_username(servers, account, investigation["id"], username)
            accounts.append({"email": account.email, "password": account.password, "investigation_id": investigation["id"]})
        accounts_file = run_dir / "accounts.json"
        accounts_file.write_text(json.dumps(accounts), encoding="utf-8")

        summary_file = run_dir / "summary.json"
        print(f"Running k6: {args.users} virtual users for {args.duration}...")
        result = subprocess.run(
            [k6, "run", "--summary-export", str(summary_file), "-e", f"BASE_URL={servers.direct_api_url}",
             "-e", f"ACCOUNTS={accounts_file}", "-e", f"VUS={args.users}", "-e", f"DURATION={args.duration}", str(HERE / "load-test.js")],
            check=False,
        )  # fmt: skip
    finally:
        servers.stop_all()

    if summary_file.exists():
        parse_k6_summary.main.__globals__["sys"].argv = [
            "parse_k6_summary.py", str(summary_file),
            "--xlsx", str(HERE / "reports" / f"k6-load-test-{stamp}.xlsx"), "--md", str(HERE / "reports" / f"k6-load-test-{stamp}.md"),
        ]  # fmt: skip
        parse_k6_summary.main()
    else:
        print("k6 wrote no summary (see its output above).")
    return result.returncode  # 99 when a threshold was crossed


if __name__ == "__main__":
    sys.exit(main())
