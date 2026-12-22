import hashlib
import io

import pytest
from PIL import Image

from app.cv.storage import ImageStorage
from app.cv.validation import ImageLimits, display_file_name, validate_image
from app.services.errors import PayloadTooLargeError, UnprocessableError
from tests.image_fixtures import EXE, HTML, PDF, SVG, ZIP, blank_image, faces_canvas, face_jpeg, rotated_jpeg_with_exif_orientation

LIMITS = ImageLimits(max_bytes=10 * 1024 * 1024, max_dimension=8000, max_pixels=40_000_000)


@pytest.mark.parametrize(("image_format", "mime", "extension"), [("JPEG", "image/jpeg", "jpg"), ("PNG", "image/png", "png"), ("WEBP", "image/webp", "webp")])
def test_supported_formats_accepted(image_format: str, mime: str, extension: str) -> None:
    data = blank_image(image_format, 64, 48)
    validated = validate_image(data, LIMITS)
    assert (validated.mime_type, validated.extension, validated.width, validated.height) == (mime, extension, 64, 48)
    assert validated.sha256 == hashlib.sha256(data).hexdigest()
    assert validated.size == len(data)


@pytest.mark.parametrize(
    "data",
    [SVG, HTML, PDF, ZIP, EXE, b"\x00\x01\x02 random binary", b"\x89PNG\r\n\x1a\n" + b"garbage" * 20],
    ids=["svg", "html", "pdf", "zip", "exe", "binary", "png-signature-garbage"],
)
def test_non_images_rejected(data: bytes) -> None:
    with pytest.raises(UnprocessableError) as exc_info:
        validate_image(data, LIMITS)
    assert exc_info.value.detail == "The file is not a valid JPEG, PNG or WebP image"


@pytest.mark.parametrize("image_format", ["GIF", "BMP", "TIFF"])
def test_other_real_image_formats_unsupported(image_format: str) -> None:
    with pytest.raises(UnprocessableError, match="Only JPEG, PNG and WebP"):
        validate_image(blank_image(image_format), LIMITS)


def test_truncated_jpeg_rejected() -> None:
    data = face_jpeg(1)
    with pytest.raises(UnprocessableError):
        validate_image(data[: len(data) // 2], LIMITS)


def test_empty_file_rejected() -> None:
    with pytest.raises(UnprocessableError, match="empty"):
        validate_image(b"", LIMITS)


def test_oversized_file_rejected_before_decoding() -> None:
    with pytest.raises(PayloadTooLargeError, match="at most 1 MB"):
        validate_image(b"\xff\xd8" + b"\x00" * (1024 * 1024), ImageLimits(1024 * 1024, 8000, 40_000_000))


@pytest.mark.parametrize(("width", "height"), [(9000, 10), (10, 9000)])
def test_oversized_dimensions_rejected(width: int, height: int) -> None:
    with pytest.raises(UnprocessableError, match="dimensions"):
        validate_image(blank_image("PNG", width, height), LIMITS)


def test_decompression_bomb_rejected_from_header() -> None:
    # 6000 x 6000 = 36 MP compresses to a few KB; a 10 MP limit must refuse it without decoding pixels.
    buffer = io.BytesIO()
    Image.new("1", (6000, 6000)).save(buffer, "PNG")
    assert len(buffer.getvalue()) < 100_000
    with pytest.raises(UnprocessableError, match="megapixels"):
        validate_image(buffer.getvalue(), ImageLimits(10 * 1024 * 1024, 8000, 10_000_000))


def test_exif_orientation_applied_to_dimensions() -> None:
    validated = validate_image(rotated_jpeg_with_exif_orientation(faces_canvas(1, 640, 480)), LIMITS)
    assert (validated.width, validated.height) == (640, 480)  # as browsers display it


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd.jpg", "passwd.jpg"),
        ("C:\\Users\\me\\Desktop\\holiday.png", "holiday.png"),
        ("evil\x00name\n.jpg", "evilname.jpg"),
        ("", "image.jpg"),
        (None, "image.jpg"),
        ("x" * 400 + ".jpg", "x" * 255),
    ],
)
def test_display_file_name_is_sanitised(raw: str | None, expected: str) -> None:
    assert display_file_name(raw, "jpg") == expected


# --- Storage ----------------------------------------------------------------------------------------


def test_storage_uses_generated_names_inside_root(tmp_path) -> None:
    storage = ImageStorage(tmp_path)
    relative = storage.save(b"bytes", "inv-7", "jpg")
    assert relative.startswith("images/inv-7/") and relative.endswith(".jpg")
    assert len(relative.rsplit("/", 1)[1]) == 32 + 4  # uuid4 hex + ".jpg"
    assert storage.read(relative) == b"bytes"
    assert storage.path(relative).is_relative_to(tmp_path.resolve())
    assert not list(tmp_path.rglob("*.part"))


@pytest.mark.parametrize(("folder", "extension"), [("../escape", "jpg"), ("inv-1/..", "jpg"), ("INV", "jpg"), ("inv-1", "svg"), ("inv-1", "jpg/../x")])
def test_storage_rejects_unsafe_folder_or_extension(tmp_path, folder: str, extension: str) -> None:
    with pytest.raises(ValueError):
        ImageStorage(tmp_path).save(b"x", folder, extension)


@pytest.mark.parametrize("relative", ["../outside.jpg", "images/../../outside.jpg", "/etc/passwd", "C:/Windows/win.ini"])
def test_storage_paths_cannot_escape_root(tmp_path, relative: str) -> None:
    with pytest.raises(ValueError):
        ImageStorage(tmp_path / "root").path(relative)


def test_storage_delete_is_idempotent(tmp_path) -> None:
    storage = ImageStorage(tmp_path)
    relative = storage.save(b"x", "datasets", "png")
    storage.delete(relative)
    storage.delete(relative)
    assert not storage.path(relative).exists()
