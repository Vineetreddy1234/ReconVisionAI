# Security review

Reviews the ReconVision AI backend, web app and mobile app, and writes **Excel, Markdown and HTML** reports.
Every finding comes from the code or a scanner on each run. Nothing is decided in advance: the score goes
up when issues are fixed and down when new ones appear.

## What it checks

| Part | How |
|---|---|
| **Python code** | [Bandit](https://bandit.readthedocs.io) static analysis of `backend/app`. Results that were reviewed by hand and are not vulnerabilities are listed with the reason, in `scanners.py` (`REVIEWED`). A dismissal applies only to that exact test, file and code, so anything new is still reported. |
| **Python dependencies** | [pip-audit](https://pypi.org/project/pip-audit/) against `backend/requirements.txt` (OSV / PyPI advisories) |
| **Web and mobile dependencies** | `npm audit` in `frontend/` and `mobile/`, grouped by advisory. Each one is marked as reaching the production dependency tree or dev/test tooling only. |
| **Endpoints** | Every API operation from the app's OpenAPI schema, and whether it requires sign-in. Anything public beyond the expected sign-up, sign-in, reset, username-check and health endpoints is a **High** finding. |
| **Code checks** (`checks.py`) | Token storage on web and mobile, session revocation after a password change, re-authentication for an email change, reset-token reuse, in-memory rate limits, HSTS, the local JWT secret (compared, never printed) |
| **Verified controls** | Measures confirmed to be in place, such as Argon2 hashing, security headers, CORS, brute-force limits, upload limits, the outbound-request allow-list and the append-only audit log, so the review is balanced |

**Score:** 100 - 25 per Critical - 10 per High - 5 per Medium - 2 per Low (minimum 0). Dependency
advisories that reach only dev/test tooling count one level lower. Risk level: 85+ Low, 65+ Moderate, 40+ High,
below that (or any Critical) Critical.

## Run

```
backend\.venv\Scripts\pip install -r tests\requirements-e2e.txt      (once: bandit, pip-audit)
cd tests\security_review
..\..\backend\.venv\Scripts\python security_review.py              (reports)
..\..\backend\.venv\Scripts\python security_review.py --gate       (also exits 1 on any Critical finding)
```

It needs internet for the advisory databases. npm must be installed, and `npm ci` must have been run in `frontend` and `mobile`.

## Reports (`tests\security_review\reports\`)

| File | Contents |
|---|---|
| `security-findings.xlsx` | **Risk Summary** (score, risk, gate, counts, tools); **Security Findings**; **Endpoint Inventory**; **Dependency Vulnerabilities**; **Static Analysis (Bandit)** with every result and its verdict; **Verified Controls** |
| `security-report.html` | the same as a web page |
| `security-review.md` | full findings with evidence, impact and recommendation |
| `executive-summary.md` | score, counts, top findings and tools (also written to the GitHub Actions job summary) |

In CI (`.github/workflows/ci.yml`, job **Security review**) the run fails when any Critical finding exists.
