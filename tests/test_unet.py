"""The model's contract with the rest of the pipeline.

Only two things about the architecture are actually load-bearing, and both are
easy to break silently: the output has to land on the exact 101 x 241 x 15 grid
every metric assumes, and the input channel count has to follow the data rather
than a constant, because Stage B adds winds.
"""

import pytest
import torch

from okeanos.grid import DEPTHS, N_DEPTH, N_INPUT, N_LAT, N_LON
from okeanos.models import UNet

STAGE_A_INPUTS = 5


@pytest.fixture
def model():
    return UNet(in_channels=STAGE_A_INPUTS, base_channels=8, depth=2, dropout=0.0)


def test_output_is_exactly_the_target_grid(model):
    """(batch, 15, 101, 241) - not approximately, exactly."""
    out = model(torch.zeros(2, STAGE_A_INPUTS, N_LAT, N_LON))
    assert out.shape == (2, N_DEPTH, N_LAT, N_LON)


def test_grid_is_not_divisible_by_the_downsampling_factor():
    """Guards the assumption the padding exists for.

    If someone ever 'simplifies' the pad/crop away, this records why it was
    there: 101 and 241 are both indivisible by 2**depth.
    """
    for depth in (2, 3, 4):
        assert N_LAT % 2 ** depth or N_LON % 2 ** depth


@pytest.mark.parametrize("in_channels", [STAGE_A_INPUTS, N_INPUT])
def test_input_channel_count_is_a_parameter(in_channels):
    """Stage A feeds 5 channels, Stage B will feed 7. Neither is hardcoded."""
    net = UNet(in_channels=in_channels, base_channels=8, depth=2)
    out = net(torch.zeros(1, in_channels, N_LAT, N_LON))
    assert out.shape == (1, N_DEPTH, N_LAT, N_LON)


def test_wrong_input_channel_count_is_rejected(model):
    with pytest.raises(ValueError, match="input channels"):
        model(torch.zeros(1, STAGE_A_INPUTS + 1, N_LAT, N_LON))


@pytest.mark.parametrize("shape", [(16, 16), (33, 47), (101, 241), (64, 128)])
def test_arbitrary_spatial_sizes_are_preserved(shape):
    net = UNet(in_channels=3, base_channels=4, depth=2)
    out = net(torch.zeros(1, 3, *shape))
    assert out.shape[-2:] == shape


def test_forward_is_finite(model):
    x = torch.randn(2, STAGE_A_INPUTS, N_LAT, N_LON)
    assert torch.isfinite(model(x)).all()


def test_every_parameter_receives_a_gradient(model):
    """A skip wired to the wrong tensor leaves a whole branch unreachable."""
    out = model(torch.randn(1, STAGE_A_INPUTS, N_LAT, N_LON))
    out.square().mean().backward()
    dead = [n for n, p in model.named_parameters() if p.grad is None]
    assert not dead, f"no gradient reached: {dead}"


def test_capacity_follows_the_config():
    small = UNet(in_channels=5, base_channels=8, depth=2).num_parameters()
    wide = UNet(in_channels=5, base_channels=16, depth=2).num_parameters()
    deep = UNet(in_channels=5, base_channels=8, depth=3).num_parameters()
    assert small < wide
    assert small < deep


def test_eval_mode_is_deterministic():
    """GroupNorm, not BatchNorm: the answer must not depend on batch company."""
    net = UNet(in_channels=3, base_channels=8, depth=2, dropout=0.5).eval()
    x = torch.randn(3, 3, 32, 48)
    with torch.no_grad():
        alone = net(x[:1])
        together = net(x)
    assert torch.allclose(alone[0], together[0], atol=1e-5)


def test_describe_reports_shape_and_size(model):
    text = model.describe()
    assert "in=5" in text
    assert "params=" in text


def test_rejects_degenerate_configuration():
    with pytest.raises(ValueError):
        UNet(in_channels=0)
    with pytest.raises(ValueError):
        UNet(in_channels=5, depth=0)


def test_model_fits_a_four_gigabyte_budget_at_the_default_batch():
    """Parameter + Adam state footprint of the shipped config.

    Weights, gradients and two Adam moments are four copies of every parameter.
    This is the fixed cost before a single activation; if the default config
    ever drifts past ~1 GB there is no room left for the batch on a 4 GB card.
    """
    net = UNet(in_channels=5, base_channels=48, depth=4)
    gib = 4 * 4 * net.num_parameters() / 1024 ** 3
    assert gib < 1.0, f"optimizer state alone is {gib:.2f} GiB"


def test_output_channels_default_to_the_grid_depth_count():
    """The 15 levels come from grid.py, never from a literal in the model."""
    net = UNet(in_channels=5, base_channels=4, depth=1)
    assert net.outc.out_channels == N_DEPTH == len(DEPTHS)
