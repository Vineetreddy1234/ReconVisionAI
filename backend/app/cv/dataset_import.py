"""Import an authorized image dataset folder: python -m app.cv.dataset_import ../datasets/authorized/<name>

The folder must contain SOURCE.md recording where the images come from and the consent/licence basis
(see datasets/README.md); without it nothing is imported. Images go through the same validation,
hashing, storage and face detection as uploads, and are stored as AUTHORIZED_DATASET images with no
investigation. They are not exposed through the API in Phase 6; Phase 7 (similarity) consumes them.
"""

import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cv.validation import display_file_name, validate_image
from app.db.database import SessionLocal
from app.models import Image, ImageSourceType, ImageStatus
from app.services.errors import ServiceError
from app.services.image_service import ImagePipeline, get_image_pipeline, process_image

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass
class ImportSummary:
    imported: int = 0
    duplicates: int = 0
    rejected: list[tuple[str, str]] = field(default_factory=list)  # (file name, reason)


def import_dataset(db: Session, folder: Path, pipeline: ImagePipeline) -> ImportSummary:
    folder = folder.resolve()
    if not (folder / "SOURCE.md").is_file():
        raise ValueError(f"{folder} has no SOURCE.md: record the dataset's source and consent basis first")
    summary = ImportSummary()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES):
        if path.stat().st_size > pipeline.limits.max_bytes:
            summary.rejected.append((path.name, "file too large"))
            continue
        data = path.read_bytes()
        try:
            validated = validate_image(data, pipeline.limits)
        except ServiceError as exc:
            summary.rejected.append((path.name, exc.detail))
            continue
        duplicate = db.scalar(
            select(Image.id).where(Image.investigation_id.is_(None), Image.sha256 == validated.sha256)
        )
        if duplicate:
            summary.duplicates += 1
            continue
        image = Image(
            investigation_id=None,
            file_name=display_file_name(path.name, validated.extension),
            file_path=pipeline.storage.save(data, "datasets", validated.extension),
            mime_type=validated.mime_type,
            sha256=validated.sha256,
            width=validated.width,
            height=validated.height,
            file_size=validated.size,
            source_type=ImageSourceType.AUTHORIZED_DATASET,
            status=ImageStatus.PENDING,
        )
        db.add(image)
        db.commit()
        process_image(db, image, pipeline)
        summary.imported += 1
    return summary


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m app.cv.dataset_import <dataset folder containing SOURCE.md>")
        return 2
    try:
        with SessionLocal() as db:
            summary = import_dataset(db, Path(argv[0]), get_image_pipeline())
    except ValueError as exc:
        print(f"Not imported: {exc}")
        return 1
    print(f"Imported {summary.imported}, skipped {summary.duplicates} duplicate(s), rejected {len(summary.rejected)}.")
    for name, reason in summary.rejected:
        print(f"  rejected {name}: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
