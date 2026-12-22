"""Baseline load test for the ReconVision AI API: N virtual users for a fixed time, then an Excel report.

    cd tests\\load_testing
    python load_test.py                       # 100 users, 60 seconds
    python load_test.py --users 200 --duration 120

It starts its own backend on a test port (8002) with a throwaway database, creates one account per virtual
user (each with an investigation and usernames), then lets the users work like an investigator: sign in, open
the dashboard, list and open investigations, read usernames, OSINT results, evidence, correlations, timeline and
graph, and now and then create an investigation or add a username. Live OSINT discovery, uploads and reports
are left out: they call external sites or are rate-limited by design.
"""

from __future__ import annotations

import locust  # noqa: F401  (must come first: it patches the standard library for concurrency)

import argparse
import itertools
import math
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import gevent
from locust import HttpUser, between, events, task
from locust.env import Environment

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from e2e_common.api import Account, add_username, create_investigation, register  # noqa: E402
from e2e_common.servers import Servers  # noqa: E402
from e2e_common.html_report import step_summary  # noqa: E402
from report import markdown_summary, write_html, write_report  # noqa: E402

API = "/api/v1"


@dataclass
class Sample:
    at: float  # seconds since the test started
    name: str
    method: str
    ms: float
    ok: bool
    status: int
    error: str


SAMPLES: list[Sample] = []
STARTED = 0.0
ACCOUNTS: list[tuple[Account, int]] = []  # (account, its investigation id)
_next_account = itertools.count()


@events.request.add_listener
def _record(request_type, name, response_time, response_length, response, exception, **_kw):  # noqa: ANN001, ANN003
    status = getattr(response, "status_code", 0) or 0
    SAMPLES.append(Sample(time.monotonic() - STARTED, name, request_type, float(response_time), exception is None,
                          status, "" if exception is None else (f"HTTP {status}" if status else type(exception).__name__)))  # fmt: skip


class Investigator(HttpUser):
    """One person using the app: signs in once, then browses and occasionally adds data."""

    wait_time = between(0.5, 1.5)  # think time between actions (set from --wait-min/--wait-max)

    def on_start(self) -> None:
        account, self.investigation_id = ACCOUNTS[next(_next_account) % len(ACCOUNTS)]
        with self.client.post(f"{API}/auth/login", json={"email": account.email, "password": account.password},
                              name="POST /auth/login", catch_response=True) as response:  # fmt: skip
            if response.status_code != 200:
                response.failure(f"login HTTP {response.status_code}")
                self.headers = {}
                return
            self.headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    def get(self, path: str, name: str) -> None:
        self.client.get(f"{API}{path}", headers=self.headers, name=f"GET {name}")

    @property
    def case(self) -> str:
        return f"/investigations/{self.investigation_id}"

    @task(4)
    def dashboard(self) -> None:
        self.get("/dashboard", "/dashboard")

    @task(4)
    def list_investigations(self) -> None:
        self.get("/investigations", "/investigations")

    @task(3)
    def open_investigation(self) -> None:
        self.get(self.case, "/investigations/[id]")

    @task(3)
    def usernames(self) -> None:
        self.get(f"{self.case}/inputs", "/investigations/[id]/inputs")

    @task(2)
    def osint_status(self) -> None:
        self.get(f"{self.case}/discovery", "/investigations/[id]/discovery")

    @task(2)
    def profiles(self) -> None:
        self.get(f"{self.case}/profiles", "/investigations/[id]/profiles")

    @task(2)
    def me(self) -> None:
        self.get("/auth/me", "/auth/me")

    @task(1)
    def evidence(self) -> None:
        self.get(f"{self.case}/evidence", "/investigations/[id]/evidence")

    @task(1)
    def correlations(self) -> None:
        self.get(f"{self.case}/correlations", "/investigations/[id]/correlations")

    @task(1)
    def timeline(self) -> None:
        self.get(f"{self.case}/timeline", "/investigations/[id]/timeline")

    @task(1)
    def graph(self) -> None:
        self.get(f"{self.case}/graph", "/investigations/[id]/graph")

    @task(1)
    def health(self) -> None:
        self.client.get("/health", name="GET /health")

    @task(1)
    def create_investigation(self) -> None:
        self.client.post(f"{API}/investigations", json={"name": f"Load {random.randint(0, 10**9)}"},
                         headers=self.headers, name="POST /investigations")  # fmt: skip

    @task(1)
    def add_username(self) -> None:
        self.client.post(f"{API}{self.case}/inputs",
                         json={"input_type": "USERNAME", "input_value": f"load_{random.randint(0, 10**12)}"},
                         headers=self.headers, name="POST /investigations/[id]/inputs")  # fmt: skip


def seed(servers: Servers, count: int) -> None:
    print(f"Creating {count} test accounts (one per virtual user), each with an investigation and 2 usernames...")
    for number in range(count):
        account = register(servers, "load")
        investigation = create_investigation(servers, account, f"Load case {number + 1}", "Load-test data")
        for username in ("octocat", f"user_{number}"):
            add_username(servers, account, investigation["id"], username)
        ACCOUNTS.append((account, investigation["id"]))
        if (number + 1) % 25 == 0:
            print(f"  {number + 1}/{count}")


def run(users: int, duration: int, spawn_rate: float, host: str) -> list[tuple[int, int]]:
    """Run the load; returns (second, active users) for the timeline."""
    global STARTED
    environment = Environment(user_classes=[Investigator], host=host, events=events, stop_timeout=2)
    runner = environment.create_local_runner()
    STARTED = time.monotonic()
    runner.start(users, spawn_rate=spawn_rate)
    users_by_second: list[tuple[int, int]] = []
    for second in range(duration):
        gevent.sleep(max(0.0, STARTED + second + 1 - time.monotonic()))
        users_by_second.append((second + 1, runner.user_count))
        stats = environment.stats.total
        print(f"\r  {second + 1:>3}s  users {runner.user_count:>4}  requests {stats.num_requests:>7}  "
              f"failures {stats.num_failures:>5}  rps {stats.current_rps:>7.1f}", end="", flush=True)  # fmt: skip
    runner.greenlet.kill(block=False)
    print()
    return users_by_second


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    index = max(0, min(len(sorted_values) - 1, math.ceil(p / 100 * len(sorted_values)) - 1))
    return sorted_values[index]


def summarize(samples: list[Sample], duration: int) -> dict:
    times = sorted(s.ms for s in samples)
    failed = sum(not s.ok for s in samples)
    per_second = Counter(min(int(s.at), duration - 1) for s in samples)
    return {
        "requests": len(samples),
        "failures": failed,
        "error_rate": failed / len(samples) if samples else 0.0,
        "rps": len(samples) / duration,
        "peak_rps": max(per_second.values(), default=0),
        "avg": sum(times) / len(times) if times else 0.0,
        "min": times[0] if times else 0.0,
        "max": times[-1] if times else 0.0,
        "median": percentile(times, 50),
        "p90": percentile(times, 90),
        "p95": percentile(times, 95),
        "p99": percentile(times, 99),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Baseline load test for the ReconVision AI API")
    parser.add_argument("--users", type=int, default=100, help="concurrent virtual users (default 100)")
    parser.add_argument("--duration", type=int, default=60, help="seconds to run (default 60)")
    parser.add_argument("--spawn-rate", type=float, default=50, help="users started per second (default 50: all in 2 s)")
    parser.add_argument("--wait-min", type=float, default=0.5, help="shortest think time between a user's actions (s)")
    parser.add_argument("--wait-max", type=float, default=1.5, help="longest think time between a user's actions (s)")
    parser.add_argument("--accounts", type=int, default=0, help="accounts to create (default: one per user)")
    args = parser.parse_args()
    Investigator.wait_time = between(args.wait_min, args.wait_max)

    run_dir = HERE / "reports" / datetime.now().strftime("run-%Y%m%d-%H%M%S")
    servers = Servers(run_dir=run_dir)
    print(f"Starting an isolated backend on port {servers.backend_port} (throwaway database)...")
    servers.start_backend()
    try:
        seed(servers, args.accounts or args.users)
        print(f"Running {args.users} virtual users for {args.duration} s against {servers.direct_api_url} ...")
        started_at = datetime.now()
        users_by_second = run(args.users, args.duration, args.spawn_rate, servers.direct_api_url)
    finally:
        servers.stop_all()

    samples = [s for s in SAMPLES if s.at < args.duration]
    totals = summarize(samples, args.duration)
    by_endpoint: dict[str, list[Sample]] = defaultdict(list)
    for sample in samples:
        by_endpoint[sample.name].append(sample)
    endpoints = {name: summarize(items, args.duration) for name, items in sorted(by_endpoint.items())}

    report_config = {"Virtual users": args.users, "Duration": f"{args.duration} s", "Ramp-up": f"{args.spawn_rate:g} users/s",
                "Think time": f"{args.wait_min:g}-{args.wait_max:g} s between actions", "Started": f"{started_at:%Y-%m-%d %H:%M:%S}",
                "Target": f"{servers.direct_api_url} (isolated test backend: 1 uvicorn worker, SQLite)",
                "Workload": "sign in, then dashboard, investigations, usernames, OSINT results, evidence, correlations, "
                            "timeline, graph; ~8% writes (create investigation, add username)"}  # fmt: skip
    path = write_report(
        run_dir.parent / f"load-test-report-{started_at:%Y%m%d-%H%M%S}.xlsx", config=report_config,
        totals=totals, endpoints=endpoints, samples=samples, users_by_second=users_by_second, duration=args.duration,
    )
    config = {"Virtual users": args.users, "Duration": f"{args.duration} s"}
    html_path = write_html(path.with_suffix(".html"), config=report_config, totals=totals, endpoints=endpoints, samples=samples,
                           duration=args.duration)  # fmt: skip
    step_summary(markdown_summary(totals, config))
    print()
    print(f"Requests per second (RPS): {totals['rps']:.0f} req/sec   (peak {totals['peak_rps']} in one second)")
    print(f"Total requests: {totals['requests']}   failed: {totals['failures']} ({totals['error_rate']:.2%})")
    print(f"Response time: average {totals['avg']:.0f} ms, min {totals['min']:.0f} ms, max {totals['max']:.0f} ms, "
          f"p95 {totals['p95']:.0f} ms")  # fmt: skip
    print(f"Excel report: {path}")
    print(f"HTML report:  {html_path}")
    from report import _passes  # noqa: PLC0415

    missed = [label for label, _target, _actual, ok in _passes(totals) if not ok]
    if missed:
        print("FAILED pass criteria: " + "; ".join(missed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
