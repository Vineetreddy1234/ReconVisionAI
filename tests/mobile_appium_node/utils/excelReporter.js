const fs = require("fs");
const path = require("path");
const ExcelJS = require("exceljs");

async function generateReport(results, outputPath) {
  fs.mkdirSync(path.dirname(outputPath), { recursive: true });
  const workbook = new ExcelJS.Workbook();
  workbook.creator = "ReconVision AI";
  workbook.created = new Date();

  const total = results.length;
  const passed = results.filter((r) => r.status === "PASSED").length;
  const failed = results.filter((r) => r.status === "FAILED").length;
  const passRate = total > 0 ? ((passed / total) * 100).toFixed(1) + "%" : "0.0%";
  const totalDuration = results.reduce((sum, r) => sum + (r.durationMs || 0), 0);

  // Sheet 1: Summary
  const summary = workbook.addWorksheet("Summary");
  summary.columns = [
    { header: "Metric", key: "metric", width: 28 },
    { header: "Value", key: "value", width: 32 },
  ];
  summary.getRow(1).font = { bold: true };
  summary.addRows([
    { metric: "Application", value: "ReconVision AI Mobile (React Native / Expo)" },
    { metric: "Framework", value: "Node.js + WebDriverIO + Appium (UiAutomator2)" },
    { metric: "Generated At", value: new Date().toISOString() },
    { metric: "Total Tests", value: total },
    { metric: "Passed", value: passed },
    { metric: "Failed", value: failed },
    { metric: "Pass Rate", value: passRate },
    { metric: "Total Duration (ms)", value: totalDuration },
  ]);

  // Sheet 2: By Category
  const byCategory = workbook.addWorksheet("By Category");
  byCategory.columns = [
    { header: "Category", key: "category", width: 32 },
    { header: "Total", key: "total", width: 12 },
    { header: "Passed", key: "passed", width: 12 },
    { header: "Failed", key: "failed", width: 12 },
    { header: "Duration (ms)", key: "durationMs", width: 16 },
  ];
  byCategory.getRow(1).font = { bold: true };

  const grouped = new Map();
  for (const item of results) {
    const key = item.category || "General";
    if (!grouped.has(key)) grouped.set(key, { category: key, total: 0, passed: 0, failed: 0, durationMs: 0 });
    const entry = grouped.get(key);
    entry.total += 1;
    if (item.status === "PASSED") entry.passed += 1;
    else entry.failed += 1;
    entry.durationMs += item.durationMs || 0;
  }
  for (const row of grouped.values()) {
    byCategory.addRow(row);
  }

  // Sheet 3: Test Cases
  const cases = workbook.addWorksheet("Test Cases");
  cases.columns = [
    { header: "Category", key: "category", width: 28 },
    { header: "Test Case", key: "title", width: 48 },
    { header: "Status", key: "status", width: 14 },
    { header: "Duration (ms)", key: "durationMs", width: 15 },
    { header: "Error", key: "error", width: 45 },
    { header: "Timestamp", key: "timestamp", width: 26 },
  ];
  cases.getRow(1).font = { bold: true };
  for (const r of results) {
    cases.addRow(r);
  }

  await workbook.xlsx.writeFile(outputPath);
  return outputPath;
}

module.exports = { generateReport };
