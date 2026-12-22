# Mobile end-to-end tests (Appium)

Drives the ReconVision AI mobile app on an **Android emulator or phone** through Appium (UiAutomator2)
and writes an **Excel analysis report** for every run, in the same format as the web suite.

The suite starts **its own** backend (port 8002, reachable from the device, throwaway database) and, in
Expo Go mode, its own Metro server (port 8083) pointed at that backend. Your own servers and data are never
touched. Email is switched off for the run; the codes are read from the test backend's log.

## One-time setup

1. **Python packages** (same as the web suite):
   ```
   backend\.venv\Scripts\pip install -r tests\requirements-e2e.txt
   ```
2. **Android:** install Android Studio. Create an emulator (Device Manager), or connect a phone with USB
   debugging on. `adb devices` should list it. Set `ANDROID_HOME` (usually
   `%LOCALAPPDATA%\Android\Sdk`) and add `platform-tools` to PATH.
3. **Java:** Android Studio's bundled JDK works. Set `JAVA_HOME` to it (e.g.
   `C:\Program Files\Android\Android Studio\jbr`).
4. **Appium server and Android driver** (needs Node.js):
   ```
   npm install -g appium
   appium driver install uiautomator2
   ```
5. **The app on the device**, either:
   - **Expo Go** (default, easiest): install Expo Go from the Play Store on the emulator or phone; or
   - **A build of the app (APK):** add `"android": { "package": "com.reconvision.ai" }` to `mobile/app.json`,
     build it (`npx expo run:android` or EAS), then run with `E2E_APP=apk` and `E2E_APK=<path to .apk>`.

## Run

Terminal 1:
```
appium --allow-insecure "*:adb_shell"
```
`adb_shell` lets the suite index the test picture for the photo picker. Without it, the upload test may skip.

Terminal 2:
```
cd tests\mobile_appium
pytest                                   # emulator + Expo Go
```

| Option | How |
|---|---|
| Real phone on the same Wi-Fi | `$env:E2E_DEVICE="phone"; pytest` (uses this PC's Wi-Fi IP; allow ports 8002 and 8083 through the firewall) |
| Specific device | `$env:E2E_UDID="<id from adb devices>"` |
| Installed build instead of Expo Go | `$env:E2E_APP="apk"; $env:E2E_APK="C:\path\app.apk"` (and `E2E_APP_PACKAGE` if different) |
| Appium elsewhere | `$env:E2E_APPIUM_URL="http://host:4723"` |
| Skip tests that need internet | `pytest -m "not network"` |
| Override the host address the device uses | `E2E_DEVICE_HOST` (default `10.0.2.2` on the emulator) |

If the Appium server isn't running, every test is reported as **Skipped** with the reason. The Excel
report is still written.

The first launch in Expo Go builds the app's JavaScript bundle, which can take a few minutes.

## What is tested (5 modules, 26 tests)

| Module | Covers |
|---|---|
| `test_01_auth.py` Authentication | sign-in screen, password eye, 3-step sign-up with live username check, wrong password, sign in with username + log out (with confirmation), 3-step forgot password (unknown email refused) |
| `test_02_home.py` Home | empty state, totals / recent / by status, open from recent |
| `test_03_investigations.py` Investigations | create, search, edit status from More actions, delete with confirmation, every workspace section |
| `test_04_workspace.py` | usernames add / duplicate / remove, source checkboxes, real discovery (`network`), image upload through the photo picker, evidence / correlations / graph, timeline sync, PDF and JSON reports + delete |
| `test_05_profile.py` Profile | details, edit with live username check, change email by code, change password, delete account |

Screens are opened by deep link (`exp://…/--/register` in Expo Go, `reconvision://…` in a build). That avoids
tapping links nested inside text, which Android doesn't expose as separate elements.

## Results

`tests\mobile_appium\reports\`:
- `mobile-e2e-report-<date>-<time>.xlsx`: the same sheets as the web report (Summary with charts,
  Test Results, Failures, Steps).
- `run-<date>-<time>\`: backend and Metro logs, the test database, and `screenshots\` for failures.
