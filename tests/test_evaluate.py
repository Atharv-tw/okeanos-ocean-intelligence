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


def test_surface_level_is_excluded_from_the_sub_aggregate(truth):
    """The 0 m target is the SST input, so it must not flatter the headline.

    Stage A takes SST from GLORYS thetao at its shallowest level, and the 0 m
    target selects that same level - they are bit-identical. A model that is
    perfect at 0 m and useless below it should look useless.
    """
    pred = truth + 3.0
    pred[:, 0] = truth[:, 0]          # exactly right at the surface only

    r = evaluate.evaluate(pred, truth)
    assert np.isclose(r["rmse"][0], 0.0, atol=1e-5)
    # The all-levels mean is dragged down by the free level...
    assert r["rmse_mean"] < 3.0
    # ...but the comparison metric is not fooled.
    assert np.isclose(r["rmse_mean_sub"], 3.0, atol=1e-4)


def test_thermocline_aggregate_covers_50_to_200m(truth):
    """The band with operational value gets its own number."""
    from okeanos.grid import DEPTHS
    pred = truth.copy()
    band = (DEPTHS >= 50.0) & (DEPTHS <= 200.0)
    pred[:, band] += 2.0

    r = evaluate.evaluate(pred, truth)
    assert np.isclose(r["rmse_thermocline"], 2.0, atol=1e-4)
    assert r["rmse_mean_sub"] < r["rmse_thermocline"]


def test_regression_feature_names_follow_the_channel_count():
    """A fixed list sized for Stage A killed the first Stage B run.

    zip(..., strict=True) raised after every metric had been computed and
    printed but before any was written, so the run appeared to succeed in the
    log and left no record at all. The strictness was correct; the constant was
    not.
    """
    from okeanos.baselines.regression import EXTRA_FEATURES, feature_names
    from okeanos.grid import INPUT_VARS

    five = feature_names(5)
    seven = feature_names(7)
    assert len(five) == 5 + len(EXTRA_FEATURES)
    assert len(seven) == len(INPUT_VARS) + len(EXTRA_FEATURES)
    assert seven[:len(INPUT_VARS)] == list(INPUT_VARS)
    assert "uwnd" in seven and "uwnd" not in five
    # a count beyond the known channels must still produce matching lengths,
    # rather than raising somewhere far from the cause
    assert len(feature_names(9)) == 9 + len(EXTRA_FEATURES)
