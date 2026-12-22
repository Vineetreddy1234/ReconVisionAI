"""Deterministic correlation rules over an investigation's evidence.

Every correlation is a potential, explainable relationship between two evidence items that requires
human verification. No rule concludes that two records belong to the same real-world person, and
`strength` (0..1) is the strength of the observed relationship, never a probability of identity.

Rules (no network, no learning, same input -> same output):
- USERNAME_MATCH     searched username == profile username (case-insensitive), profile found for that search. 1.0
- PROFILE_LINK       a profile's public website URL is another discovered profile's URL (directed).        1.0
- SHARED_ATTRIBUTE   two profiles expose the same website URL (0.8) and/or display name (0.4, weak).
                     Locations and "similar" names are deliberately not used.
- VISUAL_SIMILARITY  a stored similarity result between two faces scores >= the configured threshold.
                     strength = the cosine score (clipped to 0..1); the higher score wins if both directions exist.
"""

import logging
import math
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.cv.embedding import EmbeddingModelInfo
from app.models import (
    SYMMETRIC_TYPES,
    Correlation,
    CorrelationType,
    Evidence,
    InvestigationInput,
    Profile,
    ReviewStatus,
    SimilarityResult,
    User,
)
from app.services.embedding_service import ensure_open
from app.services.errors import NotFoundError
from app.services.evidence_service import set_review, sync_evidence
from app.services.investigation_service import get_owned_investigation
from app.services.run_guard import RunGuard

logger = logging.getLogger("app.correlation")

correlation_guard = RunGuard("Correlation processing is already running for this investigation")

WEBSITE_STRENGTH = 0.8
DISPLAY_NAME_STRENGTH = 0.4  # a weak signal: display names are not unique


@dataclass(frozen=True)
class Proposed:
    correlation_type: CorrelationType
    evidence_a: Evidence
    evidence_b: Evidence
    strength: float
    explanation: str
    details: dict[str, Any]

    @property
    def key(self) -> tuple[CorrelationType, int, int]:
        return self.correlation_type, self.evidence_a.id, self.evidence_b.id


def normalize_url(url: str | None) -> str | None:
    """Scheme-agnostic comparison form: lower-case host without "www.", lower-case path without a
    trailing slash, no query or fragment. None for anything that is not an http(s) URL with a host."""
    if not url:
        return None
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    host = parts.hostname.lower().removeprefix("www.")
    return host + (parts.path.rstrip("/").lower() or "")


def _name(value: str | None) -> str | None:
    folded = " ".join(value.split()).casefold() if value else ""
    return folded or None


def proposed(proposal: Proposed) -> Proposed:
    """Validate and normalize one proposal: no self-correlation, finite strength in [0, 1], and
    symmetric types stored once with the lower evidence id first."""
    if proposal.evidence_a.id == proposal.evidence_b.id:
        raise ValueError("an evidence item cannot be correlated with itself")
    if not math.isfinite(proposal.strength) or not 0.0 <= proposal.strength <= 1.0:
        raise ValueError(f"strength must be a finite number in [0, 1], got {proposal.strength!r}")
    if proposal.correlation_type in SYMMETRIC_TYPES and proposal.evidence_a.id > proposal.evidence_b.id:
        return Proposed(proposal.correlation_type, proposal.evidence_b, proposal.evidence_a, proposal.strength, proposal.explanation, proposal.details)
    return proposal


def _username_matches(db: Session, investigation_id: int, evidence: dict[tuple[str, int], Evidence]) -> Iterator[Proposed]:
    for profile, searched in db.execute(
        select(Profile, InvestigationInput.input_value)
        .join(InvestigationInput, Profile.input_id == InvestigationInput.id)
        .where(Profile.investigation_id == investigation_id)
    ):
        username_ev, profile_ev = evidence.get(("input_id", profile.input_id)), evidence.get(("profile_id", profile.id))
        if username_ev is None or profile_ev is None or profile.username.casefold() != searched.casefold():
            continue
        platform = (profile_ev.details or {}).get("platform", "public")
        yield Proposed(
            CorrelationType.USERNAME_MATCH, username_ev, profile_ev, 1.0,
            f'The searched username "{searched}" is identical (ignoring letter case) to the username of this '
            f"{platform} profile. This is a username match only: it does not show that the same person controls "
            "the profile. Requires human verification.",
            {"rule": "exact username, case-insensitive", "searched_username": searched, "profile_username": profile.username, "platform": platform},
        )  # fmt: skip


def _profile_rules(profiles: list[tuple[Profile, Evidence]]) -> Iterator[Proposed]:
    by_url = {normalize_url(profile.profile_url): (profile, ev) for profile, ev in profiles}
    for profile, ev in profiles:
        website = (profile.metadata_ or {}).get("website_url")
        target = by_url.get(normalize_url(website)) if normalize_url(website) else None
        if target is not None and target[0].id != profile.id:
            linked, linked_ev = target
            yield Proposed(
                CorrelationType.PROFILE_LINK, ev, linked_ev, 1.0,
                f"The public profile {profile.profile_url} lists {website} as its website, which is the address of "
                f"the discovered profile {linked.profile_url}. A self-reported link; it was not followed or verified. "
                "Requires human verification.",
                {"rule": "website URL equals a discovered profile URL", "website_url": website, "linked_profile_url": linked.profile_url},
            )  # fmt: skip

    for index, (first, first_ev) in enumerate(profiles):
        for second, second_ev in profiles[index + 1 :]:
            shared: list[dict[str, str]] = []
            strength = 0.0
            first_site, second_site = (normalize_url((p.metadata_ or {}).get("website_url")) for p in (first, second))
            if first_site and first_site == second_site:
                shared.append({"attribute": "website_url", "value": (first.metadata_ or {})["website_url"]})
                strength = max(strength, WEBSITE_STRENGTH)
            if _name(first.display_name) and _name(first.display_name) == _name(second.display_name):
                shared.append({"attribute": "display_name", "value": first.display_name or ""})
                strength = max(strength, DISPLAY_NAME_STRENGTH)
            if not shared:
                continue
            listed = "; ".join(f"{item['attribute'].replace('_', ' ')} \"{item['value']}\"" for item in shared)
            weak = " Display names are not unique, so on its own this is a weak signal." if strength < WEBSITE_STRENGTH else ""
            yield Proposed(
                CorrelationType.SHARED_ATTRIBUTE, first_ev, second_ev, strength,
                f"Both public profiles show the same {listed} (exact match after normalizing case and spacing).{weak} "
                "Shared public attributes do not show that one person controls both profiles. Requires human verification.",
                {"rule": "exact shared public attribute", "attributes": shared},
            )  # fmt: skip


def _visual_similarity(
    db: Session, investigation_id: int, evidence: dict[tuple[str, int], Evidence], info: EmbeddingModelInfo, threshold: float
) -> Iterator[Proposed]:
    best: dict[tuple[int, int], SimilarityResult] = {}
    for result in db.scalars(
        select(SimilarityResult)
        .where(
            SimilarityResult.investigation_id == investigation_id,
            SimilarityResult.model_name == info.key,
            SimilarityResult.similarity_score >= threshold,
        )
        .order_by(SimilarityResult.id)
    ):
        pair = tuple(sorted((result.reference_face_id, result.candidate_face_id)))
        if pair not in best or result.similarity_score > best[pair].similarity_score:
            best[pair] = result  # type: ignore[index]
    for result in best.values():
        query_ev, candidate_ev = evidence.get(("face_id", result.reference_face_id)), evidence.get(("face_id", result.candidate_face_id))
        if query_ev is None or candidate_ev is None:
            continue
        score = result.similarity_score
        same_image = (query_ev.details or {}).get("image_id") == (candidate_ev.details or {}).get("image_id")
        yield Proposed(
            CorrelationType.VISUAL_SIMILARITY, query_ev, candidate_ev, min(1.0, max(0.0, score)),
            f"A stored similarity search ({info.name} {info.version}) gave these two face regions a cosine similarity "
            f"of {score:.3f}, at or above the {threshold:.2f} correlation threshold. Visual similarity between image "
            "regions is not identity. Requires human verification.",
            {
                "rule": "stored similarity score at or above threshold", "similarity_score": round(score, 4),
                "metric": "cosine", "threshold": threshold, "model": info.key, "model_name": info.name,
                "model_version": info.version, "query_face_id": result.reference_face_id,
                "candidate_face_id": result.candidate_face_id, "similarity_result_id": result.id, "same_image": same_image,
            },
        )  # fmt: skip


def generate(db: Session, investigation_id: int, evidence: dict[tuple[str, int], Evidence], info: EmbeddingModelInfo, threshold: float) -> list[Proposed]:
    """All proposals for the current evidence, validated, normalized and de-duplicated by key."""
    profile_rows = [
        (profile, evidence[("profile_id", profile.id)])
        for profile in db.scalars(select(Profile).where(Profile.investigation_id == investigation_id).order_by(Profile.id))
        if ("profile_id", profile.id) in evidence
    ]
    unique: dict[tuple[CorrelationType, int, int], Proposed] = {}
    for proposal in (
        *_username_matches(db, investigation_id, evidence),
        *_profile_rules(profile_rows),
        *_visual_similarity(db, investigation_id, evidence, info, threshold),
    ):
        proposal = proposed(proposal)
        if proposal.key not in unique or proposal.strength > unique[proposal.key].strength:
            unique[proposal.key] = proposal
    return list(unique.values())


@dataclass(frozen=True)
class ProcessRun:
    investigation_id: int
    evidence_total: int
    evidence_created: int
    evidence_updated: int
    evidence_removed: int
    correlations_total: int
    correlations_created: int
    correlations_existing: int  # already stored before this run and still produced (updated + unchanged)
    correlations_updated: int
    correlations_unchanged: int
    correlations_removed: int
    by_type: dict[str, int]
    similarity_threshold: float
    duration_ms: int


def process(db: Session, owner: User, investigation_id: int, info: EmbeddingModelInfo) -> ProcessRun:
    """Sync evidence, then (re)apply every rule. Repeatable: existing correlations are updated in place
    (review status kept); unreviewed ones no rule produces any more are removed; reviewed ones are kept."""
    investigation = get_owned_investigation(db, owner, investigation_id)
    ensure_open(investigation, "process correlations")
    threshold = get_settings().correlation_similarity_threshold
    started = time.perf_counter()
    with correlation_guard.exclusive(investigation.id):
        synced = sync_evidence(db, investigation, info)
        proposals = generate(db, investigation.id, synced.by_subject, info, threshold)
        existing = {
            (item.correlation_type, item.evidence_a_id, item.evidence_b_id): item
            for item in db.scalars(select(Correlation).where(Correlation.investigation_id == investigation.id))
        }
        created = updated = unchanged = 0
        for proposal in proposals:
            item = existing.pop(proposal.key, None)
            if item is None:
                db.add(
                    Correlation(
                        investigation_id=investigation.id, correlation_type=proposal.correlation_type,
                        evidence_a_id=proposal.evidence_a.id, evidence_b_id=proposal.evidence_b.id,
                        strength=proposal.strength, explanation=proposal.explanation, details=proposal.details,
                    )
                )  # fmt: skip
                created += 1
            elif (item.strength, item.explanation, item.details) != (proposal.strength, proposal.explanation, proposal.details):
                item.strength, item.explanation, item.details = proposal.strength, proposal.explanation, proposal.details
                updated += 1
            else:
                unchanged += 1
        removed = 0
        for item in existing.values():
            if item.status is ReviewStatus.UNREVIEWED:
                db.delete(item)
                removed += 1
        db.commit()

    by_type = Counter(
        dict(
            db.execute(  # type: ignore[arg-type]
                select(Correlation.correlation_type, func.count())
                .where(Correlation.investigation_id == investigation.id)
                .group_by(Correlation.correlation_type)
            ).all()
        )
    )
    run = ProcessRun(
        investigation_id=investigation.id,
        evidence_total=db.scalar(select(func.count()).where(Evidence.investigation_id == investigation.id)) or 0,
        evidence_created=synced.created,
        evidence_updated=synced.updated,
        evidence_removed=synced.removed,
        correlations_total=sum(by_type.values()),
        correlations_created=created,
        correlations_existing=updated + unchanged,
        correlations_updated=updated,
        correlations_unchanged=unchanged,
        correlations_removed=removed,
        by_type={kind.value: by_type.get(kind, 0) for kind in CorrelationType},
        similarity_threshold=threshold,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    logger.info(
        "correlation_run investigation=%s evidence=%s created=%s updated=%s removed=%s correlations=%s",
        run.investigation_id, run.evidence_total, created, updated, removed, run.correlations_total,
    )  # fmt: skip
    return run


CorrelationRow = tuple[Correlation, Evidence, Evidence]


def _query(investigation_id: int):  # noqa: ANN202 - a SQLAlchemy Select
    evidence_a, evidence_b = aliased(Evidence), aliased(Evidence)
    return (
        select(Correlation, evidence_a, evidence_b)
        .join(evidence_a, Correlation.evidence_a_id == evidence_a.id)
        .join(evidence_b, Correlation.evidence_b_id == evidence_b.id)
        .where(Correlation.investigation_id == investigation_id)
    )


def list_correlations(
    db: Session,
    owner: User,
    investigation_id: int,
    limit: int,
    offset: int,
    correlation_type: CorrelationType | None = None,
    status: ReviewStatus | None = None,
    evidence_id: int | None = None,
) -> tuple[list[CorrelationRow], int]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    query = _query(investigation.id)
    if correlation_type is not None:
        query = query.where(Correlation.correlation_type == correlation_type)
    if status is not None:
        query = query.where(Correlation.status == status)
    if evidence_id is not None:
        query = query.where(or_(Correlation.evidence_a_id == evidence_id, Correlation.evidence_b_id == evidence_id))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Correlation.strength.desc(), Correlation.id).limit(limit).offset(offset))
    return [(item, a, b) for item, a, b in rows], total


def get_correlation(db: Session, owner: User, investigation_id: int, correlation_id: int) -> CorrelationRow:
    investigation = get_owned_investigation(db, owner, investigation_id)
    row = db.execute(_query(investigation.id).where(Correlation.id == correlation_id)).first()
    if row is None:
        raise NotFoundError("Correlation not found")
    return row[0], row[1], row[2]


def review_correlation(db: Session, owner: User, investigation_id: int, correlation_id: int, status: ReviewStatus) -> CorrelationRow:
    row = get_correlation(db, owner, investigation_id, correlation_id)
    ensure_open(row[0].investigation, "review correlations")
    set_review(row[0], status)
    db.commit()
    return row
