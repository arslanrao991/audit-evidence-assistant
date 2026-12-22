"""Unit tests for the similarity maths. embed() calls Azure, so it is not tested here."""

import pytest

from audit_assistant.embeddings import cosine_similarity


def test_same_direction_scores_one_whatever_the_length():
    assert cosine_similarity([1.0, 2.0], [10.0, 20.0]) == pytest.approx(1.0)


def test_unrelated_directions_score_zero():
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


# Comparing vectors from two different embedding models is a real mistake: fail loudly.
def test_vectors_of_different_sizes_are_rejected():
    with pytest.raises(ValueError):
        cosine_similarity([1.0, 2.0], [1.0, 2.0, 3.0])
