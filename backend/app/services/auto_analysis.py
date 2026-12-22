"""Follow-up analysis that runs by itself after an action adds data (discovery, upload, similarity search).

It does what the investigator used to start by hand: embed newly detected faces, then rebuild evidence
and correlations. Best effort: if a step can't run (no faces yet, model not installed, investigation
closed, a run already in progress) it is skipped, and the action that triggered it still succeeds. The
manual endpoints stay available for retries.
"""

import logging

from sqlalchemy.orm import Session

from app.models import User
from app.services import correlation_service, embedding_service
from app.services.embedding_service import EmbeddingPipeline
from app.services.errors import ServiceError

logger = logging.getLogger(__name__)


def refresh(db: Session, owner: User, investigation_id: int, pipeline: EmbeddingPipeline, *, embed: bool = False) -> None:
    if embed:
        try:
            embedding_service.generate_embeddings(db, owner, investigation_id, pipeline)
        except ServiceError as exc:
            db.rollback()
            logger.info("auto_embeddings_skipped investigation=%s reason=%s", investigation_id, exc.detail)
    try:
        correlation_service.process(db, owner, investigation_id, pipeline.info)
    except ServiceError as exc:
        db.rollback()
        logger.info("auto_correlations_skipped investigation=%s reason=%s", investigation_id, exc.detail)
