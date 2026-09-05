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


# --------------------------------------------------------------------------
# The embedding (Gap 3): compact latent, and the skip-free arm that measures it
# --------------------------------------------------------------------------

def test_encode_returns_the_bottleneck_the_forward_pass_uses():
    """The problem statement is named for this tensor; nothing could reach it.

    `forward` computed the bottleneck and consumed it in the same expression,
    so no analysis, figure or API could ever look at the representation the PS
    calls the point of the project.
    """
    m = UNet(in_channels=5, base_channels=16, depth=4).eval()
    x = torch.zeros(2, 5, N_LAT, N_LON)
    z = m.encode(x)
    assert z.shape[0] == 2
    assert z.shape[1] == m.embedding_dim() == 16 * 2 ** 4
    # padded grid divided down by 2**depth
    assert z.shape[2:] == (112 // 16, 256 // 16)


def test_latent_channels_actually_compresses():
    """The full-width bottleneck is not compact, which is the Gap 3 problem.

    121,705 input floats against 86,016 at the bottleneck is 1.4x - a number
    that does not survive being called a "compact latent representation". A 32
    channel projection is 34x.
    """
    x = torch.zeros(1, 5, N_LAT, N_LON)
    full = UNet(in_channels=5, base_channels=48, depth=4).eval()
    tight = UNet(in_channels=5, base_channels=48, depth=4, latent_channels=32).eval()

    n_in = 5 * N_LAT * N_LON
    assert n_in / full.encode(x)[0].numel() < 2.0
    assert n_in / tight.encode(x)[0].numel() > 30.0
    assert tight.embedding_dim() == 32


def test_the_projection_adds_parameters_rather_than_removing_them():
    """So arm B is an information bottleneck, not a capacity cut.

    Worth pinning: the obvious reading of "narrow the bottleneck" is "make the
    model smaller", and it would licence describing the run as a regularisation
    experiment. It is not - the projection is two 1x1 convolutions laid on top
    of the existing network, and the parameter count goes *up*.
    """
    full = UNet(in_channels=5, base_channels=48, depth=4)
    tight = UNet(in_channels=5, base_channels=48, depth=4, latent_channels=32)
    assert tight.num_parameters() > full.num_parameters()


def test_skip_free_arm_drops_the_encoder_path_entirely():
    """With skips off, the only route to the decoder is through the latent.

    This is what makes the embedding claim measurable: arm B leaves the skips
    in place, so the decoder still sees full-resolution encoder features and
    the model can route around the constriction. "No skill lost" would then be
    ambiguous between "the state compresses" and "the bottleneck was never
    load-bearing".
    """
    m = UNet(in_channels=5, base_channels=16, depth=4, latent_channels=8,
             use_skips=False).eval()
    assert all(up.skip_ch == 0 for up in m.ups)
    assert m(torch.zeros(1, 5, N_LAT, N_LON)).shape == (1, N_DEPTH, N_LAT, N_LON)
    # fewer parameters than the skipped version, because the decoder convs no
    # longer take a concatenated input
    skipped = UNet(in_channels=5, base_channels=16, depth=4, latent_channels=8)
    assert m.num_parameters() < skipped.num_parameters()


def test_skip_free_output_depends_only_on_the_latent():
    """The load-bearing property, checked rather than assumed.

    If any encoder information reached the decoder outside the bottleneck, two
    inputs sharing a latent would still produce different outputs. Substituting
    the latent directly is the cleanest way to show it does not.
    """
    torch.manual_seed(0)
    m = UNet(in_channels=5, base_channels=16, depth=4, latent_channels=8,
             use_skips=False).eval()
    a = torch.randn(1, 5, N_LAT, N_LON)
    b = torch.randn(1, 5, N_LAT, N_LON)
    with torch.no_grad():
        ya, yb = m(a), m(b)
        assert not torch.allclose(ya, yb), "different inputs gave identical output"
        # force b's latent to equal a's, and the outputs must coincide
        za = m.encode(a)
        m.to_latent = _Constant(za)
        assert torch.allclose(m(a), m(b), atol=1e-5)


class _Constant(torch.nn.Module):
    def __init__(self, value: torch.Tensor) -> None:
        super().__init__()
        self.value = value

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.value.expand(x.shape[0], *self.value.shape[1:])


def test_variant_label_separates_the_arms_in_the_run_history():
    """Three runs of "unet" differing only in bottleneck are otherwise identical."""
    from okeanos.train import describe_variant
    assert describe_variant(UNet(in_channels=5)) == "unet-full"
    assert describe_variant(UNet(in_channels=5, latent_channels=32)) == "unet-latent32"
    assert describe_variant(
        UNet(in_channels=5, latent_channels=32, use_skips=False)
    ) == "unet-latent32-noskip"


def test_zeroed_skips_keep_the_parameter_count_exactly():
    """The decomposition depends on this and nothing else.

    use_skips=False removes the skips *and* 1.76M parameters, because the
    decoder convolutions stop taking a concatenated input - so it cannot
    separate "the decoder needs the skips' information" from "the decoder needs
    the parameters that consuming them brings". Zeroing the skip tensors
    changes the information and leaves the architecture untouched.
    """
    full = UNet(in_channels=7, base_channels=48, depth=4)
    zeroed = UNet(in_channels=7, base_channels=48, depth=4, zero_skips=True)
    dropped = UNet(in_channels=7, base_channels=48, depth=4, use_skips=False)

    assert zeroed.num_parameters() == full.num_parameters()
    assert dropped.num_parameters() < full.num_parameters()


def test_zeroed_skips_actually_remove_the_information():
    """Two inputs sharing a bottleneck must give the same output.

    If any encoder detail still reached the decoder, they would not.
    """
    torch.manual_seed(0)
    m = UNet(in_channels=5, base_channels=16, depth=4, zero_skips=True).eval()
    a = torch.randn(1, 5, N_LAT, N_LON)
    b = torch.randn(1, 5, N_LAT, N_LON)
    with torch.no_grad():
        assert not torch.allclose(m(a), m(b))
        za = m.encode(a)
        m.to_latent = _Constant(za)
        assert torch.allclose(m(a), m(b), atol=1e-5)


def test_every_architecture_knob_appears_in_the_variant_label():
    """A label that silently collides is worse than no label.

    "-noskip" was emitted only on the latent branch, so a full-width skip-free
    run recorded as plain "unet-full" - identical to the control it existed to
    be compared against.
    """
    from okeanos.train import describe_variant
    labels = {
        describe_variant(UNet(in_channels=7)),
        describe_variant(UNet(in_channels=7, zero_skips=True)),
        describe_variant(UNet(in_channels=7, use_skips=False)),
        describe_variant(UNet(in_channels=7, pool="avg")),
        describe_variant(UNet(in_channels=7, latent_channels=32, use_skips=False)),
    }
    assert len(labels) == 5, f"labels collide: {sorted(labels)}"
