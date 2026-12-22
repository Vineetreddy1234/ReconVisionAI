"""Local face detection with OpenCV's YuNet model (app/cv/models, MIT licensed, runs offline).

A detected face is "a face-like region in this image" - never an identification of anyone.
Coordinates are pixels in the EXIF-oriented original image: x = left, y = top, width, height.
"""

import threading
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np
from PIL import Image, ImageOps

MODEL_PATH = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
SCORE_THRESHOLD = 0.7  # YuNet confidence that a region is face-like (not identity)
NMS_THRESHOLD = 0.3
DETECTION_MAX_SIDE = 1280  # larger images are downscaled for detection, boxes mapped back
MIN_FACE_SIDE = 8  # boxes smaller than this after clamping are discarded
MAX_FACES = 100

cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)  # OpenCV prints backend notices otherwise


class DetectorUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class RawDetection:
    """Detector output in detection-image pixels, possibly out of bounds."""

    x: float
    y: float
    width: float
    height: float
    score: float
    # YuNet's full output row (box, 5 landmarks, score); needed to align faces for embeddings.
    row: tuple[float, ...] | None = None


@dataclass(frozen=True)
class DetectedFace:
    x: int
    y: int
    width: int
    height: int
    quality_score: float


class FaceDetector(Protocol):
    def detect(self, image_bgr: np.ndarray) -> list[RawDetection]: ...


class YuNetFaceDetector:
    def __init__(self, model_path: Path = MODEL_PATH) -> None:
        if not model_path.is_file():
            raise DetectorUnavailable("face detection model file is missing")
        try:
            self._detector = cv2.FaceDetectorYN.create(str(model_path), "", (320, 320), SCORE_THRESHOLD, NMS_THRESHOLD, MAX_FACES)
        except cv2.error:
            raise DetectorUnavailable("face detection model could not be loaded") from None
        # ponytail: one detector instance shared by all requests, so calls are serialized; a small pool
        # would be needed if many uploads must be processed in parallel.
        self._lock = threading.Lock()

    def detect(self, image_bgr: np.ndarray) -> list[RawDetection]:
        height, width = image_bgr.shape[:2]
        with self._lock:
            self._detector.setInputSize((width, height))
            _, faces = self._detector.detect(image_bgr)
        if faces is None:
            return []
        return [
            RawDetection(float(f[0]), float(f[1]), float(f[2]), float(f[3]), float(f[14]), tuple(float(v) for v in f))
            for f in faces
        ]


@lru_cache
def get_face_detector() -> FaceDetector:
    """FastAPI dependency; loaded once. Tests override it to simulate detector failures."""
    return YuNetFaceDetector()


def decode_oriented_bgr(data: bytes) -> np.ndarray:
    """Decode with EXIF orientation applied (as browsers display it), as an 8-bit BGR array."""
    with Image.open(BytesIO(data)) as image:
        rgb = ImageOps.exif_transpose(image).convert("RGB")
    return cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)


def detection_view(image_bgr: np.ndarray) -> tuple[np.ndarray, float]:
    """The (possibly downscaled) image the detector sees, and its scale relative to the original.
    Shared with embedding so both stages see exactly the same pixels."""
    height, width = image_bgr.shape[:2]
    scale = min(1.0, DETECTION_MAX_SIDE / max(width, height))
    if scale == 1.0:
        return image_bgr, scale
    return cv2.resize(image_bgr, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA), scale


def detect_faces(image_bgr: np.ndarray, detector: FaceDetector) -> list[DetectedFace]:
    height, width = image_bgr.shape[:2]
    detection_image, scale = detection_view(image_bgr)
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    faces = []
    for raw in detector.detect(detection_image)[:MAX_FACES]:
        box = _clamped_box(raw, scale, width, height)
        if box is not None:
            faces.append(DetectedFace(*box, quality_score=quality_score(gray, *box, detector_score=raw.score)))
    return sorted(faces, key=lambda face: (face.x, face.y))  # stable reading order -> face_index


def _clamped_box(raw: RawDetection, scale: float, width: int, height: int) -> tuple[int, int, int, int] | None:
    """Map back to original-image pixels and clip to the image; drop boxes that end up too small."""
    left = max(0, int(round(raw.x / scale)))
    top = max(0, int(round(raw.y / scale)))
    right = min(width, int(round((raw.x + raw.width) / scale)))
    bottom = min(height, int(round((raw.y + raw.height) / scale)))
    if right - left < MIN_FACE_SIDE or bottom - top < MIN_FACE_SIDE:
        return None
    return left, top, right - left, bottom - top


def quality_score(gray: np.ndarray, x: int, y: int, width: int, height: int, detector_score: float) -> float:
    """Technical image-quality heuristic for a face region, 0.0-1.0. Deterministic.

    Combines region size (bigger is more usable), sharpness (variance of the Laplacian), exposure
    (distance of mean brightness from mid-grey) and the detector's face-likeness score. It describes
    the *image region*; it is not a statement about any person and not an identity confidence.
    """
    crop = cv2.resize(gray[y : y + height, x : x + width], (112, 112), interpolation=cv2.INTER_AREA)
    size = min(1.0, min(width, height) / 112)
    sharpness = min(1.0, float(cv2.Laplacian(crop, cv2.CV_64F).var()) / 300)
    exposure = 1.0 - abs(float(crop.mean()) - 127.5) / 127.5
    score = 0.35 * size + 0.30 * sharpness + 0.15 * exposure + 0.20 * min(1.0, max(0.0, detector_score))
    return round(min(1.0, max(0.0, score)), 3)
