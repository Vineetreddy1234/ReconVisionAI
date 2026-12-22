const fs = require("fs");
const path = require("path");

function generateHtmlReport(results, outputPath) {
  fs.mkdirSync(path.dirname(outputPath), { recursive: true });
  const total = results.length;
  const passed = results.filter((r) => r.status === "PASSED").length;
  const failed = results.filter((r) => r.status === "FAILED").length;
  const rows = results
    .map(
      (r) =>
        `<tr><td>${escapeHtml(r.category)}</td><td>${escapeHtml(r.title)}</td><td class="${r.status === "PASSED" ? "pass" : "fail"}">${r.status}</td><td>${r.durationMs} ms</td><td>${escapeHtml(r.error || "-")}</td></tr>`,
    )
    .join("\n");

  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>ReconVision AI — Mobile Appium E2E Report (Node.js)</title>
<style>
  body { font-family: Inter, system-ui, sans-serif; background: #0a0a0b; color: #f4f4f5; margin: 0; padding: 32px; }
  h1 { margin: 0 0 8px; font-size: 22px; }
  .sub { color: #a1a1aa; font-size: 13px; margin-bottom: 24px; }
  .cards { display: flex; gap: 16px; margin-bottom: 24px; }
  .card { background: #17171a; border: 1px solid #27272b; border-radius: 10px; padding: 14px 18px; min-width: 140px; }
  .card .label { font-size: 12px; color: #a1a1aa; }
  .card .val { font-size: 22px; font-weight: 700; margin-top: 4px; }
  table { width: 100%; border-collapse: collapse; background: #121214; border: 1px solid #27272b; }
  th, td { padding: 10px 12px; border-bottom: 1px solid #27272b; font-size: 13px; text-align: left; }
  th { background: #17171a; color: #a1a1aa; }
  .pass { color: #34d399; font-weight: 600; }
  .fail { color: #f87171; font-weight: 600; }
</style>
</head>
<body>
  <h1>ReconVision AI — Mobile Appium E2E Report (Node.js)</h1>
  <div class="sub">Generated ${new Date().toISOString()}</div>
  <div class="cards">
    <div class="card"><div class="label">Total</div><div class="val">${total}</div></div>
    <div class="card"><div class="label">Passed</div><div class="val" style="color:#34d399">${passed}</div></div>
    <div class="card"><div class="label">Failed</div><div class="val" style="color:#f87171">${failed}</div></div>
  </div>
  <table>
    <thead><tr><th>Category</th><th>Test Case</th><th>Status</th><th>Duration</th><th>Error</th></tr></thead>
    <tbody>${rows}</tbody>
  </table>
</body>
</html>`;
  fs.writeFileSync(outputPath, html, "utf8");
  return outputPath;
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

module.exports = { generateHtmlReport };
