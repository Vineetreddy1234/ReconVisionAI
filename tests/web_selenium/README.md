# Web end-to-end tests (Selenium)

Drives the ReconVision AI web app in Chrome (or Edge) through the whole application and writes an
**Excel analysis report** for every run.

The suite starts **its own** backend (port 8002) and web app (port 5175) with a throwaway database and
storage folder, so your own servers (8000 / 5173) and data are never touched. Email is switched off for
the run; the 6-digit codes are read from the test backend's log.

## One-time setup

```
cd "C:\Users\User\Desktop\ReconVision Al"
backend\.venv\Scripts\activate
pip install -r tests\requirements-e2e.txt
```

Chrome must be installed. Selenium downloads the matching driver by itself.

## Run

```
cd tests\web_selenium
pytest                          # headless Chrome, all modules
```

| Option | How |
|---|---|
| Watch the browser | `$env:E2E_HEADLESS="0"; pytest` |
| Use Edge | `$env:E2E_BROWSER="edge"; pytest` |
| One module | `pytest test_01_auth.py` |
| One test | `pytest -k forgot_password` |
| Skip tests that need internet | `pytest -m "not network"` |
| Face detection checks | `$env:E2E_FACE_IMAGE="C:\path\authorized-photo.jpg"; pytest` (skipped otherwise) |
| Other ports | `E2E_BACKEND_PORT`, `E2E_WEB_PORT` |

A full run takes about 10-12 minutes.

## What is tested (8 modules, 47 tests)

| Module | Covers |
|---|---|
| `test_01_auth.py` Authentication | sign-in page, password eye, 3-step sign-up (live username check, wrong code, existing email), sign in with email/username, wrong password, log out, 3-step forgot password (unknown email refused) |
| `test_02_dashboard.py` Dashboard | empty state, totals / recent / by status, View all and sidebar navigation |
| `test_03_investigations.py` Investigations | create, create disabled without a name, search, edit name/description/status, delete from list (cancel + confirm) and from the page, overview cards |
| `test_04_usernames_osint.py` Usernames & OSINT | add (lower-cased), duplicate and invalid usernames, remove with confirmation, source checkboxes, real discovery for `octocat` on GitHub (`network`), closed investigation |
| `test_05_images.py` Images & Faces | empty tab, upload → view faces → profile matching → delete, duplicate upload, face detection (optional) |
| `test_06_analysis_timeline_reports.py` | evidence rebuild + filter, correlations and graph views, timeline sync + filter, PDF and JSON reports + delete, audit log paging |
| `test_07_profile.py` Profile | details, edit with live username check, change email by code, change password (old one refused), wrong current password, delete account |
| `test_08_security.py` Access control | protected pages, signed-in users skip auth pages, unknown pages, another account's investigation is not found, tampered session, reload keeps the session |

Uploads use a synthetic picture generated at run time (no people), per the project's dataset rules.
OSINT runs search **GitHub only** (no LinkedIn), so test runs don't spend your SerpApi quota.

## Results

Everything is written to `tests\web_selenium\reports\`:

- `web-e2e-report-<date>-<time>.xlsx`: the Excel analysis report.
  - **Summary:** pass/fail verdict, run details, totals and pass rate, a table per module, a status pie chart, a per-module bar chart and the slowest tests.
  - **Test Results:** one filterable row per test, with status colours, duration, steps count, failure reason and a screenshot link.
  - **Failures:** reason, last steps and full details for each failed test.
  - **Steps:** every action each test performed, in order.
- `run-<date>-<time>\`: the test backend and web logs, the test database, and `screenshots\` for failures.

The `reports` folder is git-ignored.
