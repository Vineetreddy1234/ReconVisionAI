"""pytest plugin: an Excel (.xlsx) analysis report of an end-to-end run.

Sheets: Summary (run details, totals, pass rate, per-module table, charts, slowest tests),
Test Results (one row per test, filterable), Failures (reason + trace + screenshot) and Steps (what each
test did, recorded with the `step` fixture). Register it from a suite's conftest:

    report = ExcelReport(suite="Web (Selenium)", out_dir=..., environment={...})
    config.pluginmanager.register(report, "excel-report")
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .html_report import e2e_html, step_summary

STEPS_KEY = pytest.StashKey[list[str]]()

PASSED, FAILED, ERROR, SKIPPED = "Passed", "Failed", "Error", "Skipped"
STATUS_FILL = {
    PASSED: PatternFill("solid", fgColor="C6EFCE"),
    FAILED: PatternFill("solid", fgColor="FFC7CE"),
    ERROR: PatternFill("solid", fgColor="F8CBAD"),
    SKIPPED: PatternFill("solid", fgColor="FFEB9C"),
}
STATUS_FONT = {PASSED: "006100", FAILED: "9C0006", ERROR: "833C0B", SKIPPED: "9C5700"}
HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color="111827")
THIN = Side(style="thin", color="D1D5DB")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")


@dataclass
class Result:
    number: int
    nodeid: str
    module: str
    name: str
    description: str
    status: str = PASSED
    duration: float = 0.0
    message: str = ""
    details: str = ""
    screenshot: str = ""
    steps: list[str] = field(default_factory=list)
    started: datetime = field(default_factory=datetime.now)


def _first_line(text: str | None) -> str:
    return (text or "").strip().splitlines()[0].strip() if (text or "").strip() else ""


def _humanize(name: str) -> str:
    name = re.sub(r"^test_(\d+_)?", "", name.split("[")[0])
    return name.replace("_", " ").capitalize()


def _clean(text: str, limit: int) -> str:
    text = re.sub(r"\x1b\[[0-9;]*m", "", text or "")  # ANSI colours from pytest
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)  # characters Excel rejects
    return text if len(text) <= limit else text[: limit - 15] + "\n... (trimmed)"


class ExcelReport:
    def __init__(self, suite: str, out_dir: Path, environment: dict[str, str]) -> None:
        self.suite = suite
        self.out_dir = out_dir
        self.environment = environment
        self.results: dict[str, Result] = {}
        self.started = datetime.now()
        self._clock = time.monotonic()
        self.path: Path | None = None

    # --- pytest hooks --------------------------------------------------------------------------------

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item: pytest.Item) -> None:
        item.stash[STEPS_KEY] = []

    # Outermost wrapper (tryfirst): its code after `yield` runs last, after a suite saved a failure screenshot.
    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_runtest_makereport(self, item: pytest.Item, call: pytest.CallInfo):  # noqa: ANN201
        outcome = yield
        report: pytest.TestReport = outcome.get_result()
        result = self.results.get(item.nodeid)
        if result is None:
            module = getattr(item, "module", None)
            function = getattr(item, "function", None)
            result = self.results[item.nodeid] = Result(
                number=len(self.results) + 1,
                nodeid=item.nodeid,
                module=_first_line(getattr(module, "__doc__", "")) or item.nodeid.split("::")[0],
                name=item.name,
                description=_first_line(getattr(function, "__doc__", "")) or _humanize(item.name),
            )
        result.duration += report.duration
        result.steps = list(item.stash.get(STEPS_KEY, []))
        for name, value in item.user_properties:
            if name == "screenshot":
                result.screenshot = str(value)

        if report.skipped and result.status == PASSED:
            result.status = SKIPPED
            reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else str(report.longrepr)
            result.message = reason.removeprefix("Skipped: ")
        elif report.failed and result.status in (PASSED, SKIPPED):
            result.status = FAILED if report.when == "call" else ERROR
            crash = getattr(report.longrepr, "reprcrash", None)
            result.message = (crash.message if crash else str(report.longrepr).splitlines()[-1]).strip()
            if report.when != "call":
                result.message = f"[{report.when}] {result.message}"
            result.details = str(report.longrepr)

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        if not self.results:
            return
        self.out_dir.mkdir(parents=True, exist_ok=True)
        stamp = self.started.strftime("%Y%m%d-%H%M%S")
        self.path = self.out_dir / f"{self.suite.split()[0].lower()}-e2e-report-{stamp}.xlsx"
        elapsed = time.monotonic() - self._clock
        self.write(self.path, elapsed)
        results = sorted(self.results.values(), key=lambda r: r.number)
        e2e_html(self.path.with_suffix(".html"), self.suite, self.environment, results, elapsed)
        step_summary(self.markdown(results, elapsed))

    def markdown(self, results: list[Result], elapsed: float) -> str:
        counts = {s: sum(r.status == s for r in results) for s in (PASSED, FAILED, ERROR, SKIPPED)}
        verdict = "PASSED" if counts[FAILED] + counts[ERROR] == 0 else "FAILED"
        lines = [f"## {self.suite} end-to-end tests: {verdict}", "",
                 "| Total | Passed | Failed | Errors | Skipped | Duration |", "|---|---|---|---|---|---|",
                 f"| {len(results)} | {counts[PASSED]} | {counts[FAILED]} | {counts[ERROR]} | {counts[SKIPPED]} | {elapsed:.0f} s |"]  # fmt: skip
        failed = [r for r in results if r.status in (FAILED, ERROR)]
        if failed:
            lines += ["", "**Failures**", "", *[f"- {r.module}: {r.description} - {r.message[:160]}" for r in failed]]
        return "\n".join(lines) + "\n"

    def pytest_terminal_summary(self, terminalreporter) -> None:  # noqa: ANN001
        if self.path:
            terminalreporter.write_sep("=", f"Excel report: {self.path}")
            terminalreporter.write_sep("=", f"HTML report:  {self.path.with_suffix('.html')}")

    # --- workbook --------------------------------------------------------------------------------------

    def write(self, path: Path, elapsed: float) -> None:
        results = sorted(self.results.values(), key=lambda r: r.number)
        workbook = Workbook()
        self._summary(workbook.active, results, elapsed)
        self._results(workbook.create_sheet("Test Results"), results)
        self._failures(workbook.create_sheet("Failures"), [r for r in results if r.status in (FAILED, ERROR)])
        self._steps(workbook.create_sheet("Steps"), results)
        workbook.save(path)

    def _summary(self, sheet: Worksheet, results: list[Result], elapsed: float) -> None:
        sheet.title = "Summary"
        counts = {status: sum(r.status == status for r in results) for status in (PASSED, FAILED, ERROR, SKIPPED)}
        executed = len(results) - counts[SKIPPED]
        pass_rate = counts[PASSED] / executed if executed else 0.0

        sheet["A1"] = f"ReconVision AI - {self.suite} end-to-end test report"
        sheet["A1"].font = TITLE_FONT
        sheet["A2"] = "PASSED" if counts[FAILED] + counts[ERROR] == 0 else "FAILED"
        sheet["A2"].font = Font(bold=True, size=13, color="006100" if sheet["A2"].value == "PASSED" else "9C0006")

        row = 4
        info = {
            "Suite": self.suite,
            "Started": self.started.strftime("%Y-%m-%d %H:%M:%S"),
            "Duration": f"{elapsed:.1f} s",
            **self.environment,
        }
        for key, value in info.items():
            sheet.cell(row, 1, key).font = Font(bold=True)
            sheet.cell(row, 2, value)
            row += 1

        row += 1
        kpis = [("Total", len(results)), (PASSED, counts[PASSED]), (FAILED, counts[FAILED]), (ERROR, counts[ERROR]),
                (SKIPPED, counts[SKIPPED]), ("Pass rate", pass_rate)]  # fmt: skip
        for column, (label, value) in enumerate(kpis, start=1):
            head = sheet.cell(row, column, label)
            head.font, head.fill, head.alignment, head.border = HEADER_FONT, HEADER_FILL, Alignment(horizontal="center"), BORDER
            cell = sheet.cell(row + 1, column, value)
            cell.font = Font(bold=True, size=14, color=STATUS_FONT.get(label, "111827"))
            cell.alignment, cell.border = Alignment(horizontal="center"), BORDER
            if label in STATUS_FILL:
                cell.fill = STATUS_FILL[label]
            if label == "Pass rate":
                cell.number_format = "0.0%"
        status_row = row
        row += 3

        # Per module: counts, pass rate and time (the data behind the bar chart).
        modules: dict[str, list[Result]] = {}
        for result in results:
            modules.setdefault(result.module, []).append(result)
        headers = ["Module", "Tests", PASSED, FAILED, ERROR, SKIPPED, "Pass rate", "Time (s)"]
        self._header(sheet, row, headers)
        first = row + 1
        for name, items in modules.items():
            row += 1
            ran = len(items) - sum(r.status == SKIPPED for r in items)
            values = [name, len(items), *(sum(r.status == s for r in items) for s in (PASSED, FAILED, ERROR, SKIPPED)),
                      (sum(r.status == PASSED for r in items) / ran) if ran else 0.0, round(sum(r.duration for r in items), 1)]  # fmt: skip
            for column, value in enumerate(values, start=1):
                cell = sheet.cell(row, column, value)
                cell.border = BORDER
                if column == 7:
                    cell.number_format = "0%"
            failed_here = values[3] + values[4]
            sheet.cell(row, 1).fill = STATUS_FILL[FAILED if failed_here else PASSED]
        last = row

        # Status pie (Passed / Failed / Error / Skipped from the KPI row).
        pie = PieChart()
        pie.title = "Results by status"
        pie.add_data(Reference(sheet, min_col=2, max_col=5, min_row=status_row + 1), from_rows=True, titles_from_data=False)
        pie.set_categories(Reference(sheet, min_col=2, max_col=5, min_row=status_row))
        pie.dataLabels = DataLabelList()
        pie.dataLabels.showVal = True
        pie.height, pie.width = 7.5, 11
        sheet.add_chart(pie, "K3")

        bar = BarChart()
        bar.type, bar.grouping, bar.overlap = "bar", "stacked", 100
        bar.title = "Results by module"
        bar.add_data(Reference(sheet, min_col=3, max_col=6, min_row=first - 1, max_row=last), titles_from_data=True)
        bar.set_categories(Reference(sheet, min_col=1, min_row=first, max_row=last))
        bar.height, bar.width = max(7.5, 1.1 * (last - first + 1) + 3), 16
        sheet.add_chart(bar, "K19")

        row += 2
        sheet.cell(row, 1, "Slowest tests").font = Font(bold=True, size=12)
        row += 1
        self._header(sheet, row, ["Test", "Module", "Time (s)", "Status"])
        for result in sorted(results, key=lambda r: r.duration, reverse=True)[:8]:
            row += 1
            for column, value in enumerate([result.description, result.module, round(result.duration, 2), result.status], start=1):
                sheet.cell(row, column, value).border = BORDER
            sheet.cell(row, 4).fill = STATUS_FILL[result.status]

        for column, width in zip("ABCDEFGH", (34, 22, 10, 10, 10, 10, 11, 10), strict=True):
            sheet.column_dimensions[column].width = width

    def _results(self, sheet: Worksheet, results: list[Result]) -> None:
        headers = ["#", "Module", "Test case", "Status", "Time (s)", "Steps", "Failure reason", "Screenshot", "Test ID"]
        self._header(sheet, 1, headers)
        for row, result in enumerate(results, start=2):
            values = [result.number, result.module, result.description, result.status, round(result.duration, 2),
                      len(result.steps), _clean(result.message, 1000), "", result.nodeid]  # fmt: skip
            for column, value in enumerate(values, start=1):
                cell = sheet.cell(row, column, value)
                cell.border, cell.alignment = BORDER, WRAP
            status = sheet.cell(row, 4)
            status.fill, status.font = STATUS_FILL[result.status], Font(bold=True, color=STATUS_FONT[result.status])
            if result.screenshot:
                link = sheet.cell(row, 8, "Open")
                link.hyperlink, link.style = result.screenshot, "Hyperlink"
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(results) + 1}"
        for column, width in zip("ABCDEFGHI", (5, 22, 52, 10, 9, 7, 60, 11, 60), strict=True):
            sheet.column_dimensions[column].width = width

    def _failures(self, sheet: Worksheet, failures: list[Result]) -> None:
        headers = ["#", "Module", "Test case", "Status", "Failure reason", "Last steps", "Details", "Screenshot"]
        self._header(sheet, 1, headers)
        if not failures:
            sheet.cell(2, 1, "No failures.").font = Font(italic=True, color="006100")
        for row, result in enumerate(failures, start=2):
            values = [result.number, result.module, result.description, result.status, _clean(result.message, 2000),
                      "\n".join(result.steps[-5:]), _clean(result.details, 30000), ""]  # fmt: skip
            for column, value in enumerate(values, start=1):
                cell = sheet.cell(row, column, value)
                cell.border, cell.alignment = BORDER, WRAP
            sheet.cell(row, 4).fill = STATUS_FILL[result.status]
            if result.screenshot:
                link = sheet.cell(row, 8, "Open")
                link.hyperlink, link.style = result.screenshot, "Hyperlink"
        sheet.freeze_panes = "A2"
        for column, width in zip("ABCDEFGH", (5, 20, 42, 9, 55, 45, 90, 11), strict=True):
            sheet.column_dimensions[column].width = width

    def _steps(self, sheet: Worksheet, results: list[Result]) -> None:
        self._header(sheet, 1, ["#", "Test case", "Step", "Action", "Test status"])
        row = 1
        for result in results:
            for number, text in enumerate(result.steps or ["(no steps recorded)"], start=1):
                row += 1
                for column, value in enumerate([result.number, result.description, number, text, result.status], start=1):
                    cell = sheet.cell(row, column, value)
                    cell.border, cell.alignment = BORDER, WRAP
                sheet.cell(row, 5).fill = STATUS_FILL[result.status]
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:E{max(row, 2)}"
        for column, width in zip("ABCDE", (5, 48, 6, 80, 11), strict=True):
            sheet.column_dimensions[column].width = width

    @staticmethod
    def _header(sheet: Worksheet, row: int, headers: list[str]) -> None:
        for column, text in enumerate(headers, start=1):
            cell = sheet.cell(row, column, text)
            cell.font, cell.fill, cell.border = HEADER_FONT, HEADER_FILL, BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


@pytest.fixture
def step(request: pytest.FixtureRequest):  # noqa: ANN201
    """Record what the test does, in plain words; each call becomes a row on the report's Steps sheet."""

    def record(text: str) -> None:
        request.node.stash.setdefault(STEPS_KEY, []).append(text)

    return record
