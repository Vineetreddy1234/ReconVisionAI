from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.core.dependencies import CurrentUser, DbSession
from app.cv.storage import ImageStorage, get_image_storage
from app.models import Image
from app.schemas.image import FaceResponse, ImageListResponse, ImageResponse
from app.services import auto_analysis, image_service
from app.services.embedding_service import EmbeddingPipeline, get_embedding_pipeline
from app.services.image_service import ImagePipeline, get_image_pipeline
from app.services import timeline_service
from app.core.rate_limit import per_user
from app.services import audit_service
from app.schemas.common import MAX_OFFSET

router = APIRouter(prefix="/investigations/{investigation_id}/images", tags=["Images"])

Pipeline = Annotated[ImagePipeline, Depends(get_image_pipeline)]
Storage = Annotated[ImageStorage, Depends(get_image_storage)]
Analysis = Annotated[EmbeddingPipeline, Depends(get_embedding_pipeline)]


def _response(image: Image, face_count: int) -> ImageResponse:
    return ImageResponse(
        id=image.id,
        file_name=image.file_name,
        mime_type=image.mime_type,
        file_size=image.file_size,
        width=image.width,
        height=image.height,
        sha256=image.sha256,
        source_type=image.source_type,
        status=image.status,
        processing_error=image.processing_error,
        face_count=face_count,
        created_at=image.created_at,
        processed_at=image.processed_at,
    )


@router.post("", response_model=ImageResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[per_user("upload", "uploads_per_minute", 60)])
def upload_image(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    pipeline: Pipeline,
    analysis: Analysis,
    file: Annotated[UploadFile, File()],
    http: Request,
) -> ImageResponse:
    """Upload an image you are authorized to analyse (multipart field `file`; JPEG, PNG or WebP).

    The file is validated from its bytes, stored under a server-generated name, and face detection runs
    before the response. `status` is READY (with 0..N faces) or FAILED (with `processing_error`).
    The same file uploaded twice to one investigation returns 409. Detected faces are then embedded and
    evidence/correlations refreshed automatically."""
    data = file.file.read(pipeline.limits.max_bytes + 1)  # one byte over the limit is enough to reject
    image = image_service.upload_image(db, user, investigation_id, file.filename, data, pipeline)
    if image.faces:
        auto_analysis.refresh(db, user, investigation_id, analysis, embed=True)
    timeline_service.record_activity(db, investigation_id)
    audit_service.note(http, resource_id=image.id, faces=len(image.faces), image_status=image.status.value)
    return _response(image, len(image.faces))


@router.get("", response_model=ImageListResponse)
def list_images(
    investigation_id: int,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> ImageListResponse:
    rows, total = image_service.list_images(db, user, investigation_id, limit, offset)
    return ImageListResponse(items=[_response(*row) for row in rows], total=total, limit=limit, offset=offset)


@router.get("/{image_id}", response_model=ImageResponse)
def get_image(investigation_id: int, image_id: int, user: CurrentUser, db: DbSession) -> ImageResponse:
    return _response(*image_service.get_image(db, user, investigation_id, image_id))


@router.get("/{image_id}/faces", response_model=list[FaceResponse])
def list_faces(investigation_id: int, image_id: int, user: CurrentUser, db: DbSession) -> list[FaceResponse]:
    """Detected face regions, ordered left to right. Coordinates are pixels of the original image."""
    return [
        FaceResponse(
            id=face.id,
            face_index=face.face_index,
            x=face.x,
            y=face.y,
            width=face.width,
            height=face.height,
            quality_score=face.quality_score,
        )
        for face in image_service.list_faces(db, user, investigation_id, image_id)
    ]


@router.get(
    "/{image_id}/file",
    response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}},
)
def get_image_file(investigation_id: int, image_id: int, user: CurrentUser, db: DbSession, storage: Storage) -> FileResponse:
    """The stored image bytes, for the owner only. The server resolves the path; there is no public storage URL."""
    image, path = image_service.get_image_file(db, user, investigation_id, image_id, storage)
    extension = path.suffix.lstrip(".")
    return FileResponse(
        path,
        media_type=image.mime_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'inline; filename="image-{image.id}.{extension}"',
        },
    )


@router.delete("/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(investigation_id: int, image_id: int, user: CurrentUser, db: DbSession, storage: Storage) -> Response:
    """Delete the image, its face records and its stored file."""
    image_service.delete_image(db, user, investigation_id, image_id, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
