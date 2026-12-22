"""OSINT discovery for an investigation's usernames: run connectors, then persist results with provenance.

Results are potential public profiles (username matches), never identity claims. Nothing is fabricated:
a profile row exists only when a connector observed one, and failed checks are stored as failures.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models import (
    DiscoveryCheck,
    InputStatus,
    InputType,
    Investigation,
    InvestigationInput,
    InvestigationStatus,
    Profile,
    Source,
    User,
)
from app.osint.base import Connector
from app.osint.engine import OsintEngine, UsernameTarget
from app.osint.models import CheckOutcome, CheckResult, ProfileCandidate
from app.osint.registry import ConnectorRegistry
from app.services.errors import ConflictError, NotFoundError
from app.services.investigation_service import get_owned_investigation
from app.services.run_guard import RunGuard

logger = logging.getLogger("app.osint")

DiscoveryState = Literal["NOT_RUN", "RUNNING", "COMPLETED", "PARTIAL", "FAILED"]

discovery_guard = RunGuard("Discovery is already running for this investigation")


@dataclass(frozen=True)
class DiscoveryRun:
    investigation: Investigation
    results: list[CheckResult]
    new_profiles: int
    updated_profiles: int


def overall_state(outcomes: Sequence[CheckOutcome]) -> DiscoveryState:
    if not outcomes:
        return "NOT_RUN"
    failed = sum(outcome is CheckOutcome.FAILED for outcome in outcomes)
    if failed == len(outcomes):
        return "FAILED"
    return "PARTIAL" if failed else "COMPLETED"


def run_discovery(
    db: Session, owner: User, investigation_id: int, engine: OsintEngine, only: Sequence[str] | None = None
) -> DiscoveryRun:
    """Search the enabled sources (or just `only`, a subset of them) for every username of the investigation."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    if investigation.status in (InvestigationStatus.COMPLETED, InvestigationStatus.ARCHIVED):
        raise ConflictError(
            f"A {investigation.status.value.lower()} investigation cannot run discovery; set it to ACTIVE first"
        )
    inputs = list(
        db.scalars(
            select(InvestigationInput)
            .where(
                InvestigationInput.investigation_id == investigation.id,
                InvestigationInput.input_type == InputType.USERNAME,
            )
            .order_by(InvestigationInput.id)
        )
    )
    if not inputs:
        raise ConflictError("Add at least one username before running discovery")
    sources = _active_sources(db, engine.registry)
    if only is not None:
        unknown = [key for key in only if key not in sources]
        if unknown or not only:
            raise ConflictError("Choose at least one available source to search")
        sources = {key: value for key, value in sources.items() if key in only}
        not_ready = [connector for connector, _ in sources.values() if not connector.is_configured()]
        if not_ready:  # chosen explicitly but not set up: say how to fix it rather than skipping it
            raise ConflictError(f"{not_ready[0].platform} is not set up yet. {not_ready[0].setup_hint}")
    else:  # no choice made: every enabled source that is set up
        sources = {key: value for key, value in sources.items() if value[0].is_configured()}
    if not sources:
        unconfigured = [connector for connector in engine.registry.enabled() if not connector.is_configured()]
        if unconfigured:
            raise ConflictError(f"No OSINT sources are ready to search. {unconfigured[0].platform}: {unconfigured[0].setup_hint}")
        raise ConflictError("No OSINT sources are enabled")

    with discovery_guard.exclusive(investigation.id):
        # The Phase 4 processing step, applied to any usernames that were not processed yet.
        now = utc_now()
        for item in inputs:
            if item.status is InputStatus.PENDING:
                item.status, item.processed_at = InputStatus.READY, now
        if investigation.status is InvestigationStatus.DRAFT:
            investigation.status = InvestigationStatus.ACTIVE
        db.commit()  # no transaction stays open during the network phase

        connectors = [connector for connector, _ in sources.values()]
        results = engine.run([UsernameTarget(item.id, item.input_value) for item in inputs], connectors)
        new_profiles, updated_profiles = _persist(db, investigation, inputs, results, sources, utc_now())
        db.commit()

    for result in results:
        logger.info(
            "osint_check investigation=%s input=%s connector=%s outcome=%s reason=%s duration_ms=%s",
            investigation.id, result.input_id, result.connector, result.outcome.value,
            result.failure_reason.value if result.failure_reason else "-", result.duration_ms,
        )  # fmt: skip
    return DiscoveryRun(investigation, results, new_profiles, updated_profiles)


def _active_sources(db: Session, registry: ConnectorRegistry) -> dict[str, tuple[Connector, Source]]:
    """Enabled connectors whose `sources` row is active. Seeded rows are reused; a missing one is created
    once (names are unique), so repeated runs never duplicate sources."""
    active: dict[str, tuple[Connector, Source]] = {}
    for connector in registry.enabled():
        source = db.scalar(select(Source).where(Source.name == connector.source_name))
        if source is None:
            source = Source(name=connector.source_name, source_type=connector.source_type)
            db.add(source)
            db.flush()
        if source.is_active:
            active[connector.key] = (connector, source)
    return active


def _persist(
    db: Session,
    investigation: Investigation,
    inputs: list[InvestigationInput],
    results: list[CheckResult],
    sources: dict[str, tuple[Connector, Source]],
    checked_at: datetime,
) -> tuple[int, int]:
    input_ids = [item.id for item in inputs]
    checks = {
        (check.input_id, check.connector): check
        for check in db.scalars(select(DiscoveryCheck).where(DiscoveryCheck.input_id.in_(input_ids)))
    }
    profiles = {
        profile.profile_url: profile
        for profile in db.scalars(select(Profile).where(Profile.investigation_id == investigation.id))
    }
    new_count = updated_count = 0

    # A run replaces the previous one: results from sources not searched this time are dropped, so the
    # status shows only what this run checked (e.g. GitHub only, not an older LinkedIn result).
    searched = {(result.input_id, result.connector) for result in results}
    for key in [key for key in checks if key not in searched]:
        db.delete(checks.pop(key))

    for result in results:
        check = checks.get((result.input_id, result.connector))
        if check is None:
            check = DiscoveryCheck(input_id=result.input_id, connector=result.connector)
            db.add(check)
            checks[(result.input_id, result.connector)] = check
        check.outcome, check.failure_reason = result.outcome, result.failure_reason
        check.duration_ms, check.checked_at = result.duration_ms, checked_at

        connector, source = sources[result.connector]
        for candidate in result.candidates:
            url = connector.canonical_profile_url(candidate.profile_url)
            fields = _profile_fields(candidate)
            profile = profiles.get(url)
            if profile is None:
                profile = Profile(
                    investigation_id=investigation.id, profile_url=url, discovered_at=checked_at, **fields
                )
                db.add(profile)
                profiles[url] = profile
                new_count += 1
            else:
                for name, value in fields.items():
                    setattr(profile, name, value)  # the latest observation replaces the previous one
                updated_count += 1
            profile.source_id, profile.connector = source.id, connector.key
            profile.input_id, profile.last_seen_at = result.input_id, checked_at

    for item in inputs:
        outcomes = [result.outcome for result in results if result.input_id == item.id]
        all_failed = bool(outcomes) and all(outcome is CheckOutcome.FAILED for outcome in outcomes)
        item.status = InputStatus.FAILED if all_failed else InputStatus.READY
    return new_count, updated_count


def _profile_fields(candidate: ProfileCandidate) -> dict[str, Any]:
    metadata: dict[str, Any] = {"discovery_method": candidate.discovery_method, **candidate.public_metadata}
    if candidate.website_url:
        metadata["website_url"] = candidate.website_url
    if candidate.location:
        metadata["location"] = candidate.location
    return {
        "username": candidate.username,
        "display_name": candidate.display_name,
        "bio": candidate.bio,
        "avatar_url": candidate.avatar_url,
        "metadata_": metadata,
    }


# --- Reads -----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DiscoveryStatus:
    investigation: Investigation
    state: DiscoveryState
    username_inputs: int
    searched_inputs: int
    profiles_found: int
    checks: list[tuple[DiscoveryCheck, str]]  # (check, searched username)
    last_discovered_at: datetime | None


def get_discovery_status(db: Session, owner: User, investigation_id: int, enabled: Sequence[str]) -> DiscoveryStatus:
    """`enabled`: the connector keys currently switched on; results from other sources are not shown."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    checks = [
        (check, username)
        for check, username in db.execute(
            select(DiscoveryCheck, InvestigationInput.input_value)
            .join(InvestigationInput, DiscoveryCheck.input_id == InvestigationInput.id)
            .where(
                InvestigationInput.investigation_id == investigation.id,
                DiscoveryCheck.connector.in_(enabled),
            )
            .order_by(InvestigationInput.id, DiscoveryCheck.connector)
        )
    ]
    username_inputs = db.scalar(
        select(func.count()).where(
            InvestigationInput.investigation_id == investigation.id,
            InvestigationInput.input_type == InputType.USERNAME,
        )
    )
    profiles_found = db.scalar(select(func.count()).where(Profile.investigation_id == investigation.id))
    running = discovery_guard.is_running(investigation.id)
    return DiscoveryStatus(
        investigation=investigation,
        state="RUNNING" if running else overall_state([check.outcome for check, _ in checks]),
        username_inputs=username_inputs or 0,
        searched_inputs=len({check.input_id for check, _ in checks}),
        profiles_found=profiles_found or 0,
        checks=checks,
        last_discovered_at=max((check.checked_at for check, _ in checks), default=None),
    )


ProfileRow = tuple[Profile, str, str | None]  # (profile, source name, searched username)


def _profile_query(investigation_id: int):  # noqa: ANN202 - a SQLAlchemy Select
    return (
        select(Profile, Source.name, InvestigationInput.input_value)
        .join(Source, Profile.source_id == Source.id)
        .outerjoin(InvestigationInput, Profile.input_id == InvestigationInput.id)
        .where(Profile.investigation_id == investigation_id)
    )


def list_profiles(
    db: Session,
    owner: User,
    investigation_id: int,
    limit: int,
    offset: int,
    connector: str | None = None,
    input_id: int | None = None,
) -> tuple[list[ProfileRow], int]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    query = _profile_query(investigation.id)
    if connector:
        query = query.where(Profile.connector == connector)
    if input_id is not None:
        query = query.where(Profile.input_id == input_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Profile.connector, Profile.username, Profile.id).limit(limit).offset(offset))
    return [(profile, source, searched) for profile, source, searched in rows], total


def searched_usernames(db: Session, investigation_id: int) -> dict[int, str]:
    """input id -> searched username, for an (already authorized) investigation."""
    rows = db.execute(
        select(InvestigationInput.id, InvestigationInput.input_value).where(InvestigationInput.investigation_id == investigation_id)
    ).all()
    return dict(rows)


def get_profile(db: Session, owner: User, investigation_id: int, profile_id: int) -> ProfileRow:
    investigation = get_owned_investigation(db, owner, investigation_id)
    row = db.execute(_profile_query(investigation.id).where(Profile.id == profile_id)).first()
    if row is None:
        raise NotFoundError("Profile not found")
    profile, source, searched = row
    return profile, source, searched
