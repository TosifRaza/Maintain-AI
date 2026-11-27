"""Risk-band boundary tests (docs/03 item 8; authorization section 13).

The approved heuristic bands on the estimated failure score:
    Low       : score <  0.30
    Moderate  : 0.30 <= score < 0.70
    High      : score >= 0.70

The band is a display bucket ONLY - the predicted class always comes from
the trained pipeline's predict(), never from the band.
"""

from __future__ import annotations

import pytest

from ml.predict import BAND_HIGH, BAND_LOW, predict_record, risk_band

from backend.tests.conftest import BAND_BOUNDARY_SCORES, IN_RANGE_RECORD, RISKY_IN_RANGE_RECORD


@pytest.mark.parametrize("score,expected", BAND_BOUNDARY_SCORES)
def test_band_boundaries_exact(score, expected):
    assert risk_band(score) == expected


def test_band_constants_match_approved_definition():
    assert BAND_LOW == 0.30
    assert BAND_HIGH == 0.70


def test_band_is_monotonic_display_bucket():
    assert risk_band(0.29) == "Low"
    assert risk_band(0.30) == "Moderate"
    assert risk_band(0.69) == "Moderate"
    assert risk_band(0.70) == "High"


def test_band_is_independent_of_the_predicted_class(client):
    """Class comes from predict(); the band only buckets the score.

    For the Decision Tree, class 1 <=> score >= 0.5 (the predict() decision
    threshold), so a Moderate band (score 0.5-0.7) can coexist with class 1;
    the band label must never flip or replace the class.
    """
    registry = client.app.state.model
    for record in (dict(IN_RANGE_RECORD), dict(RISKY_IN_RANGE_RECORD)):
        result = predict_record(registry.pipeline, registry.metadata, record)
        score = result["estimated_failure_score"]
        assert risk_band(score) == result["risk_band"]
        expected_class = 1 if score >= 0.5 else 0
        assert result["predicted_class"] == expected_class
