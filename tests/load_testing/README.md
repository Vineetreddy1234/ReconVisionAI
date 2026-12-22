# Baseline load test (Locust)

Checks that the ReconVision AI API stays fast under a normal, expected load: **100 virtual users working at
the same time for 1 minute**. It then writes an **Excel report** of the results.

It starts **its own** backend on port 8002 with a throwaway database. Your own server (8000) and data are never
touched.

## What the virtual users do

Before the test, the script creates one account per user, each with an investigation and two usernames
(using the same sign-up flow as the app). During the test, each user:

1. signs in, then
2. repeatedly, with 0.5-1.5 s of "thinking" between actions:
   - opens the dashboard;
   - lists and opens investigations;
   - views usernames, OSINT results and discovered profiles, evidence, correlations, the timeline and the graph;
   - checks `/auth/me` and `/health`;
   - now and then creates an investigation or adds a username (about 8% writes).

Live OSINT discovery, image uploads and report generation are **not** included. They contact external sites
(GitHub) or are rate-limited per user on purpose, so they need their own, separate tests.

## Run

Install once (into the backend virtual environment):
```
backend\.venv\Scripts\pip install -r tests\requirements-e2e.txt
```

Run:
```
cd tests\load_testing
..\..\backend\.venv\Scripts\python load_test.py
```

| Option | Default | Example |
|---|---|---|
| `--users` | 100 | `--users 200` |
| `--duration` | 60 (seconds) | `--duration 300` |
| `--spawn-rate` | 50 users/s (all started within 2 s) | `--spawn-rate 10` (gradual ramp-up) |
| `--wait-min` / `--wait-max` | 0.5 / 1.5 s think time | `--wait-min 1 --wait-max 3` (lighter users) |
| `--accounts` | one per user | `--accounts 20` (users share accounts; faster setup) |

The whole run takes about 3-6 minutes, most of it creating the accounts.

## What you will see

In the terminal at the end, for example:
```
Requests per second (RPS): 120 req/sec   (peak 160 in one second)
Total requests: 7,200   failed: 0 (0.00%)
Response time: average 250 ms, min 50 ms, max 1500 ms, p95 600 ms
```

- **RPS:** how many requests the API answered per second.
- **Average:** the typical wait. **Min** is the fastest response; **max** is the slowest.
- **p95:** 95% of requests were faster than this. It's the usual "worst normal" figure, because a single max
  can be an outlier.

## Reports

Written to `tests\load_testing\reports\`:
- `load-test-report-<date>-<time>.xlsx`;
- a matching `.html` page, with the same numbers, pass criteria, charts and endpoint table.

In GitHub Actions a summary also goes to the job page. The script exits with code 1 when a pass criterion is
missed, so CI fails on a slow or failing run.

The Excel workbook:

| Sheet | Contents |
|---|---|
| **Summary** | PASSED/FAILED; test configuration; RPS, peak RPS, total and failed requests; average, min, max, median, p90, p95 and p99 response times with plain-language meanings; pass criteria; charts of requests per second and response time over the minute |
| **Endpoints** | every endpoint, slowest first: requests, failures, RPS, avg/min/max/median/p90/p95/p99 (red when over target), with a bar chart |
| **Timeline** | second by second: active users, requests, failures, avg/min/max/p95 |
| **Errors** | failed requests grouped by endpoint and error |
| **All requests** | every single request: time, endpoint, response time, HTTP status (filterable) |

**Pass criteria** (baseline): average ≤ 500 ms, p95 ≤ 1000 ms, error rate < 1%.

The test backend is a single development process using SQLite on your PC. A production setup (several workers,
PostgreSQL) handles more load. To track performance over time, compare runs made on the same machine.

## k6 version

The same workload as a [k6](https://k6.io) script (`k6\load-test.js`), for teams that prefer k6.

```
cd tests\load_testing\k6
..\..\..\backend\.venv\Scripts\python run_k6.py                   (100 users, 1 minute)
..\..\..\backend\.venv\Scripts\python run_k6.py --users 200 --duration 2m
```

`run_k6.py` starts the isolated backend and creates the accounts (k6 can't read the emailed sign-up codes).
It then runs `k6 run --summary-export`, and `parse_k6_summary.py` turns the summary into Markdown and Excel in
`k6\reports\`. The parser reads metric values whether k6 writes them nested (`values.avg`) or flat (`avg`), so a
k6 version change or a run with no successful requests doesn't break the report.

Thresholds (the run fails when one is crossed): failed requests < 1%, average < 500 ms, p95 < 1000 ms,
checks > 99%.
