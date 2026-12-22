# ReconVision AI: Mobile

React Native + Expo (SDK 57) + Expo Router + expo-secure-store + TypeScript (strict).

```bash
npm install
copy .env.example .env    # macOS/Linux: cp .env.example .env
npx expo start            # w = web, a = Android emulator, or scan the QR code with Expo Go
npm run typecheck
npm test                  # jest-expo + @testing-library/react-native
npm run lint              # expo lint (eslint-config-expo)
npx expo-doctor
```

## Backend URL

Resolved in `constants/config.ts`, in this order:

1. `EXPO_PUBLIC_API_BASE_URL`, if set. It must be **reachable from the device**:
   - Expo web / iOS simulator: `http://localhost:8000`
   - Android emulator: `http://10.0.2.2:8000`
   - Physical phone: `http://<your-PC-LAN-IP>:8000` (run uvicorn with `--host 0.0.0.0`)
2. Development builds only: the machine running Expo, on port 8000.
3. Otherwise the app shows a configuration error. It never silently falls back to localhost.

## Layout

| Path | Purpose |
|------|---------|
| `app/_layout.tsx` | Auth provider; mounts the navigators once the session is restored |
| `app/index.tsx` | Entry: splash, then Home or Login (Retry if the backend is unreachable) |
| `app/login.tsx`, `app/register.tsx` | Sign in / 3-step create account (same wording and flow as the web) |
| `app/(app)/_layout.tsx` | Protected bottom tabs (Home / Investigations / Settings); redirects to Login when signed out |
| `app/(app)/home.tsx` | Welcome, Investigations shortcut, backend status |
| `app/(app)/investigations/index.tsx`, `new.tsx` | List (search, pull-to-refresh, delete) / create, then straight into the new workspace |
| `app/(app)/investigations/[id]/_layout.tsx` | Workspace: loads the investigation, header (status, More: Edit / Delete), section tabs in the web's order |
| `app/(app)/investigations/[id]/index.tsx` | Overview (as on the web) and the Edit form |
| `app/(app)/investigations/[id]/osint.tsx` | Usernames & OSINT: add/remove usernames, Run OSINT Discovery, source status, discovered profiles (FlatList) |
| `app/(app)/investigations/[id]/images.tsx` | Images & Faces: upload (device photo picker), images with processing state and face counts, viewer, delete, profile matching |
| `app/(app)/investigations/[id]/analysis.tsx` | Analysis: Evidence / Correlations / Graph views (`?view=`; `&node=<node id>` selects a graph node) |
| `app/(app)/investigations/[id]/timeline.tsx` | Investigation Timeline: the backend's events newest first, categories/period filters, Load more, Sync Timeline, Show in graph |
| `app/(app)/investigations/[id]/reports.tsx` | Reports: generate (PDF / JSON / XLSX / CSV package), list, download (web: browser download; native: cache file + share sheet), delete |
| `app/(app)/investigations/[id]/[section].tsx` | Sections not on mobile yet (Audit Log); a phase adds its own route file, which takes precedence |
| `components/reports/ReportItems.tsx` | Format selector and report row |
| `components/graph/` | `InvestigationGraph` (the web's layered layout, SVG edges, pan/zoom/fit, type toggles, browse list), `GraphDetailSheet`, `graphModel` |
| `components/timeline/TimelineEvent.tsx` | One timeline event (time, title, entity, More/Less, Show in graph) |
| `components/analysis/` | `EvidencePanel` (Rebuild now, filters, provenance, review), `CorrelationPanel` (potential correlations, details, review), `ReviewControls` (Accept / Dismiss / Mark Unreviewed, filters) |
| `hooks/usePagedList.ts` | Backend-paginated lists: first page via `useApiResource`, "Load more" by offset |
| `components/images/` | `ImageUpload` (picker, multipart upload, retry after a network failure), `ImageCard` (+ `ProtectedImage`, processing status), `ImageViewer` (+ `FaceOverlay`: the backend's face boxes) |
| `components/images/ProfileMatching.tsx` | "Match with discovered profiles": asks the backend (`POST /profile-matches`) and shows per image every account with its result; results kept for the session per exact image set, discarded on upload/delete |
| `hooks/useProtectedImage.ts` | Owner-only image files: native loader with the bearer header; Expo web via a short-lived object URL |
| `components/osint/` | `UsernameSection`, `DiscoveryPanel` (sources, run, per-source status), `ProfileCard`, `ProfileSheet` (details; opens https profile URLs only), `ProfileMatchStatus` (the backend's match result in words), `profiles.ts` (the one ordering: matches, no match, not compared; exact before similar) |
| `services/investigations.ts`, `services/inputs.ts`, `services/osint.ts`, `services/images.ts`, `services/correlations.ts`, `services/graph.ts`, `services/reports.ts` | Every investigation, username and discovery call (same routes as the web); route ids are parsed before any request |
| `context/workspaceContext.ts` | The open investigation, its usernames and discovery totals, and `refresh()` for the workspace |
| `constants/workspace.ts` | Workspace sections (order and labels from the web) |
| `app/(app)/settings.tsx` | Account details, backend URL, version, Log out |
| `constants/config.ts` | Backend URL resolution, API prefix, request timeout |
| `services/api.ts` | The only module that calls the backend and reads the token (JSON, multipart, blobs, authorized image sources; timeout; clears the token on 401) |
| `utils/errors.ts` | `ApiError` and the single error normalizer (validation labels, 429 Retry-After, generic 5xx) |
| `services/session.ts` | Token in iOS Keychain / Android Keystore (`expo-secure-store`); localStorage on Expo web only |
| `context/AuthProvider.tsx`, `hooks/useAuth.ts` | Centralized auth state (restore, login, register, logout, expiry) |
| `components/ui.tsx` | Keyboard-safe `Screen` (optional pull-to-refresh), form fields, buttons, notices, loading/empty states, bottom `Sheet` / `ConfirmSheet` |
| `hooks/useApiResource.ts` | One API resource: loading/error/data; `reload()` joins a request already in flight; a failed reload keeps the data shown |
| `components/auth/BrandHeader.tsx` | Logo, name and tagline |
| `types/` | API contracts (identical to `frontend/src/types`) |
| `__tests__/` | Auth flow, investigations (list, create, workspace, navigation), API client, error normalization, secure storage |

Use `npx expo install <pkg>` to add packages, so that versions match the SDK.

## Security notes

- The session token lives in the iOS Keychain / Android Keystore (`expo-secure-store`); only `services/api.ts`
  sends it. Expo web (development only) keeps it in `localStorage`.
- Every request goes through `services/api.ts` (no other `fetch`); the backend decides access (another user's
  records are 404). Route ids are validated before any request.
- Permissions are minimal: Android requests only `INTERNET` (storage, camera, microphone, overlay and vibration are
  blocked in `app.json`); iOS asks only for the photo library. No Face ID usage string.
- Only `EXPO_PUBLIC_API_BASE_URL` is public configuration. Never put backend secrets (JWT key, GitHub token,
  database credentials) in `EXPO_PUBLIC_*` variables: they are bundled into the app.
- `__tests__/hardening.test.tsx` checks these rules (and scans the whole source) on every test run.
