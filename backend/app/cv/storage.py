"""Server-controlled private file storage. Clients never supply a path or file name.

Layout: <storage_dir>/<area>/<folder>/<uuid>.<ext>: area "images" (uploads) or "reports" (generated
exports, Phase 10); <folder> is server-generated ("inv-12" for an investigation, "datasets" for
authorized dataset images). The database stores only
the path relative to the storage root, and every path is re-checked to stay inside that root.
"""

import os
import re
import uuid
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

_FOLDER = re.compile(r"[a-z0-9-]+")
_EXTENSIONS = {"images": {"jpg", "png", "webp"}, "reports": {"pdf", "json", "xlsx", "zip"}}


class ImageStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def save(self, data: bytes, folder: str, extension: str, area: str = "images") -> str:
        if not _FOLDER.fullmatch(folder) or extension not in _EXTENSIONS.get(area, ()):
            raise ValueError("invalid storage area, folder or extension")
        relative = f"{area}/{folder}/{uuid.uuid4().hex}.{extension}"
        target = self.path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".part")
        temporary.write_bytes(data)
        os.replace(temporary, target)  # atomic: readers never see a half-written file
        return relative

    def path(self, relative: str) -> Path:
        if not relative or relative.startswith(("/", "\\")) or (len(relative) >= 2 and relative[1] == ":"):
            raise ValueError("path escapes the storage root")
        resolved = (self.root / relative).resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError("path escapes the storage root")
        return resolved

    def read(self, relative: str) -> bytes:
        return self.path(relative).read_bytes()

    def delete(self, relative: str) -> None:
        self.path(relative).unlink(missing_ok=True)


@lru_cache
def get_image_storage() -> ImageStorage:
    return ImageStorage(Path(get_settings().storage_dir))
