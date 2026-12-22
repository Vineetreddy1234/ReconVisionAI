"""Start an isolated backend (and the web app) for an end-to-end run, and read the emailed codes.

Everything runs on its own ports with a throwaway database and storage folder inside the run's report
folder, so the developer's own servers (8000 / 5173 / 8081) and data are never touched. SMTP is switched
off: the backend then writes each email (with its 6-digit code) to its log, which `email_code()` reads.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
MOBILE_DIR = ROOT / "mobile"
IS_WINDOWS = sys.platform == "win32"
# Start each server in its own process group on Linux/macOS, so stopping it also stops what it launched.
GROUP = {} if IS_WINDOWS else {"start_new_session": True}


def backend_python() -> str:
    venv = BACKEND_DIR / ".venv" / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
    return str(venv) if venv.exists() else sys.executable


def lan_ip() -> str:
    """This computer's address on the local network (what a phone on the same Wi-Fi can reach)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))  # no packet is sent; this only picks the outgoing interface
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def port_in_use(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_for(url: str, timeout: float, process: subprocess.Popen | None = None, log: Path | None = None) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            tail = log.read_text(encoding="utf-8", errors="replace")[-3000:] if log and log.exists() else ""
            raise RuntimeError(f"process for {url} exited early (code {process.returncode})\n{tail}")
        try:
            with urllib.request.urlopen(url, timeout=3):
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"{url} did not answer within {timeout:.0f}s")


def stop(process: subprocess.Popen | None) -> None:
    """Stop a started server and everything it launched (npx -> node -> vite, uvicorn workers)."""
    if process is None or process.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        import signal  # noqa: PLC0415

        try:
            os.killpg(process.pid, signal.SIGTERM)  # each server runs in its own process group (see GROUP)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()


@dataclass
class Servers:
    run_dir: Path
    backend_port: int = int(os.environ.get("E2E_BACKEND_PORT", "8002"))
    web_port: int = int(os.environ.get("E2E_WEB_PORT", "5175"))
    expo_port: int = int(os.environ.get("E2E_EXPO_PORT", "8083"))
    backend_host: str = "127.0.0.1"
    processes: list[subprocess.Popen] = field(default_factory=list)

    @property
    def backend_log(self) -> Path:
        return self.run_dir / "backend.log"

    @property
    def api_url(self) -> str:
        return f"http://localhost:{self.backend_port}"

    @property
    def direct_api_url(self) -> str:
        """For test code talking to the API itself: 127.0.0.1 avoids "localhost" trying IPv6 first (the backend
        listens on IPv4), which costs ~2 s per request under some network stacks (e.g. Locust/gevent)."""
        return f"http://127.0.0.1:{self.backend_port}"

    @property
    def web_url(self) -> str:
        return f"http://localhost:{self.web_port}"

    def start_backend(self, extra_origins: list[str] | None = None) -> None:
        for port in (self.backend_port,):
            if port_in_use(port):
                raise RuntimeError(f"port {port} is busy: stop whatever uses it or set E2E_BACKEND_PORT")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        origins = [f"http://localhost:{self.web_port}", f"http://localhost:{self.expo_port}", *(extra_origins or [])]
        env = {
            **os.environ,
            "DATABASE_URL": f"sqlite:///{(self.run_dir / 'e2e.db').as_posix()}",
            "STORAGE_DIR": str(self.run_dir / "storage"),
            "CORS_ORIGINS": "[" + ",".join(f'"{o}"' for o in origins) + "]",
            "SMTP_HOST": "",  # emails (and their codes) go to the backend log instead
            "AUTO_MIGRATE": "true",
            "AUTO_DOWNLOAD_MODELS": "false",
            # GitHub only by default, so test runs don't spend the SerpApi (LinkedIn) monthly quota.
            "OSINT_ENABLED_CONNECTORS": os.environ.get("E2E_OSINT_CONNECTORS", '["github"]'),
            "GITHUB_SIMILAR_LIMIT": os.environ.get("E2E_GITHUB_SIMILAR_LIMIT", "5"),
            # One test run signs up, signs in and resets passwords far more often than a person would.
            "AUTH_REQUESTS_PER_IP": "100000",
            "LOGIN_MAX_FAILURES_PER_IP": "100000",
            "PYTHONUNBUFFERED": "1",
        }
        log = self.backend_log.open("w", encoding="utf-8")
        process = subprocess.Popen(
            [backend_python(), "-m", "uvicorn", "app.main:app", "--host", self.backend_host, "--port", str(self.backend_port)],
            cwd=BACKEND_DIR, env=env, stdout=log, stderr=subprocess.STDOUT, **GROUP,
        )  # fmt: skip
        self.processes.append(process)
        wait_for(f"{self.direct_api_url}/health", 60, process, self.backend_log)

    def start_web(self) -> None:
        if port_in_use(self.web_port):
            raise RuntimeError(f"port {self.web_port} is busy: stop whatever uses it or set E2E_WEB_PORT")
        log_path = self.run_dir / "web.log"
        env = {**os.environ, "VITE_API_BASE_URL": self.api_url}
        npx = "npx.cmd" if IS_WINDOWS else "npx"
        process = subprocess.Popen(
            [npx, "vite", "--port", str(self.web_port), "--strictPort"],
            cwd=FRONTEND_DIR, env=env, stdout=log_path.open("w", encoding="utf-8"), stderr=subprocess.STDOUT, **GROUP,
        )  # fmt: skip
        self.processes.append(process)
        wait_for(self.web_url, 120, process, log_path)

    def start_expo(self, api_url: str) -> None:
        """Metro for Expo Go, with the app pointed at `api_url` (an address the device can reach)."""
        if port_in_use(self.expo_port):
            raise RuntimeError(f"port {self.expo_port} is busy: stop whatever uses it or set E2E_EXPO_PORT")
        log_path = self.run_dir / "expo.log"
        env = {**os.environ, "EXPO_PUBLIC_API_BASE_URL": api_url, "CI": "1"}
        npx = "npx.cmd" if IS_WINDOWS else "npx"
        process = subprocess.Popen(
            [npx, "expo", "start", "--port", str(self.expo_port), "--clear"],
            cwd=MOBILE_DIR, env=env, stdout=log_path.open("w", encoding="utf-8"), stderr=subprocess.STDOUT, **GROUP,
        )  # fmt: skip
        self.processes.append(process)
        wait_for(f"http://localhost:{self.expo_port}/status", 180, process, log_path)

    def stop_all(self) -> None:
        for process in reversed(self.processes):
            stop(process)
        self.processes.clear()

    def email_code(self, email: str, timeout: float = 15) -> str:
        """The newest 6-digit code emailed to `email` (read from the backend log, since SMTP is off)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            lines = self.backend_log.read_text(encoding="utf-8", errors="replace").splitlines()
            for index in range(len(lines) - 1, -1, -1):
                if f"to: {email.lower()}" in lines[index].lower():
                    match = re.search(r"code is (\d{6})", "\n".join(lines[index : index + 20]))
                    if match:
                        return match.group(1)
                    break
            time.sleep(0.3)
        raise AssertionError(f"no code was emailed to {email} within {timeout:.0f}s")
