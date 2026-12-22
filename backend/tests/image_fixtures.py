"""Synthetic test images, generated in code. No photographs of real people are used anywhere in the tests."""

import io

import cv2
import numpy as np
from PIL import Image

BACKGROUND = (90, 110, 100)  # BGR


def draw_cartoon_face(
    canvas: np.ndarray,
    cx: int,
    cy: int,
    size: int,
    *,
    skin=(150, 180, 220),
    eye_spacing: float = 0.17,
    mouth_width: float = 0.13,
    brow_tilt: float = 0.0,
) -> None:
    """A simple drawn face (skin oval, eyes, brows, nose, mouth) that YuNet recognises as face-like.
    The keyword arguments produce visibly different synthetic faces for similarity tests."""
    s = size
    cv2.ellipse(canvas, (cx, cy), (int(s * 0.42), int(s * 0.55)), 0, 0, 360, skin, -1)
    for side in (-1, 1):
        ex, ey = int(cx + side * eye_spacing * s), int(cy - 0.1 * s)
        cv2.ellipse(canvas, (ex, ey), (int(s * 0.08), int(s * 0.045)), 0, 0, 360, (255, 255, 255), -1)
        cv2.circle(canvas, (ex, ey), int(s * 0.035), (40, 30, 30), -1)
        tilt = int(side * brow_tilt * s)
        cv2.line(canvas, (ex - int(s * 0.09), ey - int(s * 0.09) - tilt), (ex + int(s * 0.09), ey - int(s * 0.1) + tilt), (40, 40, 60), max(2, s // 40))
    cv2.line(canvas, (cx, cy - int(s * 0.05)), (cx - int(s * 0.04), cy + int(s * 0.12)), (110, 140, 190), max(2, s // 50))
    cv2.ellipse(canvas, (cx, cy + int(s * 0.27)), (int(s * mouth_width), int(s * 0.05)), 0, 0, 180, (60, 60, 160), max(2, s // 35))


def canvas(width: int = 640, height: int = 480) -> np.ndarray:
    return np.full((height, width, 3), BACKGROUND, np.uint8)


def faces_canvas(count: int, width: int = 640, height: int = 480) -> np.ndarray:
    image = canvas(width, height)
    # The drawn faces are recognised at roughly 120-220 px; larger cartoons lack the texture YuNet expects.
    size = min(200, height // 2, width // (count + 1)) if count else 0
    for index in range(count):
        draw_cartoon_face(image, int(width * (index + 1) / (count + 1)), height // 2, size)
    return image


def encode(image_bgr: np.ndarray, image_format: str = "JPEG", **save_options) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)).save(buffer, image_format, **save_options)
    return buffer.getvalue()


def face_jpeg(count: int = 1, **kwargs) -> bytes:
    return encode(faces_canvas(count, **kwargs))


def blank_image(image_format: str = "PNG", width: int = 64, height: int = 48, color=(10, 200, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, image_format)
    return buffer.getvalue()


def rotated_jpeg_with_exif_orientation(image_bgr: np.ndarray) -> bytes:
    """Pixels stored rotated 90° with EXIF Orientation=6, like phone cameras do."""
    stored = cv2.rotate(image_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90° CW to display
    return encode(stored, "JPEG", exif=exif)


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><script>alert(1)</script></svg>'
HTML = b"<!doctype html><html><body><img src=x onerror=alert(1)></body></html>"
PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << >>\n%%EOF"
ZIP = b"PK\x03\x04" + b"\x00" * 60
EXE = b"MZ\x90\x00" + b"\x00" * 60
