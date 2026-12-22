from collections import Counter
from collections.abc import Iterable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import CurrentUser, DbSession
from app.models import Profile
from app.osint.engine import OsintEngine, get_osint_engine
from app.osint.models import CheckOutcome
from app.osint.registry import known_platform
from app.schemas.osint import (
    CheckResponse,
    ConnectorSummary,
    DiscoverRequest,
    DiscoveryRunResponse,
    DiscoveryStatusResponse,
    ComparedProfile,
    ImageProfileMatches,
    ProfileDetailResponse,
    ProfileListResponse,
    ProfileMatchRunResponse,
    ProfileResponse,
    SourceOption,
    SourceRef,
)
from app.core.config import get_settings
from app.services import auto_analysis, osint_service, profile_match_service
from app.services.embedding_service import EmbeddingPipeline, get_embedding_pipeline
from app.services.investigation_service import get_owned_investigation
from app.services import timeline_service
from app.core.rate_limit import per_user
from app.schemas.common import MAX_OFFSET

router = APIRouter(prefix="/investigations/{investigation_id}", tags=["OSINT"])

Engine = Annotated[OsintEngine, Depends(get_osint_engine)]
Analysis = Annotated[EmbeddingPipeline, Depends(get_embedding_pipeline)]


@router.post("/discover", response_model=DiscoveryRunResponse, dependencies=[per_user("discover", "discoveries_per_minute", 60)])
def discover(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    engine: Engine,
    analysis: Analysis,
    request: DiscoverRequest | None = None,
) -> DiscoveryRunResponse:
    """Search the enabled public sources for every username in the investigation and store what is found.

    Safe to repeat: profiles are updated in place, never duplicated. One source failing does not affect
    the others; each result says FOUND, NOT_FOUND or FAILED (with a reason). Pending usernames are
    prepared first, and evidence/correlations are refreshed afterwards. An optional body chooses which
    sources to search ({"connectors": ["github", "linkedin"]}); 409 if a chosen source is not set up."""
    run = osint_service.run_discovery(db, user, investigation_id, engine, request.connectors if request else None)
    profile_match_service.store_photos(db, investigation_id, run.results, engine.registry, analysis)
    auto_analysis.refresh(db, user, investigation_id, analysis)
    timeline_service.record_activity(db, investigation_id)
    counts = Counter(result.outcome for result in run.results)
    return DiscoveryRunResponse(
        investigation_id=run.investigation.id,
        investigation_status=run.investigation.status,
        status=osint_service.overall_state([result.outcome for result in run.results]),  # type: ignore[arg-type]
        usernames_processed=len({result.input_id for result in run.results}),
        connectors_run=len({result.connector for result in run.results}),
        checks_run=len(run.results),
        found=counts[CheckOutcome.FOUND],
        not_found=counts[CheckOutcome.NOT_FOUND],
        failed=counts[CheckOutcome.FAILED],
        new_profiles=run.new_profiles,
        updated_profiles=run.updated_profiles,
        results=[
            CheckResponse(
                input_id=result.input_id,
                username=result.username,
                connector=result.connector,
                platform=known_platform(result.connector),
                outcome=result.outcome,
                failure_reason=result.failure_reason,
                duration_ms=result.duration_ms,
            )
            for result in run.results
        ],
    )


@router.get("/discovery", response_model=DiscoveryStatusResponse)
def discovery_status(investigation_id: int, user: CurrentUser, db: DbSession, engine: Engine) -> DiscoveryStatusResponse:
    """Latest result of every enabled connector for every username, plus totals. Results from sources
    that have since been switched off (OSINT_ENABLED_CONNECTORS) are left out."""
    enabled = [connector.key for connector in engine.registry.enabled()]
    status = osint_service.get_discovery_status(db, user, investigation_id, enabled)
    checks = [
        CheckResponse(
            input_id=check.input_id,
            username=username,
            connector=check.connector,
            platform=known_platform(check.connector),
            outcome=check.outcome,
            failure_reason=check.failure_reason,
            duration_ms=check.duration_ms,
            checked_at=check.checked_at,
        )
        for check, username in status.checks
    ]
    counts = Counter(check.outcome for check in checks)
    return DiscoveryStatusResponse(
        investigation_id=status.investigation.id,
        investigation_status=status.investigation.status,
        status=status.state,
        username_inputs=status.username_inputs,
        searched_inputs=status.searched_inputs,
        profiles_found=status.profiles_found,
        found=counts[CheckOutcome.FOUND],
        not_found=counts[CheckOutcome.NOT_FOUND],
        failed=counts[CheckOutcome.FAILED],
        last_discovered_at=status.last_discovered_at,
        connectors=_connector_summaries(checks),
        checks=checks,
        sources=[
            SourceOption(key=c.key, platform=c.platform, configured=c.is_configured(), setup_hint=c.setup_hint)
            for c in engine.registry.enabled()
        ],
    )


@router.get("/profiles", response_model=ProfileListResponse)
def list_profiles(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    connector: str | None = None,
    input_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> ProfileListResponse:
    """Discovered profiles, optionally filtered by connector key or by searched username (input_id)."""
    rows, total = osint_service.list_profiles(db, user, investigation_id, limit, offset, connector, input_id)
    return ProfileListResponse(
        items=[ProfileResponse(**_profile_fields(*row)) for row in rows], total=total, limit=limit, offset=offset
    )


@router.post("/profile-matches", response_model=ProfileMatchRunResponse)
def match_images_to_profiles(investigation_id: int, user: CurrentUser, db: DbSession, analysis: Analysis) -> ProfileMatchRunResponse:
    """Compare every uploaded image with every discovered profile's photo. Per image, every profile is listed
    (matches first) as MATCH (the same picture, resized or re-encoded copies count, or a face at least
    FACE_MATCH_THRESHOLD similar), NO_MATCH, or NOT_COMPARED (no usable photo). Read-only; nothing is stored."""
    get_owned_investigation(db, user, investigation_id)
    run = profile_match_service.match_images(db, investigation_id, analysis.info, get_settings().face_match_threshold)
    searched = osint_service.searched_usernames(db, investigation_id)
    return ProfileMatchRunResponse(
        images=[
            ImageProfileMatches(
                image_id=item.image.id,
                file_name=item.image.file_name,
                profiles=[
                    ComparedProfile(
                        profile_id=c.profile.id,
                        platform=known_platform(c.profile.connector) if c.profile.connector else "Profile",
                        username=c.profile.username,
                        display_name=c.profile.display_name,
                        profile_url=c.profile.profile_url,
                        avatar_url=c.profile.avatar_url,
                        bio=c.profile.bio,
                        location=(c.profile.metadata_ or {}).get("location"),
                        website_url=(c.profile.metadata_ or {}).get("website_url"),
                        searched_username=searched.get(c.profile.input_id) if c.profile.input_id else None,
                        match_type=_match_type(c.profile),
                        result=c.result,
                        reason=c.reason,
                        score=c.score,
                    )
                    for c in item.comparisons
                ],
            )
            for item in run.images
        ],
        profiles_compared=run.profiles_compared,
        profiles_not_checked=run.profiles_not_checked,
    )


@router.get("/profiles/{profile_id}", response_model=ProfileDetailResponse)
def get_profile(investigation_id: int, profile_id: int, user: CurrentUser, db: DbSession) -> ProfileDetailResponse:
    profile, source_name, searched = osint_service.get_profile(db, user, investigation_id, profile_id)
    return ProfileDetailResponse(
        **_profile_fields(profile, source_name, searched), public_metadata=dict(profile.metadata_ or {})
    )


def _profile_fields(profile: Profile, source_name: str, searched_username: str | None) -> dict[str, Any]:
    metadata = profile.metadata_ or {}
    return {
        "id": profile.id,
        "platform": known_platform(profile.connector) if profile.connector else source_name,
        "connector": profile.connector,
        "source": SourceRef(id=profile.source_id, name=source_name),
        "username": profile.username,
        "display_name": profile.display_name,
        "profile_url": profile.profile_url,
        "bio": profile.bio,
        "location": metadata.get("location"),
        "website_url": metadata.get("website_url"),
        "avatar_url": profile.avatar_url,
        "discovery_method": metadata.get("discovery_method"),
        "match_type": _match_type(profile),
        "searched_username": searched_username,
        "input_id": profile.input_id,
        "discovered_at": profile.discovered_at,
        "last_seen_at": profile.last_seen_at,
    }


def _connector_summaries(checks: Iterable[CheckResponse]) -> list[ConnectorSummary]:
    summaries: dict[str, ConnectorSummary] = {}
    for check in checks:
        summary = summaries.setdefault(
            check.connector, ConnectorSummary(connector=check.connector, platform=check.platform, found=0, not_found=0, failed=0)
        )
        if check.outcome is CheckOutcome.FOUND:
            summary.found += 1
        elif check.outcome is CheckOutcome.NOT_FOUND:
            summary.not_found += 1
        else:
            summary.failed += 1
    return list(summaries.values())


def _match_type(profile: Profile) -> str | None:
    method = (profile.metadata_ or {}).get("discovery_method")
    return {
        "github_users_api": "EXACT",
        "github_user_search": "SIMILAR",
        "linkedin_search_exact": "EXACT",
        "linkedin_search_similar": "SIMILAR",
    }.get(str(method))
