"""The real local detector (YuNet) on synthetic drawn faces, plus box/quality rules with a stub detector."""

import cv2
import numpy as np
import pytest

from app.cv.detection import RawDetection, YuNetFaceDetector, decode_oriented_bgr, detect_faces, quality_score
from tests.image_fixtures import canvas, draw_cartoon_face, faces_canvas, rotated_jpeg_with_exif_orientation


@pytest.fixture(scope="module")
def detector() -> YuNetFaceDetector:
    return YuNetFaceDetector()


class StubDetector:
    def __init__(self, *detections: RawDetection) -> None:
        self.detections = list(detections)

    def detect(self, image_bgr: np.ndarray) -> list[RawDetection]:
        return self.detections


def assert_valid(faces, width: int, height: int) -> None:
    for face in faces:
        assert face.x >= 0 and face.y >= 0 and face.width > 0 and face.height > 0
        assert face.x + face.width <= width and face.y + face.height <= height
        assert 0.0 <= face.quality_score <= 1.0


def test_no_face(detector: YuNetFaceDetector) -> None:
    assert detect_faces(canvas(), detector) == []


def test_one_face(detector: YuNetFaceDetector) -> None:
    [face] = detect_faces(faces_canvas(1), detector)
    assert_valid([face], 640, 480)
    assert 200 < face.x + face.width / 2 < 440  # centred where it was drawn


@pytest.mark.parametrize("count", [2, 3])
def test_multiple_faces_ordered_left_to_right(detector: YuNetFaceDetector, count: int) -> None:
    faces = detect_faces(faces_canvas(count, 900, 480), detector)
    assert len(faces) == count
    assert_valid(faces, 900, 480)
    assert [f.x for f in faces] == sorted(f.x for f in faces)


def test_large_image_boxes_are_in_original_coordinates(detector: YuNetFaceDetector) -> None:
    image = canvas(2560, 1920)  # downscaled by 0.5 to 1280 px for detection
    draw_cartoon_face(image, 1800, 900, 400)
    [face] = detect_faces(image, detector)
    assert_valid([face], 2560, 1920)
    # Box is reported in original pixels: centred near x=1800 and ~2x the detection-scale width.
    assert abs((face.x + face.width / 2) - 1800) < 60 and face.width > 250


def test_exif_rotated_upload_detected_in_display_orientation(detector: YuNetFaceDetector) -> None:
    image = decode_oriented_bgr(rotated_jpeg_with_exif_orientation(faces_canvas(1, 640, 480)))
    assert image.shape[:2] == (480, 640)
    assert len(detect_faces(image, detector)) == 1


def test_detection_is_deterministic(detector: YuNetFaceDetector) -> None:
    image = faces_canvas(2)
    assert detect_faces(image, detector) == detect_faces(image.copy(), detector)


def test_out_of_bounds_boxes_are_clamped() -> None:
    stub = StubDetector(RawDetection(-30, -20, 100, 100, 0.9), RawDetection(600, 440, 100, 100, 0.9))
    faces = detect_faces(canvas(640, 480), stub)
    assert [(f.x, f.y, f.width, f.height) for f in faces] == [(0, 0, 70, 80), (600, 440, 40, 40)]
    assert_valid(faces, 640, 480)


def test_degenerate_boxes_are_dropped() -> None:
    stub = StubDetector(
        RawDetection(10, 10, 3, 50, 0.9),  # too narrow
        RawDetection(700, 10, 50, 50, 0.9),  # entirely outside
        RawDetection(10, 10, 0, 0, 0.9),
        RawDetection(100, 100, 60, 60, 0.9),
    )
    assert [(f.x, f.y) for f in detect_faces(canvas(640, 480), stub)] == [(100, 100)]


def test_quality_score_reflects_size_and_sharpness() -> None:
    sharp = cv2.cvtColor(faces_canvas(1), cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(sharp, (31, 31), 0)
    big = quality_score(sharp, 220, 120, 200, 240, 0.9)
    assert 0.0 <= big <= 1.0
    assert quality_score(blurred, 220, 120, 200, 240, 0.9) < big
    assert quality_score(sharp, 300, 220, 30, 30, 0.9) < big
    assert quality_score(sharp, 220, 120, 200, 240, 0.9) == big  # deterministic
