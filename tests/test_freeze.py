"""The frozen configuration must keep meaning what it meant when it was frozen.

`configs/frozen.yaml` describes the model scored once against the held-out 2022
split. Its value is that it is unambiguous, and there are two ways it could stop
being so without anyone noticing:

* **a default changes underneath it.** The config it was derived from left
  `use_skips`, `zero_skips` and `pool` unset, so they fell back to `UNet`'s
  constructor defaults. Change a default and the same YAML builds a different
  network. The frozen file writes them out, and this pins that it does;
* **someone edits it.** A frozen configuration that can be edited without a
  test failing is a description, not a freeze.

These tests do not need the data or a GPU - they check the config and the
architecture it builds, which is exactly the part that must not drift.
"""

from __future__ import annotations

import yaml

from okeanos.grid import N_DEPTH
from okeanos.paths import REPO_ROOT
from okeanos.train import build_model, load_config

FROZEN = REPO_ROOT / "configs" / "frozen.yaml"

# The architecture as frozen on 5 September 2026. Every one of these appears in
# docs/FREEZE.md and in reports/CLAIMS.md; a change here without a change there
# leaves the two disagreeing about what was scored.
EXPECTED = {
    "stage": "B",
    "target": "absolute",
    "base_channels": 48,
    "depth": 4,
    "dropout": 0.2,
    "latent_channels": 32,
    "use_skips": True,
    "zero_skips": False,
    "pool": "max",
    "in_channels": 7,
    "params": 16_339_487,
}


def test_frozen_config_exists_and_is_readable():
    assert FROZEN.exists(), "configs/frozen.yaml is the freeze; it must exist"
    assert yaml.safe_load(FROZEN.read_text(encoding="utf-8"))


def test_every_architecture_knob_is_written_out_not_defaulted():
    """A frozen config that relies on a default is not frozen."""
    raw = yaml.safe_load(FROZEN.read_text(encoding="utf-8"))
    model = raw["model"]
    for key in ("arch", "base_channels", "depth", "dropout", "latent_channels",
                "use_skips", "zero_skips", "pool"):
        assert key in model, (
            f"{key} is absent from configs/frozen.yaml, so it depends on "
            "UNet's constructor default and the freeze is not self-contained")
    assert "target" in raw, "the target formulation must be explicit"
    assert "stage" in raw


def test_frozen_config_builds_the_architecture_that_was_scored():
    cfg = load_config(FROZEN)
    model = build_model(cfg, EXPECTED["in_channels"])

    assert cfg["stage"] == EXPECTED["stage"]
    assert cfg["target"] == EXPECTED["target"]
    assert model.latent_channels == EXPECTED["latent_channels"]
    assert model.use_skips is EXPECTED["use_skips"]
    assert model.zero_skips is EXPECTED["zero_skips"]
    assert model.pool == EXPECTED["pool"]
    assert model.depth == EXPECTED["depth"]
    assert model.out_channels == N_DEPTH
    assert model.num_parameters() == EXPECTED["params"], (
        f"the frozen config now builds {model.num_parameters():,} parameters, "
        f"not the {EXPECTED['params']:,} that were scored. Either a default "
        "moved or the config was edited; both invalidate the freeze.")


def test_frozen_config_points_at_the_stage_b_archive():
    """Stage A inputs come from the target's own model and are circular."""
    cfg = load_config(FROZEN)
    assert cfg["data"]["processed_dir"].endswith("processed_b")
    assert int(cfg["data"].get("history", 0)) == 0


def test_the_embedding_is_reachable_and_compact():
    """The problem statement is named for this tensor; it must be exposed."""
    import torch

    cfg = load_config(FROZEN)
    model = build_model(cfg, EXPECTED["in_channels"]).eval()
    x = torch.zeros(1, EXPECTED["in_channels"], 101, 241)
    z = model.encode(x)

    assert z.shape[1] == EXPECTED["latent_channels"]
    # 32 x 7 x 16 floats per day against 7 x 101 x 241 in.
    assert z.numel() == 3584
    assert x.numel() / z.numel() > 40
