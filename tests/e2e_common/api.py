"""Test-data setup through the backend API (fast), so each test only drives the UI for what it checks."""

from __future__ import annotations

import itertools
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from .servers import Servers

API = "/api/v1"
PASSWORD = "E2ePass123"
_counter = itertools.count(1)


@dataclass
class Account:
    first_name: str
    last_name: str
    email: str
    username: str
    password: str = PASSWORD
    token: str = ""


def unique(prefix: str) -> str:
    """A short name nobody else in this run uses, e.g. 'e2e_user_1712_3'."""
    return f"{prefix}_{int(time.time()) % 100000}_{next(_counter)}"


def call(servers: Servers, method: str, path: str, body: dict | None = None, token: str = "") -> dict | list | None:
    request = urllib.request.Request(
        f"{servers.direct_api_url}{API}{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        raise AssertionError(f"{method} {path} -> {error.code}: {error.read().decode(errors='replace')}") from None
    return json.loads(raw) if raw else None


def register(servers: Servers, prefix: str = "e2e") -> Account:
    """A new account, signed up the same way the app does it (code emailed, verified, then created)."""
    name = unique(prefix)
    account = Account(first_name="Test", last_name=name.split("_", 1)[1].replace("_", ""), email=f"{name}@example.com", username=name)
    call(servers, "POST", "/auth/register/send-code", {"email": account.email, "first_name": account.first_name})
    verified = call(servers, "POST", "/auth/register/verify-code", {"email": account.email, "code": servers.email_code(account.email)})
    call(servers, "POST", "/auth/register", {
        "first_name": account.first_name, "last_name": account.last_name, "email": account.email,
        "username": account.username, "password": account.password, "verification_token": verified["verification_token"],
    })  # fmt: skip
    account.token = call(servers, "POST", "/auth/login", {"email": account.email, "password": account.password})["access_token"]
    return account


def create_investigation(servers: Servers, account: Account, name: str | None = None, description: str | None = None) -> dict:
    return call(servers, "POST", "/investigations", {"name": name or unique("Case"), "description": description}, account.token)


def set_status(servers: Servers, account: Account, investigation_id: int, status: str) -> dict:
    return call(servers, "PATCH", f"/investigations/{investigation_id}", {"status": status}, account.token)


def add_username(servers: Servers, account: Account, investigation_id: int, username: str) -> dict:
    return call(servers, "POST", f"/investigations/{investigation_id}/inputs",
                {"input_type": "USERNAME", "input_value": username}, account.token)  # fmt: skip
