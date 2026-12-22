"""The similarity metric and ranking are plain, deterministic maths. These tests verify the maths only."""

import numpy as np
import pytest

from app.services.similarity_service import cosine_similarities, rank


def test_same_vector_scores_one() -> None:
    v = np.array([0.2, -0.5, 0.8])
    assert cosine_similarities(v, np.stack([v]))[0] == pytest.approx(1.0)


def test_orthogonal_and_opposite_vectors() -> None:
    scores = cosine_similarities(np.array([1.0, 0.0]), np.array([[0.0, 1.0], [-1.0, 0.0], [1.0, 1.0]]))
    assert scores == pytest.approx([0.0, -1.0, 2 ** -0.5])


def test_cosine_is_scale_invariant() -> None:
    assert cosine_similarities(np.array([2.0, 0.0]), np.array([[5.0, 5.0]]))[0] == pytest.approx(cosine_similarities(np.array([1.0, 0.0]), np.array([[1.0, 1.0]]))[0])


def test_rank_sorts_descending_with_stable_ties() -> None:
    assert rank([5, 3, 9, 1], np.array([0.4, 0.9, 0.9, 0.1]), threshold=0.0, top_k=10) == [(3, 0.9), (9, 0.9), (5, 0.4), (1, 0.1)]


def test_rank_applies_threshold_then_top_k() -> None:
    scores = np.array([0.95, 0.85, 0.75, 0.65, 0.2])
    assert [face for face, _ in rank([1, 2, 3, 4, 5], scores, threshold=0.7, top_k=2)] == [1, 2]
    assert [face for face, _ in rank([1, 2, 3, 4, 5], scores, threshold=0.7, top_k=10)] == [1, 2, 3]
    assert rank([1, 2], np.array([0.1, 0.2]), threshold=0.5, top_k=10) == []
    assert rank([], np.array([]), threshold=0.0, top_k=10) == []
