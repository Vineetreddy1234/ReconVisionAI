"""Decide whether uploaded bytes are an acceptable image, from the bytes themselves.

The browser's filename, extension and Content-Type are never trusted. Limits are checked from the
image header *before* pixels are decoded, so oversized or decompression-bomb images are refused
cheaply. EXIF is not read or stored, except for the orientation tag, which is applied so that
stored dimensions (and face coordinates) match how browsers display the image.
"""

import hashlib
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.services.errors import PayloadTooLargeError, UnprocessableError

# Pillow format name -> (MIME type, file extension). Deliberately small: no SVG, GIF, TIFF, BMP, ...
SUPPORTED_FORMATS = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}

NOT_AN_IMAGE = "The file is not a valid JPEG, PNG or WebP image"


@dataclass(frozen=True)
class ImageLimits:
    max_bytes: int
    max_dimension: int
    max_pixels: int

    @classmethod
    def from_settings(cls) -> "ImageLimits":
        settings = get_settings()
        return cls(settings.max_image_size_mb * 1024 * 1024, settings.max_image_dimension, settings.max_image_pixels)


@dataclass(frozen=True)
class ValidatedImage:
    mime_type: str
    extension: str
    width: int  # after applying EXIF orientation
    height: int
    sha256: str
    size: int


def validate_image(data: bytes, limits: ImageLimits) -> ValidatedImage:
    if len(data) > limits.max_bytes:
        raise PayloadTooLargeError(f"Images must be at most {limits.max_bytes // (1024 * 1024)} MB")
    if not data:
        raise UnprocessableError("The file is empty")
    try:
        with Image.open(BytesIO(data)) as header:  # lazy: parses the header only
            if header.format not in SUPPORTED_FORMATS:
                raise UnprocessableError("Only JPEG, PNG and WebP images are supported")
            image_format = header.format
            _check_dimensions(*header.size, limits)
            header.verify()
        with Image.open(BytesIO(data)) as image:
            oriented = ImageOps.exif_transpose(image)  # fully decodes; corrupt pixel data fails here
            width, height = oriented.size
    except (UnprocessableError, PayloadTooLargeError):
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise UnprocessableError(NOT_AN_IMAGE) from None
    mime_type, extension = SUPPORTED_FORMATS[image_format]
    return ValidatedImage(mime_type, extension, width, height, hashlib.sha256(data).hexdigest(), len(data))


def _check_dimensions(width: int, height: int, limits: ImageLimits) -> None:
    if width < 1 or height < 1:
        raise UnprocessableError(NOT_AN_IMAGE)
    if width > limits.max_dimension or height > limits.max_dimension or width * height > limits.max_pixels:
        raise UnprocessableError(
            f"Image dimensions must be at most {limits.max_dimension} px per side "
            f"and {limits.max_pixels // 1_000_000} megapixels in total"
        )


def display_file_name(raw: str | None, extension: str) -> str:
    """A safe label for the UI. Never used to build a path: storage names are server-generated."""
    name = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]  # drop any client-side directories
    name = "".join(char for char in name if char.isprintable()).strip()[:255]
    return name or f"image.{extension}"
