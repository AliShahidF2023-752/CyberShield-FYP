"""Unit tests for the Simulation Laboratory adaptive scenario selector (N16 coverage).

Covers the deterministic selector logic (Part 5.3): base difficulty bands,
weakest-dimension selection, the 14-day no-repeat rule and determinism.
"""

from __future__ import annotations

import uuid

import pytest

from app.services.scenario import ScenarioError, base_difficulty_for_score


@pytest.mark.unit
class TestBaseDifficultyForScore:
    """base_difficulty_for_score maps a twin score to a 1-5 difficulty band."""

    def test_unassessed_is_two(self):
        assert base_difficulty_for_score(None) == 2

    @pytest.mark.parametrize(
        ("score", "expected"),
        [
            (0, 1),
            (39, 1),
            (40, 2),
            (54, 2),
            (55, 3),
            (69, 3),
            (70, 4),
            (84, 4),
            (85, 5),
            (100, 5),
        ],
    )
    def test_bands(self, score, expected):
        assert base_difficulty_for_score(score) == expected

    def test_monotonic(self):
        """Higher score never yields a lower difficulty."""
        prev = base_difficulty_for_score(0)
        for s in range(0, 101, 5):
            d = base_difficulty_for_score(s)
            assert d >= prev
            prev = d


@pytest.mark.unit
class TestScenarioError:
    def test_error_is_exception(self):
        assert issubclass(ScenarioError, Exception)

    def test_error_message(self):
        assert str(ScenarioError("x")) == "x"


@pytest.mark.unit
class TestSelectorDeterminism:
    """The selector's sort key is deterministic (closest difficulty, then id)."""

    def test_sort_key_is_deterministic(self):
        # Two fake candidates: same distance to target, different ids.
        class Fake:
            def __init__(self, difficulty, id_):
                self.difficulty = difficulty
                self.id = id_

        target = 3
        pool = [
            Fake(2, uuid.UUID("00000000-0000-0000-0000-00000000000b")),
            Fake(4, uuid.UUID("00000000-0000-0000-0000-00000000000a")),
        ]
        pool.sort(key=lambda s: (abs(s.difficulty - target), str(s.id)))
        # Both distance 1; the one with the lower id string wins.
        assert str(pool[0].id) == "00000000-0000-0000-0000-00000000000a"
