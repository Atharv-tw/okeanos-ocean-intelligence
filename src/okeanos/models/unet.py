"""U-Net encoder-decoder: surface channels in, temperature at 15 depths out.

The reconstruction is a dense image-to-image problem - every ocean cell needs a
full 15-level column - so the architecture is a plain U-Net rather than anything
exotic. The skip connections are what matter here: fine-scale surface structure
(eddies, fronts) has to reach the output at full resolution, while the coarse
levels supply the basin-scale context that sets the thermocline depth.

Two properties are load-bearing and are pinned by tests:

* the output is exactly ``(batch, N_DEPTH, N_LAT, N_LON)``. The 101 x 241 grid
  is not divisible by 2**depth, so the input is reflect-padded up to the next
  multiple and the output is cropped back. Cropping - rather than resizing -
  keeps every output cell aligned with the grid cell it belongs to;
* the input channel count is a constructor argument, never a constant. Stage A
  feeds 5 channels and Stage B will feed 7 (grid.N_INPUT), so the caller infers
  it from the data on disk.

Land is not handled here. The model happily predicts over land; the *loss* is
masked instead (see okeanos.train), which keeps the network free of a
domain-specific special case.
"""

from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn

from okeanos.grid import N_DEPTH


def _groups(channels: int, target: int = 8) -> int:
    """Largest group count <= target that divides `channels`."""
    g = min(target, channels)
    while channels % g:
        g -= 1
    return g


class DoubleConv(nn.Module):
    """Conv-Norm-Act twice, the standard U-Net block.

    GroupNorm rather than BatchNorm: the batch that fits a 4 GB laptop GPU is 4
    images, and BatchNorm statistics over 4 samples are noisy enough to change
    the answer. GroupNorm also makes eval() numerically identical to train(),
    which is what lets the overfit-one-batch check mean something.
    """

    def __init__(self, in_ch: int, out_ch: int, dropout: float = 0.0) -> None:
        super().__init__()
        layers: list[nn.Module] = [
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.GroupNorm(_groups(out_ch), out_ch),
            nn.SiLU(inplace=True),
        ]
        if dropout > 0:
            layers.append(nn.Dropout2d(dropout))
        layers += [
            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.GroupNorm(_groups(out_ch), out_ch),
            nn.SiLU(inplace=True),
        ]
        self.block = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class Down(nn.Module):
    """Halve the resolution, then double the channels.

    `pool` is "max" or "avg", and the choice is physical rather than
    incidental. Max-pooling a temperature field keeps the warmest cell of each
    2 x 2 and discards the other three, at every one of the four downsampling
    steps. That is the right operation when the question is "is the feature
    present anywhere here", and the wrong one when the answer being regressed
    is a smooth field whose mean matters - average pooling preserves it.
    """

    def __init__(self, in_ch: int, out_ch: int, dropout: float = 0.0,
                 pool: str = "max") -> None:
        super().__init__()
        if pool not in {"max", "avg"}:
            raise ValueError(f"pool must be 'max' or 'avg', got {pool!r}")
        self.pool = nn.MaxPool2d(2) if pool == "max" else nn.AvgPool2d(2)
        self.conv = DoubleConv(in_ch, out_ch, dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.conv(self.pool(x))


class Up(nn.Module):
    """Upsample, concatenate the encoder skip, convolve.

    The upsample targets the skip's own spatial size instead of a fixed factor
    of 2, so an odd intermediate resolution can never desynchronise the two
    sides of the concatenation.
    """

    def __init__(self, in_ch: int, skip_ch: int, out_ch: int, dropout: float = 0.0,
                 zero_skip: bool = False) -> None:
        super().__init__()
        self.skip_ch = skip_ch
        self.zero_skip = zero_skip
        self.reduce = nn.Conv2d(in_ch, out_ch, 1)
        self.conv = DoubleConv(out_ch + skip_ch, out_ch, dropout)

    def forward(self, x: torch.Tensor, skip: torch.Tensor) -> torch.Tensor:
        # `skip` is always supplied, because its spatial size is what the
        # upsample targets. With skip_ch == 0 its *values* are discarded and
        # only that size is used - which is what makes the no-skip arm a
        # genuine information bottleneck rather than a resizing change.
        x = F.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
        x = self.reduce(x)
        if self.skip_ch == 0:
            return self.conv(x)
        if self.zero_skip:
            # Concatenate zeros of the skip's shape rather than the skip. The
            # architecture, the concatenation and the parameter count are all
            # unchanged - only the information is removed. That is what
            # separates "the decoder needs the skips' *information*" from "the
            # decoder needs the parameters that consuming them brings", which
            # use_skips=False cannot do: dropping the concatenation also drops
            # 1.76M weights.
            skip = torch.zeros_like(skip)
        return self.conv(torch.cat([x, skip], dim=1))


class UNet(nn.Module):
    """Surface fields -> temperature at every target depth.

    Parameters
    ----------
    in_channels:
        Number of surface input channels. Stage A: 5. Stage B: 7. Always taken
        from the data, never hardcoded.
    out_channels:
        Depth levels to predict; defaults to grid.N_DEPTH.
    base_channels, depth, dropout:
        Capacity knobs, set from ``model:`` in the config.
    """

    def __init__(
        self,
        in_channels: int,
        out_channels: int = N_DEPTH,
        base_channels: int = 48,
        depth: int = 4,
        dropout: float = 0.1,
        latent_channels: int | None = None,
        use_skips: bool = True,
        zero_skips: bool = False,
        pool: str = "max",
    ) -> None:
        super().__init__()
        if in_channels < 1:
            raise ValueError(f"in_channels must be >= 1, got {in_channels}")
        if depth < 1:
            raise ValueError(f"depth must be >= 1, got {depth}")
        if latent_channels is not None and latent_channels < 1:
            raise ValueError(f"latent_channels must be >= 1, got {latent_channels}")

        self.in_channels = in_channels
        self.out_channels = out_channels
        self.depth = depth
        self.divisor = 2 ** depth
        self.latent_channels = latent_channels
        self.use_skips = use_skips
        self.zero_skips = zero_skips
        self.pool = pool

        chs = [base_channels * 2 ** i for i in range(depth + 1)]

        self.inc = DoubleConv(in_channels, chs[0])
        self.downs = nn.ModuleList(
            # Dropout only below the top level: dropping 2D channels at full
            # resolution throws away the fine detail the skips exist to carry.
            [Down(chs[i], chs[i + 1], dropout, pool) for i in range(depth)]
        )

        # The embedding, when one is asked for. A 1x1 convolution is a per-cell
        # linear projection, so `latent_channels` is literally the width of the
        # representation at each of the bottleneck's grid positions - which is
        # what makes the compression ratio a statement about information rather
        # than about parameter count.
        if latent_channels is None:
            self.to_latent = nn.Identity()
            self.from_latent = nn.Identity()
        else:
            self.to_latent = nn.Conv2d(chs[-1], latent_channels, 1)
            self.from_latent = nn.Sequential(
                nn.Conv2d(latent_channels, chs[-1], 1, bias=False),
                nn.GroupNorm(_groups(chs[-1]), chs[-1]),
                nn.SiLU(inplace=True),
            )

        skip_chs = chs if use_skips else [0] * len(chs)
        self.ups = nn.ModuleList(
            [Up(chs[i + 1], skip_chs[i], chs[i], dropout, zero_skips)
             for i in reversed(range(depth))]
        )
        self.outc = nn.Conv2d(chs[0], out_channels, 1)

    def _pad(self, x: torch.Tensor) -> tuple[torch.Tensor, int, int]:
        h, w = x.shape[-2:]
        ph = (-h) % self.divisor
        pw = (-w) % self.divisor
        if ph or pw:
            # Reflect needs pad < dim; replicate covers the degenerate tiny case.
            mode = "reflect" if (ph < h and pw < w) else "replicate"
            x = F.pad(x, (0, pw, 0, ph), mode=mode)
        return x, h, w

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if x.dim() != 4:
            raise ValueError(f"expected (batch, channels, lat, lon), got {tuple(x.shape)}")
        if x.shape[1] != self.in_channels:
            raise ValueError(
                f"expected {self.in_channels} input channels, got {x.shape[1]}"
            )

        x, h, w = self._pad(x)

        skips = [self.inc(x)]
        for down in self.downs:
            skips.append(down(skips[-1]))

        out = self.from_latent(self.to_latent(skips[-1]))
        # strict: ups and skips[:-1] are equal by construction, so a mismatch
        # means the encoder and decoder were built with different depths -
        # better as an error here than as a silently truncated decoder.
        for up, skip in zip(self.ups, reversed(skips[:-1]), strict=True):
            out = up(out, skip)

        return self.outc(out)[..., :h, :w]

    @torch.no_grad()
    def encode(self, x: torch.Tensor) -> torch.Tensor:
        """The satellite embedding: surface fields -> latent representation.

        This is the component the problem statement is named for, and exposing
        it is the point - `forward` computed exactly this tensor and consumed it
        in the same expression, so nothing outside the model could ever look at
        it.

        Returns (batch, C, H/2**depth, W/2**depth), where C is
        `latent_channels` if one was requested and the bottleneck width
        otherwise. The spatial axes are the padded grid divided down, so they do
        not correspond cell-for-cell to `grid.LAT`/`LON`; treat a position as a
        neighbourhood, not a coordinate.

        **It is not a complete description of the input unless `use_skips` is
        False.** With skips on, the decoder also sees full-resolution encoder
        features, so the field cannot be reconstructed from this tensor alone
        and no claim resting on that is supportable. That is exactly what the
        skip-free arm measures.
        """
        x, _, _ = self._pad(x)
        h = self.inc(x)
        for down in self.downs:
            h = down(h)
        return self.to_latent(h)

    def embedding_dim(self) -> int:
        """Channels in the embedding `encode` returns."""
        if self.latent_channels is not None:
            return self.latent_channels
        return self.inc.block[0].out_channels * 2 ** self.depth

    def num_parameters(self) -> int:
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    def describe(self) -> str:
        latent = ("bottleneck" if self.latent_channels is None
                  else f"{self.latent_channels}ch")
        return (
            f"UNet  in={self.in_channels}  out={self.out_channels}  "
            f"depth={self.depth}  latent={latent}  "
            f"skips={'ZEROED' if self.zero_skips else ('on' if self.use_skips else 'OFF')}  "
            f"pool={self.pool}  "
            f"params={self.num_parameters():,}"
        )
