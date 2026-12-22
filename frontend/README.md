# ReconVision AI: Web

React 19 + TypeScript (strict) + Vite + React Router + Tailwind CSS 4 + Lucide React.

```bash
npm install
copy .env.example .env    # optional; macOS/Linux: cp .env.example .env
npm run dev               # http://localhost:5173
npm run typecheck
npm run build
```

`VITE_API_BASE_URL` (default `http://localhost:8000`) is read only in `src/services/api.ts`.

| Path | Purpose |
|------|---------|
| `src/services/api.ts` | The only module that calls the backend (bearer header, clears the token on 401) |
| `src/services/session.ts` | Token storage and change notifications |
| `src/services/auth.ts`, `investigations.ts` | Typed endpoint functions |
| `src/types/` | API contracts mirroring the backend schemas (`api.ts`, `auth.ts`, `investigation.ts`) |
| `src/context/AuthProvider.tsx`, `src/hooks/useAuth.ts` | Centralized auth state: login, register, logout |
| `src/components/RouteGuards.tsx` | `ProtectedRoute` / `PublicOnlyRoute` |
| `src/pages/` | Login, Register, Dashboard, Investigations, Investigation detail |
| `src/hooks/useBackendHealth.ts`, `useApiResource.ts` | Health check; generic load/reload of one resource |
| `src/components/ui/` | Design-system primitives (Button, Card, Badge, PageHeader, StatusIndicator, LoadingState, ErrorState) |
| `src/layouts/AppLayout.tsx`, `AuthLayout.tsx` | App shell (nav and logout); sign-in shell |
| `src/index.css` | Tailwind import and design tokens |
