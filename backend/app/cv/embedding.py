"""Local face embeddings with OpenCV's SFace model (FaceRecognizerSF, Apache-2.0, runs offline).

Pipeline per stored face: decode the oriented image -> the same detection view as Phase 6 -> re-run
YuNet to recover the face's 5 landmarks (matched to the stored box by IoU) -> SFace alignCrop (112x112,
similarity transform on the landmarks) -> SFace feature (128 floats) -> L2-normalise -> float32.

An embedding describes visual appearance of an image region. Comparing two embeddings measures visual
similarity only; it never identifies anyone.
"""

import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from app.cv.fetch_models import MODELS_DIR, SFACE

MATCH_MIN_IOU = 0.5
VECTOR_DTYPE = np.dtype("<f4")  # stored as little-endian float32 bytes


class EmbeddingModelUnavailable(RuntimeError):
    pass


class FaceNotAligned(ValueError):
    """The stored face box could not be matched to a detection with landmarks."""


@dataclass(frozen=True)
class EmbeddingModelInfo:
    name: str
    version: str
    dimension: int

    @property
    def key(self) -> str:
        """Identifier stored with similarity results; results from different models are never mixed."""
        return f"{self.name}_{self.version}"


SFACE_INFO = EmbeddingModelInfo(name="sface", version="2021dec", dimension=128)


class FaceEmbedder(Protocol):
    info: EmbeddingModelInfo

    def embed(self, detection_image: np.ndarray, landmarks_row: tuple[float, ...]) -> np.ndarray: ...


class SFaceEmbedder:
    info = SFACE_INFO

    def __init__(self, model_path: Path = MODELS_DIR / SFACE.name) -> None:
        if not model_path.is_file():
            raise EmbeddingModelUnavailable("face embedding model is not installed")
        try:
            self._model = cv2.FaceRecognizerSF.create(str(model_path), "")
        except cv2.error:
            raise EmbeddingModelUnavailable("face embedding model could not be loaded") from None
        # ponytail: one shared model, calls serialized; a pool would be needed for parallel batches.
        self._lock = threading.Lock()

    def embed(self, detection_image: np.ndarray, landmarks_row: tuple[float, ...]) -> np.ndarray:
        with self._lock:
            aligned = self._model.alignCrop(detection_image, np.asarray(landmarks_row, dtype=np.float32))
            feature = self._model.feature(aligned)
        return normalize(feature)


@lru_cache
def get_face_embedder() -> FaceEmbedder:
    """FastAPI dependency; loaded once. Raises EmbeddingModelUnavailable if the weights are missing."""
    return SFaceEmbedder()


def normalize(vector: np.ndarray) -> np.ndarray:
    flat = np.asarray(vector, dtype=np.float64).ravel()
    norm = float(np.linalg.norm(flat))
    if not np.isfinite(norm) or norm == 0.0 or not np.all(np.isfinite(flat)):
        raise ValueError("embedding is not a finite non-zero vector")
    return (flat / norm).astype(VECTOR_DTYPE)


def to_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=VECTOR_DTYPE).tobytes()


def from_bytes(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype=VECTOR_DTYPE)


def iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    overlap_w = max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
    overlap_h = max(0.0, min(ay + ah, by + bh) - max(ay, by))
    intersection = overlap_w * overlap_h
    union = aw * ah + bw * bh - intersection
    return intersection / union if union > 0 else 0.0


def landmarks_for(box_in_original: tuple[int, int, int, int], scale: float, rows: list[tuple[float, ...]]) -> tuple[float, ...]:
    """The detection row (in detection-view pixels) that corresponds to a stored face box."""
    x, y, w, h = (value * scale for value in box_in_original)
    best = max(rows, key=lambda row: iou((x, y, w, h), row[:4]), default=None)
    if best is None or iou((x, y, w, h), best[:4]) < MATCH_MIN_IOU:
        raise FaceNotAligned("no landmarks for this face")
    return best
