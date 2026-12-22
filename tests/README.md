# Tests

| Layer | Location | Run |
|---|---|---|
| Backend (unit + API) | `backend/tests/` | `cd backend && pytest` |
| Web (type check) | `frontend/` | `cd frontend && npx tsc -b --noEmit` |
| Mobile (unit) | `mobile/__tests__/` | `cd mobile && npm test` |
| **Web end-to-end (Selenium)** | [`tests/web_selenium/`](web_selenium/README.md) | `cd tests/web_selenium && pytest` |
| **Mobile end-to-end (Appium)** | [`tests/mobile_appium/`](mobile_appium/README.md) | `cd tests/mobile_appium && pytest` (Appium + Android device) |
| **Load test (Locust or k6, 100 users × 1 min)** | [`tests/load_testing/`](load_testing/README.md) | `cd tests/load_testing && ..\..\backend\.venv\Scripts\python load_test.py` |
| **Security review** | [`tests/security_review/`](security_review/README.md) | `cd tests/security_review && ..\..\backend\.venv\Scripts\python security_review.py --gate` |

The end-to-end suites and the load tests start their own backend on test ports with a throwaway database, so your
own servers and data are never touched.

Every tool writes its reports to its own `reports/` folder (git-ignored):

| Tool | Reports |
|---|---|
| End-to-end suites | Excel (Summary with charts, Test Results, Failures, Steps), an HTML page, and screenshots of failures |
| Load test | Excel (Summary with RPS and response times, Endpoints, Timeline, Errors, All requests) and an HTML page |
| k6 | Excel and Markdown |
| Security review | Excel, HTML and Markdown |

`tests/e2e_common/` holds the shared parts:
- `servers.py`: the server runner;
- `api.py`: test-data setup through the API;
- `excel_report.py` and `html_report.py`: the reporters.

Install the tools once, into the backend virtual environment (k6 is installed separately: `winget install k6`):
```
backend\.venv\Scripts\pip install -r tests\requirements-e2e.txt
```

## Continuous integration

`.github/workflows/ci.yml` runs on GitHub Actions:

| Job | When |
|---|---|
| Backend tests, web build, mobile type check + tests | every push and pull request |
| Web end-to-end (Selenium, headless Chrome) | every push and pull request |
| Security review (fails on any Critical finding) | every push and pull request, and weekly |
| Load tests (Locust and k6, 100 users × 1 min) | pushes to `main`, weekly, and on demand |
| Publish all HTML reports to GitHub Pages | `main` only |

Each job uploads its Excel/HTML reports as run artifacts and writes a summary on the run page. To enable Pages, set
the repository's **Settings > Pages > Source** to **GitHub Actions**. The mobile Appium suite is not in CI, because it
needs an Android emulator. See [`mobile_appium/README.md`](mobile_appium/README.md) to run it locally.
