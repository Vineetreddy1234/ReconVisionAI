"""Universal multi-platform username search: parallel discovery, deduplication, and honest status."""

from collections.abc import Sequence

from app.core.config import get_settings
from app.db.base import utc_now
from app.osint.base import Connector
from app.osint.engine import OsintEngine, UsernameTarget
from app.osint.models import CheckOutcome, CheckResult, FailureReason, ProfileCandidate
from app.osint.registry import all_connectors
from app.schemas.universal_search import (
    PlatformCatalogItem,
    PlatformSearchStatus,
    PlatformStatusKind,
    UniversalProfileResult,
    UniversalSearchResponse,
)
from app.services.errors import UnprocessableError

_FAILURE_MESSAGES: dict[FailureReason, str] = {
    FailureReason.TIMEOUT: "Unavailable: source timed out",
    FailureReason.NETWORK_ERROR: "Unavailable: network error",
    FailureReason.RATE_LIMITED: "Unavailable: rate limit reached",
    FailureReason.ACCESS_DENIED: "Unavailable: access restricted or API key rejected",
    FailureReason.SERVER_ERROR: "Unavailable: source server error",
    FailureReason.UNEXPECTED_STATUS: "Unavailable: unexpected response from source",
    FailureReason.INVALID_RESPONSE: "Unavailable: unreadable response",
    FailureReason.RESPONSE_TOO_LARGE: "Unavailable: response exceeded size limit",
    FailureReason.BLOCKED_DESTINATION: "Unavailable: blocked by safety policy",
    FailureReason.UNSUPPORTED_USERNAME: "Not supported: username format rejected by platform",
    FailureReason.INTERNAL_ERROR: "Unavailable: internal connector error",
}


_DIRECT_URL_TEMPLATES: dict[str, str] = {
    "github": "https://github.com/{username}",
    "linkedin": "https://www.linkedin.com/in/{username}",
    "instagram": "https://www.instagram.com/{username}/",
    "facebook": "https://www.facebook.com/{username}",
    "x": "https://x.com/{username}",
    "gitlab": "https://gitlab.com/{username}",
    "reddit": "https://www.reddit.com/user/{username}",
    "codeberg": "https://codeberg.org/{username}",
    "devto": "https://dev.to/{username}",
    "keybase": "https://keybase.io/{username}",
}


def _direct_url(connector_key: str, username: str) -> str | None:
    template = _DIRECT_URL_TEMPLATES.get(connector_key)
    return template.format(username=username) if template else None


def list_platform_catalog() -> list[PlatformCatalogItem]:
    enabled = set(get_settings().osint_enabled_connectors)
    return [
        PlatformCatalogItem(
            key=connector.key,
            platform=connector.platform,
            source_type=connector.source_type.value,
            discovery_mode=connector.discovery_mode,
            configured=connector.is_configured(),
            enabled_in_investigations=connector.key in enabled,
            setup_hint=connector.setup_hint,
        )
        for connector in all_connectors()
    ]


def run_universal_search(
    raw_username: str,
    engine: OsintEngine,
    connector_keys: Sequence[str] | None = None,
) -> UniversalSearchResponse:
    username = _normalize_username(raw_username)
    connectors = _select_connectors(connector_keys)

    configured = [c for c in connectors if c.is_configured()]
    unconfigured = [c for c in connectors if not c.is_configured()]

    results_by_key: dict[str, CheckResult] = {}
    if configured:
        for result in engine.run([UsernameTarget(0, username)], configured):
            results_by_key[result.connector] = result

    statuses: list[PlatformSearchStatus] = []
    profiles: list[UniversalProfileResult] = []
    seen_urls: set[str] = set()
    duplicates_removed = 0

    for connector in connectors:
        if connector in unconfigured:
            statuses.append(
                PlatformSearchStatus(
                    connector=connector.key,
                    platform=connector.platform,
                    source_type=connector.source_type.value,
                    discovery_mode=connector.discovery_mode,
                    status="UNAVAILABLE",
                    failure_reason=FailureReason.ACCESS_DENIED,
                    message=connector.setup_hint or "Unavailable: source not configured",
                    duration_ms=0,
                    profile_count=0,
                    direct_url=_direct_url(connector.key, username),
                )
            )
            continue

        result = results_by_key[connector.key]
        status_kind, message = _classify_result(result)
        kept = 0
        for candidate in result.candidates:
            canonical = connector.canonical_profile_url(candidate.profile_url)
            if canonical in seen_urls:
                duplicates_removed += 1
                continue
            seen_urls.add(canonical)
            kept += 1
            profiles.append(_to_profile_result(connector, candidate, username))

        statuses.append(
            PlatformSearchStatus(
                connector=connector.key,
                platform=connector.platform,
                source_type=connector.source_type.value,
                discovery_mode=connector.discovery_mode,
                status=status_kind,
                failure_reason=result.failure_reason,
                message=message,
                duration_ms=result.duration_ms,
                profile_count=kept,
                direct_url=_direct_url(connector.key, username),
            )
        )

    return UniversalSearchResponse(
        username=username,
        searched_at=utc_now(),
        total_platforms=len(statuses),
        found_count=sum(1 for s in statuses if s.status == "FOUND"),
        not_found_count=sum(1 for s in statuses if s.status == "NOT_FOUND"),
        unavailable_count=sum(1 for s in statuses if s.status == "UNAVAILABLE"),
        not_supported_count=sum(1 for s in statuses if s.status == "NOT_SUPPORTED"),
        duplicates_removed=duplicates_removed,
        platform_statuses=statuses,
        profiles=profiles,
    )


def _normalize_username(raw: str) -> str:
    cleaned = raw.strip().lstrip("@").strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise UnprocessableError("Enter a single valid username without spaces")
    return cleaned.lower()


def _select_connectors(keys: Sequence[str] | None) -> list[Connector]:
    available = {c.key: c for c in all_connectors()}
    if keys is None:
        return list(available.values())
    if not keys:
        raise UnprocessableError("Select at least one platform to search")
    unknown = [k for k in keys if k not in available]
    if unknown:
        raise UnprocessableError(f"Unknown platform connector(s): {', '.join(unknown)}")
    selected: list[Connector] = []
    seen: set[str] = set()
    for k in keys:
        if k not in seen:
            seen.add(k)
            selected.append(available[k])
    return selected


def _classify_result(result: CheckResult) -> tuple[PlatformStatusKind, str]:
    if result.outcome is CheckOutcome.FOUND:
        count = len(result.candidates)
        return "FOUND", f"{count} public profile{'s' if count != 1 else ''} found"
    if result.outcome is CheckOutcome.NOT_FOUND:
        return "NOT_FOUND", "No public profile found"
    if result.failure_reason is FailureReason.UNSUPPORTED_USERNAME:
        return "NOT_SUPPORTED", _FAILURE_MESSAGES[FailureReason.UNSUPPORTED_USERNAME]
    reason = result.failure_reason or FailureReason.INTERNAL_ERROR
    return "UNAVAILABLE", _FAILURE_MESSAGES.get(reason, "Unavailable: check failed")


def _to_profile_result(connector: Connector, candidate: ProfileCandidate, searched: str) -> UniversalProfileResult:
    is_exact = (
        candidate.username.lower() == searched.lower()
        or candidate.discovery_method.endswith("_exact")
        or candidate.discovery_method in ("github_user_api", "gitlab_users_api", "reddit_about_json", "http_status")
    )
    return UniversalProfileResult(
        platform=connector.platform,
        connector=connector.key,
        username=candidate.username,
        display_name=candidate.display_name,
        profile_url=candidate.profile_url,
        bio=candidate.bio,
        location=candidate.location,
        website_url=candidate.website_url,
        avatar_url=candidate.avatar_url,
        discovery_method=candidate.discovery_method,
        match_type="EXACT" if is_exact else "SIMILAR",
        public_metadata=dict(candidate.public_metadata),
    )
