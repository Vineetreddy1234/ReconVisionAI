"""Investigation images: upload -> validate -> hash -> store -> detect faces -> persist.

Images are only ever those an investigator uploaded to their own investigation (or an authorized
dataset imported locally). Face records describe detected face-like regions, never identities.
"""

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cv.detection import DetectorUnavailable, FaceDetector, decode_oriented_bgr, detect_faces, get_face_detector
from app.cv.storage import ImageStorage, get_image_storage
from app.cv.validation import ImageLimits, display_file_name, validate_image
from app.db.base import utc_now
from app.models import Face, Image, ImageSourceType, ImageStatus, Investigation, InvestigationStatus, User
from app.services.errors import ConflictError, NotFoundError
from app.services.investigation_service import get_owned_investigation

logger = logging.getLogger("app.images")

DUPLICATE_IMAGE = "This image has already been uploaded to this investigation"


class _UnavailableDetector:
    def detect(self, image_bgr):  # noqa: ANN001, ANN201 - matches FaceDetector
        raise DetectorUnavailable("face detection model is not available")


@dataclass(frozen=True)
class ImagePipeline:
    storage: ImageStorage
    detector: FaceDetector
    limits: ImageLimits


def get_image_pipeline() -> ImagePipeline:
    """FastAPI dependency. A missing/broken model doesn't block uploads: images are stored and marked FAILED."""
    try:
        detector: FaceDetector = get_face_detector()
    except DetectorUnavailable:
        detector = _UnavailableDetector()
    return ImagePipeline(get_image_storage(), detector, ImageLimits.from_settings())


# --- Upload and processing --------------------------------------------------------------------------


def upload_image(
    db: Session, owner: User, investigation_id: int, file_name: str | None, data: bytes, pipeline: ImagePipeline
) -> Image:
    investigation = get_owned_investigation(db, owner, investigation_id)
    if investigation.status in (InvestigationStatus.COMPLETED, InvestigationStatus.ARCHIVED):
        raise ConflictError(
            f"Images cannot be added to a {investigation.status.value.lower()} investigation; set it to ACTIVE first"
        )
    validated = validate_image(data, pipeline.limits)  # 413/422 before anything is written
    if db.scalar(select(Image.id).where(Image.investigation_id == investigation.id, Image.sha256 == validated.sha256)):
        raise ConflictError(DUPLICATE_IMAGE)

    relative_path = pipeline.storage.save(data, f"inv-{investigation.id}", validated.extension)
    image = Image(
        investigation_id=investigation.id,
        file_name=display_file_name(file_name, validated.extension),
        file_path=relative_path,
        mime_type=validated.mime_type,
        sha256=validated.sha256,
        width=validated.width,
        height=validated.height,
        file_size=validated.size,
        source_type=ImageSourceType.UPLOADED,
        status=ImageStatus.PENDING,
    )
    db.add(image)
    investigation.updated_at = utc_now()
    try:
        db.commit()
    except IntegrityError:  # uq (investigation_id, sha256): a concurrent upload of the same file won
        db.rollback()
        pipeline.storage.delete(relative_path)
        raise ConflictError(DUPLICATE_IMAGE) from None

    process_image(db, image, pipeline)
    return image


def process_image(db: Session, image: Image, pipeline: ImagePipeline) -> None:
    """PENDING -> PROCESSING -> READY (with 0..N faces) or FAILED (with a safe reason). Re-runnable."""
    started = time.perf_counter()
    image.status, image.processing_error = ImageStatus.PROCESSING, None
    db.commit()

    error: str | None = None
    faces = []
    try:
        faces = detect_faces(decode_oriented_bgr(pipeline.storage.read(image.file_path)), pipeline.detector)
    except DetectorUnavailable:
        error = "Face detection is unavailable on this server"
    except MemoryError:
        error = "The image could not be analysed with the available resources"
    except Exception as exc:  # any decoder/OpenCV failure must end as FAILED, not as a stuck PROCESSING
        error = "The image could not be analysed"
        logger.warning("image_processing_error image=%s error_type=%s", image.id, type(exc).__name__)

    db.execute(delete(Face).where(Face.image_id == image.id))
    if error is None:
        db.add_all(
            Face(
                image_id=image.id,
                face_index=index,
                x=face.x,
                y=face.y,
                width=face.width,
                height=face.height,
                quality_score=face.quality_score,
            )
            for index, face in enumerate(faces)
        )
    image.status = ImageStatus.FAILED if error else ImageStatus.READY
    image.processing_error = error
    image.processed_at = utc_now()
    db.commit()
    logger.info(
        "image_processed image=%s investigation=%s status=%s faces=%s duration_ms=%s",
        image.id, image.investigation_id, image.status.value, len(faces), round((time.perf_counter() - started) * 1000),
    )  # fmt: skip


# --- Reads and deletion -----------------------------------------------------------------------------

ImageRow = tuple[Image, int]  # (image, face count)


def _image_rows(investigation_id: int):  # noqa: ANN202 - a SQLAlchemy Select
    face_count = select(func.count(Face.id)).where(Face.image_id == Image.id).scalar_subquery()
    return select(Image, face_count).where(Image.investigation_id == investigation_id)


def list_images(db: Session, owner: User, investigation_id: int, limit: int, offset: int) -> tuple[list[ImageRow], int]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    total = db.scalar(select(func.count()).where(Image.investigation_id == investigation.id)) or 0
    rows = db.execute(
        _image_rows(investigation.id).order_by(Image.created_at.desc(), Image.id.desc()).limit(limit).offset(offset)
    )
    return [(image, count) for image, count in rows], total


def _owned_image(db: Session, owner: User, investigation_id: int, image_id: int) -> tuple[Investigation, Image]:
    investigation = get_owned_investigation(db, owner, investigation_id)
    image = db.scalar(select(Image).where(Image.id == image_id, Image.investigation_id == investigation.id))
    if image is None:
        raise NotFoundError("Image not found")
    return investigation, image


def get_image(db: Session, owner: User, investigation_id: int, image_id: int) -> ImageRow:
    investigation, image = _owned_image(db, owner, investigation_id, image_id)
    row = db.execute(_image_rows(investigation.id).where(Image.id == image.id)).one()
    return row[0], row[1]


def list_faces(db: Session, owner: User, investigation_id: int, image_id: int) -> list[Face]:
    _, image = _owned_image(db, owner, investigation_id, image_id)
    return list(db.scalars(select(Face).where(Face.image_id == image.id).order_by(Face.face_index)))


def get_image_file(db: Session, owner: User, investigation_id: int, image_id: int, storage: ImageStorage) -> tuple[Image, Path]:
    _, image = _owned_image(db, owner, investigation_id, image_id)
    path = storage.path(image.file_path)  # resolved by the server; re-checked to stay inside storage
    if not path.is_file():
        raise NotFoundError("Image file not found")
    return image, path


def delete_image(db: Session, owner: User, investigation_id: int, image_id: int, storage: ImageStorage) -> None:
    investigation, image = _owned_image(db, owner, investigation_id, image_id)
    relative_path = image.file_path
    db.delete(image)  # faces cascade (ORM + ON DELETE CASCADE)
    investigation.updated_at = utc_now()
    db.commit()
    storage.delete(relative_path)  # after commit: a failed commit never loses the file


def stored_paths(db: Session, investigation_id: int) -> list[str]:
    return list(db.scalars(select(Image.file_path).where(Image.investigation_id == investigation_id)))
