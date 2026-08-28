"""Metrics decide which model we ship, so they get tested on known answers.

The land-mask cases matter most: an unmasked metric silently scores predictions
over land, which is the classic way this kind of project reports a number that
cannot be reproduced.
"""

import numpy as np
import pytest

from okeanos import evaluate
from okeanos.grid import N_DEPTH

SHAPE = (6, N_DEPTH, 8, 9)


@pytest.fixture
def truth():
    rng = np.random.default_rng(0)
    return rng.normal(20.0, 3.0, SHAPE).astype("float32")


def test_perfect_prediction_scores_zero_error(truth):
    r = evaluate.evaluate(truth, truth)
    assert np.allclose(r["rmse"], 0.0, atol=1e-5)
    assert np.allclose(r["bias"], 0.0, atol=1e-5)
    assert np.allclose(r["corr"], 1.0, atol=1e-5)


def test_constant_offset_is_reported_as_bias(truth):
    r = evaluate.evaluate(truth + 2.0, truth)
    assert np.allclose(r["bias"], 2.0, atol=1e-4)
    assert np.allclose(r["rmse"], 2.0, atol=1e-4)
    # A pure offset does not change ranking, so correlation stays perfect.
    assert np.allclose(r["corr"], 1.0, atol=1e-5)


def test_bias_sign_is_positive_when_model_runs_warm(truth):
    assert np.all(evaluate.evaluate(truth + 1.0, truth)["bias"] > 0)
    assert np.all(evaluate.evaluate(truth - 1.0, truth)["bias"] < 0)


def test_metrics_are_reported_per_depth_level(truth):
    r = evaluate.evaluate(truth, truth)
    for key in ("rmse", "bias", "corr"):
        assert r[key].shape == (N_DEPTH,)


def test_land_cells_are_excluded_from_scoring(truth):
    """Garbage over land must not move the numbers when a mask is supplied."""
    mask = np.ones(SHAPE[2:], dtype=bool)
    mask[:3] = False                       # first three rows are "land"

    polluted = truth.copy()
    polluted[:, :, :3] = 999.0             # wildly wrong, but only over land

    clean = evaluate.evaluate(truth, truth, mask)
    dirty = evaluate.evaluate(polluted, truth, mask)
    assert np.allclose(clean["rmse"], dirty["rmse"], atol=1e-5)


def test_unmasked_scoring_is_corrupted_by_land(truth):
    """The converse: without the mask, land wrecks the metric. This is why the
    mask is not optional."""
    polluted = truth.copy()
    polluted[:, :, :3] = 999.0
    assert np.all(evaluate.evaluate(polluted, truth)["rmse"] > 100)


def test_nans_are_ignored(truth):
    pred = truth.copy()
    pred[0, 0, 0, 0] = np.nan
    r = evaluate.evaluate(pred, truth)
    assert np.isfinite(r["rmse"]).all()


def test_report_renders_every_depth(truth):
    text = evaluate.report(evaluate.evaluate(truth, truth), name="unit-test")
    assert "unit-test" in text
    for d in (0, 100, 1000):
        assert str(d) in text
