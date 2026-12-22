"""Run the automated scanners (Bandit, pip-audit, npm audit) and normalise their results."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from checks import BACKEND, FRONTEND, MOBILE, ROOT, Finding

NPM = "npm.cmd" if sys.platform == "win32" else "npm"

# Bandit results reviewed by hand and judged not to be vulnerabilities. A result is only dismissed when the
# test id, the file AND the flagged line's text all match, so a new occurrence elsewhere is still reported.
REVIEWED = [
    ("B105", "app/models/audit.py", "= \"", "Audit event names (e.g. PASSWORD_RESET) are enum labels, not passwords."),
    ("B105", "app/services/audit_service.py", "expired", "The string 'expired' is a token-state label, not a password."),
    ("B105", "app/services/auth_service.py", "RESET_TOKEN", "'password_reset' names a token purpose, not a password."),
    ("B105", "app/services/otp_service.py", "PASSWORD_RESET", "'password_reset' names a one-time-code purpose, not a password."),
    ("B105", "app/core/config.py", "DEVELOPMENT_JWT_SECRET", "The public development default; config.py refuses it outside development (see controls)."),
    ("B101", "app/main.py", "assert isinstance(exc", "Type narrowing in exception handlers registered for that exact type; cannot fail."),
    ("B101", "app/api/similarity.py", "assert", "Type narrowing after an explicit check; not a security decision."),
    ("B101", "app/services/embedding_service.py", "assert", "Type narrowing after an explicit check; not a security decision."),
    ("B310", "app/cv/fetch_models.py", "urlopen", "Fixed https URL to the pinned model file; SHA-256 is verified before use."),
    ("B406", "app/services/pdf_report_service.py", "escape", "xml.sax.saxutils.escape only escapes text for the PDF; no XML is parsed."),
    ("B608", "app/db/inspect_db.py", "SELECT COUNT(*)", "Developer CLI; the table name comes from the app's own metadata, not from input."),
]

SEVERITY = {"LOW": "Low", "MEDIUM": "Medium", "HIGH": "High", "low": "Low", "moderate": "Medium", "high": "High", "critical": "Critical", "info": "Info"}


@dataclass
class ToolRun:
    name: str
    target: str
    status: str  # "ran", "not installed", "failed"
    detail: str = ""


@dataclass
class BanditResult:
    test_id: str
    test_name: str
    severity: str
    confidence: str
    location: str
    code: str
    text: str
    verdict: str  # "Finding" or "Reviewed: not a vulnerability"
    reason: str


@dataclass
class Advisory:
    ecosystem: str
    project: str
    package: str
    version: str
    advisory_id: str
    title: str
    severity: str
    affected_entries: int
    fix: str
    exposure: str
    url: str


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)


def bandit() -> tuple[list[BanditResult], ToolRun]:
    try:
        process = _run([sys.executable, "-m", "bandit", "-r", "app", "-f", "json", "-q"], BACKEND)
        data = json.loads(process.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return [], ToolRun("Bandit (Python code)", "backend/app", "failed", str(error))
    if "results" not in data:
        return [], ToolRun("Bandit (Python code)", "backend/app", "not installed", "pip install bandit")
    results = []
    for item in data["results"]:
        relative = Path(item["filename"]).as_posix().split("backend/")[-1].removeprefix("./")
        code = " ".join(line.split(" ", 1)[-1].strip() for line in item.get("code", "").splitlines()).strip()
        review = next((reason for test, file, needle, reason in REVIEWED
                       if test == item["test_id"] and relative.endswith(file) and needle in code), None)  # fmt: skip
        results.append(BanditResult(
            item["test_id"], item["test_name"], SEVERITY[item["issue_severity"]], item["issue_confidence"].title(),
            f"backend/{relative}:{item['line_number']}", code[:300], item["issue_text"],
            "Reviewed: not a vulnerability" if review else "Finding", review or "",
        ))  # fmt: skip
    reviewed = sum(r.verdict != "Finding" for r in results)
    return results, ToolRun("Bandit (Python code)", "backend/app", "ran", f"{len(results)} results, {reviewed} reviewed as not vulnerabilities")


def pip_audit() -> tuple[list[Advisory], ToolRun]:
    try:
        process = _run([sys.executable, "-m", "pip_audit", "-r", "requirements.txt", "-f", "json", "--progress-spinner", "off"], BACKEND)
        data = json.loads(process.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return [], ToolRun("pip-audit (Python dependencies)", "backend/requirements.txt", "failed", str(error)[:200])
    if "dependencies" not in data:
        return [], ToolRun("pip-audit (Python dependencies)", "backend/requirements.txt", "failed", (process.stderr or "")[-200:])
    advisories = []
    for dependency in data["dependencies"]:
        for vuln in dependency.get("vulns", []):
            advisories.append(Advisory("PyPI", "backend", dependency["name"], dependency["version"], vuln["id"],
                                       (vuln.get("description") or "")[:160], "High", 1, ", ".join(vuln.get("fix_versions", [])) or "none yet",
                                       "Backend runtime", f"https://osv.dev/vulnerability/{vuln['id']}"))  # fmt: skip
    return advisories, ToolRun("pip-audit (Python dependencies)", "backend/requirements.txt", "ran",
                               f"{len(data['dependencies'])} packages checked, {len(advisories)} advisories")  # fmt: skip


def _in_production_tree(project: Path, package: str) -> bool:
    process = _run([NPM, "ls", package, "--all", "--omit=dev", "--json"], project)
    try:
        return bool(json.loads(process.stdout or "{}").get("dependencies"))
    except ValueError:
        return True  # unknown: assume it ships


def npm_audit(project: Path) -> tuple[list[Advisory], ToolRun]:
    name = project.name
    if not shutil.which(NPM):
        return [], ToolRun(f"npm audit ({name})", f"{name}/package-lock.json", "not installed", "Node.js/npm not found")
    process = _run([NPM, "audit", "--json"], project)
    try:
        data = json.loads(process.stdout or "{}")
    except ValueError:
        return [], ToolRun(f"npm audit ({name})", f"{name}/package-lock.json", "failed", (process.stderr or "")[-200:])
    # npm lists every package on the path to a vulnerable one; group by the advisory itself.
    grouped: dict[str, dict] = {}
    for package, entry in data.get("vulnerabilities", {}).items():
        for via in entry.get("via", []):
            if isinstance(via, dict):
                item = grouped.setdefault(str(via.get("source") or via.get("url")), {"via": via, "entries": set()})
                item["entries"].add(package)
    for item in grouped.values():
        for package, entry in data.get("vulnerabilities", {}).items():
            if any(isinstance(v, str) and v == item["via"]["name"] for v in entry.get("via", [])):
                item["entries"].add(package)
    advisories = []
    for item in grouped.values():
        via = item["via"]
        package = via["name"]
        fix = data["vulnerabilities"].get(package, {}).get("fixAvailable")
        fix_text = "yes (npm audit fix)" if fix is True else (f"{fix['name']}@{fix['version']} (breaking)" if isinstance(fix, dict) else "no fix yet")
        exposure = "Production dependency tree" if _in_production_tree(project, package) else "Dev/test tooling only"
        advisories.append(Advisory("npm", name, package, via.get("range", ""), str(via.get("source", "")), via.get("title", ""),
                                   SEVERITY.get(via.get("severity", "info"), "Info"), len(item["entries"]), fix_text, exposure,
                                   via.get("url", "")))  # fmt: skip
    counts = data.get("metadata", {}).get("vulnerabilities", {})
    return advisories, ToolRun(f"npm audit ({name})", f"{name}/package-lock.json", "ran",
                               f"{len(advisories)} unique advisories ({counts.get('total', 0)} package entries affected)")  # fmt: skip


def advisory_findings(advisories: list[Advisory]) -> list[Finding]:
    findings = []
    for a in advisories:
        findings.append(Finding(
            f"DEP-{a.ecosystem.upper()}-{a.advisory_id or a.package}",
            a.title if a.title.lower().startswith(a.package.lower()) else f"{a.package}: {a.title}", a.severity, "Vulnerable dependency",
            f"{a.project} ({a.ecosystem})", f"{a.package} {a.version}; reaches {a.affected_entries} package entries; {a.exposure.lower()}.",
            "Depends on how the package is used: see the advisory." + (" It is only used by development/test tools, not shipped to users."
                                                                         if a.exposure.startswith("Dev") else ""),
            f"Upgrade when a compatible fix exists (npm suggests: {a.fix}). For Expo apps, move to the next Expo SDK rather than "
            "forcing a package downgrade." if a.ecosystem == "npm" else f"Upgrade to {a.fix}.",
            source=f"{'npm audit' if a.ecosystem == 'npm' else 'pip-audit'}", references=[a.url] if a.url else [],
        ))  # fmt: skip
    return findings


def bandit_findings(results: list[BanditResult]) -> list[Finding]:
    return [Finding(f"SAST-{r.test_id}", f"{r.test_name}: {r.text}", r.severity, "Static analysis", r.location, r.code,
                    f"Bandit {r.severity.lower()} severity, {r.confidence.lower()} confidence.", "Review and fix, or record why it is safe in scanners.REVIEWED.",
                    source="Bandit") for r in results if r.verdict == "Finding"]  # fmt: skip


def run_all() -> dict:
    bandit_results, bandit_run = bandit()
    python_advisories, pip_run = pip_audit()
    web_advisories, web_run = npm_audit(FRONTEND)
    mobile_advisories, mobile_run = npm_audit(MOBILE)
    advisories = python_advisories + web_advisories + mobile_advisories
    return {
        "bandit": bandit_results,
        "advisories": advisories,
        "tools": [bandit_run, pip_run, web_run, mobile_run],
        "findings": bandit_findings(bandit_results) + advisory_findings(advisories),
        "root": ROOT,
    }
