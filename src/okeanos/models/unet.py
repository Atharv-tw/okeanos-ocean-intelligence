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
    """Halve the resolution, then double the channels."""

    def __init__(self, in_ch: int, out_ch: int, dropout: float = 0.0) -> None:
        super().__init__()
        self.pool = nn.MaxPool2d(2)
        self.conv = DoubleConv(in_ch, out_ch, dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.conv(self.pool(x))


class Up(nn.Module):
    """Upsample, concatenate the encoder skip, convolve.

    The upsample targets the skip's own spatial size instead of a fixed factor
    of 2, so an odd intermediate resolution can never desynchronise the two
    sides of the concatenation.
    """

    def __init__(self, in_ch: int, skip_ch: int, out_ch: int, dropout: float = 0.0) -> None:
        super().__init__()
        self.reduce = nn.Conv2d(in_ch, out_ch, 1)
        self.conv = DoubleConv(out_ch + skip_ch, out_ch, dropout)

    def forward(self, x: torch.Tensor, skip: torch.Tensor) -> torch.Tensor:
        x = F.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
        x = self.reduce(x)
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
    ) -> None:
        super().__init__()
        if in_channels < 1:
            raise ValueError(f"in_channels must be >= 1, got {in_channels}")
        if depth < 1:
            raise ValueError(f"depth must be >= 1, got {depth}")

        self.in_channels = in_channels
        self.out_channels = out_channels
        self.depth = depth
        self.divisor = 2 ** depth

        chs = [base_channels * 2 ** i for i in range(depth + 1)]

        self.inc = DoubleConv(in_channels, chs[0])
        self.downs = nn.ModuleList(
            # Dropout only below the top level: dropping 2D channels at full
            # resolution throws away the fine detail the skips exist to carry.
            [Down(chs[i], chs[i + 1], dropout) for i in range(depth)]
        )
        self.ups = nn.ModuleList(
            [Up(chs[i + 1], chs[i], chs[i], dropout) for i in reversed(range(depth))]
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

        out = skips[-1]
        # strict: ups and skips[:-1] are equal by construction, so a mismatch
        # means the encoder and decoder were built with different depths -
        # better as an error here than as a silently truncated decoder.
        for up, skip in zip(self.ups, reversed(skips[:-1]), strict=True):
            out = up(out, skip)

        return self.outc(out)[..., :h, :w]

    def num_parameters(self) -> int:
        return sum(p.numel() for p in self.parameters() if p.requires_grad)

    def describe(self) -> str:
        return (
            f"UNet  in={self.in_channels}  out={self.out_channels}  "
            f"depth={self.depth}  params={self.num_parameters():,}"
        )
