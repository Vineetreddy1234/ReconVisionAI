"""ORM models. Importing this package registers every table on `Base.metadata` (used by Alembic)."""

from app.models.audit import AuditAction, AuditLog, AuditResult
from app.models.correlation import SYMMETRIC_TYPES, Correlation, CorrelationType
from app.models.discovery import DiscoveryCheck
from app.models.embedding import Embedding, EmbeddingStatus
from app.models.evidence import Evidence, EvidenceType, ReviewStatus
from app.models.face import Face
from app.models.image import Image, ImageSourceType, ImageStatus
from app.models.investigation import (
    InputStatus,
    InputType,
    Investigation,
    InvestigationInput,
    InvestigationStatus,
)
from app.models.profile import Profile
from app.models.report import Report, ReportStatus, ReportType
from app.models.similarity import SimilarityResult
from app.models.source import Source, SourceType
from app.models.timeline import TimelineEvent, TimelineEventType
from app.models.user import User

__all__ = [
    "AuditAction",
    "AuditLog",
    "AuditResult",
    "Correlation",
    "CorrelationType",
    "DiscoveryCheck",
    "Embedding",
    "EmbeddingStatus",
    "Evidence",
    "EvidenceType",
    "Face",
    "Image",
    "ImageSourceType",
    "ImageStatus",
    "InputStatus",
    "InputType",
    "Investigation",
    "InvestigationInput",
    "InvestigationStatus",
    "Profile",
    "ReviewStatus",
    "SYMMETRIC_TYPES",
    "Report",
    "ReportStatus",
    "ReportType",
    "SimilarityResult",
    "Source",
    "SourceType",
    "TimelineEvent",
    "TimelineEventType",
    "User",
]
