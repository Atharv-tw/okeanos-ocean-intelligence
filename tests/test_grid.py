"""The grid is load-bearing: model shapes, metrics and the deck all cite it.

These lock the numbers stated in the problem statement so a careless edit to
grid.py fails here rather than silently producing a model of the wrong shape.
"""

import numpy as np

from okeanos import grid


def test_grid_dimensions_match_problem_statement():
    assert grid.N_LAT == 101
    assert grid.N_LON == 241
    assert grid.N_LAT * grid.N_LON == 24_341


def test_domain_bounds_are_inclusive():
    assert grid.LAT[0] == 5.0 and grid.LAT[-1] == 30.0
    assert grid.LON[0] == 45.0 and grid.LON[-1] == 105.0


def test_resolution_is_uniform_quarter_degree():
    for axis in (grid.LAT, grid.LON):
        steps = np.diff(axis)
        assert np.allclose(steps, 0.25)


def test_fifteen_depth_levels_zero_to_1000():
    assert grid.N_DEPTH == 15
    assert grid.DEPTHS[0] == 0
    assert grid.DEPTHS[-1] == 1000
    assert np.all(np.diff(grid.DEPTHS) > 0), "depths must be strictly increasing"


def test_seven_input_channels_in_fixed_order():
    assert grid.N_INPUT == 7
    assert grid.INPUT_VARS == [
        "sst", "sss", "sla", "ucur", "vcur", "uwnd", "vwnd"
    ]


def test_shape_helpers_agree():
    assert grid.target_shape() == (15, 101, 241)
    assert grid.input_shape() == (7, 101, 241)
    assert grid.grid_shape() == (101, 241)


def test_splits_do_not_overlap_in_time():
    """A leaked day between splits would inflate every score we report."""
    spans = [(np.datetime64(a), np.datetime64(b)) for a, b in grid.SPLITS.values()]
    spans.sort()
    for (_, end_prev), (start_next, _) in zip(spans, spans[1:], strict=False):
        assert end_prev < start_next, "split ranges overlap"


def test_splits_are_chronological_train_before_test():
    train_end = np.datetime64(grid.SPLITS["train"][1])
    val_start = np.datetime64(grid.SPLITS["val"][0])
    test_start = np.datetime64(grid.SPLITS["test"][0])
    assert train_end < val_start < test_start
