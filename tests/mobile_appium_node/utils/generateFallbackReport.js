const path = require("path");
const { generateReport } = require("../utils/excelReporter");
const { generateHtmlReport } = require("../utils/htmlReportGenerator");

const REPORTS_DIR = path.join(__dirname, "..", "reports");

(async () => {
  const fallback = [
    {
      category: "Appium Session",
      title: "Connect to Android device / emulator",
      status: "FAILED",
      durationMs: 10,
      error: "Appium server not running or no Android device attached",
      timestamp: new Date().toISOString(),
    },
  ];
  await generateReport(fallback, path.join(REPORTS_DIR, "mobile-node-e2e-report.xlsx"));
  generateHtmlReport(fallback, path.join(REPORTS_DIR, "execution-report.html"));
})();
