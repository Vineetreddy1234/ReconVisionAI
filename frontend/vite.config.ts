import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

/** Content-Security-Policy for the production build (a <meta> tag; the dev server needs inline scripts
 * for hot reload, so it is not applied there). Scripts only from this origin; API calls only to the
 * configured backend; images from this origin, blob: (authenticated image downloads) and https:
 * (public profile photos). Inline *styles* are allowed because React Flow and React style props use them. */
function contentSecurityPolicy(apiBaseUrl: string): Plugin {
  const api = new URL(apiBaseUrl).origin;
  const policy = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    `connect-src 'self' ${api}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join("; ");
  return {
    name: "reconvision-csp",
    apply: "build",
    transformIndexHtml: (html) =>
      html.replace("<head>", `<head>\n    <meta http-equiv="Content-Security-Policy" content="${policy}" />`),
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  return {
    base: env.VITE_BASE_PATH || "/",
    plugins: [react(), tailwindcss(), contentSecurityPolicy(env.VITE_API_BASE_URL || "http://localhost:8000")],
    server: { port: 5174, strictPort: true },
  };
});
