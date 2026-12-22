# Mobile E2E Tests (Node.js + WebDriverIO + Appium)

Separate Node.js Appium automation suite for the **ReconVision AI** mobile app (`mobile/`), with automated **Excel (`.xlsx`)** and **HTML** reporting.

## Setup

```bash
cd tests/mobile_appium_node
npm install
```

Make sure Appium 2 + UiAutomator2 are installed globally and an Android emulator or device is connected (`adb devices`):

```bash
npm install -g appium
appium driver install uiautomator2
appium --allow-insecure "*:adb_shell"
```

## Run

```bash
cd tests/mobile_appium_node
npm test
```

Optional environment variables:
- `E2E_APP=apk` and `E2E_APK=C:\path\to\app.apk` (defaults to Expo Go `host.exp.exponent`)
- `E2E_UDID=<device_id>`
- `E2E_APPIUM_HOST` / `E2E_APPIUM_PORT` (defaults to `127.0.0.1:4723`)

## Reports

Generated automatically in `tests/mobile_appium_node/reports/`:
- `mobile-node-e2e-report.xlsx` (`Summary`, `By Category`, and `Test Cases` sheets)
- `execution-report.html`
