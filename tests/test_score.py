"""Scoring a frozen checkpoint, and the guards that keep the test split honest.

The point of these is not that scoring produces a number - it is that the
test split cannot be scored casually, cannot be scored twice by accident, and
never has its normalisation recomputed from the split being scored.
"""

from __future__ import annotations

import json

import numpy as np
import pytest
import torch

from okeanos import score as sc
from okeanos import train as tr
from okeanos.dataset import NormStats
from okeanos.paths import results_dir


def _args(**kw):
    import argparse

    base = {"checkpoint": None, "split": "val", "data_dir": None, "device": "cpu",
            "batch_size": 2, "max_days": 4, "confirm_final": False, "force": False}
    base.update(kw)
    return argparse.Namespace(**base)


def _cfg(**kw):
    cfg = {
        "model": {"arch": "unet", "base_channels": 8, "depth": 2, "dropout": 0.0},
        "train": {"epochs": 1, "batch_size": 2, "lr": 1e-2, "weight_decay": 0.0,
                  "grad_clip": 0.0, "amp": False, "num_workers": 0, "seed": 0,
                  "accum_steps": 1, "depth_weighting": False},
        "eval": {"split": "val", "save_figures": False, "metric_days": 4},
        "data": {},
    }
    cfg["train"].update(kw)
    return cfg


def _train_args(**kw):
    import argparse

    base = {"data_dir": None, "out_dir": None, "device": "cpu", "resume": None,
            "overfit_batches": 0, "limit_train_batches": None,
            "limit_val_batches": None}
    base.update(kw)
    return argparse.Namespace(**base)


@pytest.fixture
def trained(processed_dir, tmp_path):
    """A real checkpoint from the synthetic data."""
    out = tmp_path / "ck"
    tr.train(_cfg(), _train_args(data_dir=processed_dir, out_dir=out))
    return processed_dir, out / "last.pt"


def test_scoring_records_a_comparable_row(trained):
    data_dir, ckpt = trained
    before = len(sc.load_history())
    sc.score(_args(checkpoint=ckpt, data_dir=data_dir, split="val"), ckpt)
    rows = sc.load_history()

    assert len(rows) == before + 1
    row = rows[-1]
    assert row["model"] == "unet"
    assert row["eval_split"] == "val"
    assert row["scored_from_checkpoint"] is True
    # Without these a recorded number cannot be traced to specific weights.
    assert len(row["checkpoint_sha"]) == 12
    assert row["train_years"] == [2010, 2011]
    assert np.isfinite(row["rmse_mean_sub"])


def test_report_artifacts_are_written(trained):
    data_dir, ckpt = trained
    sc.score(_args(checkpoint=ckpt, data_dir=data_dir, split="val"), ckpt)
    out = results_dir()
    assert (out / "baseline_unet.npz").exists()
    meta = json.loads((out / "baseline_unet.json").read_text(encoding="utf-8"))
    # Five channels is Stage A - circular, and must be labelled as such.
    assert meta["in_channels"] == 5
    assert meta["stage"] == "A"


def test_normalisation_comes_from_the_checkpoint_not_the_split(trained, monkeypatch):
    """The failure this prevents is silent and flattering.

    Recomputing statistics on the split being scored leaks it into the input
    scaling and returns a better number with no error raised anywhere. Scoring
    must never call compute_norm_stats.
    """
    data_dir, ckpt = trained

    def explode(*a, **kw):
        raise AssertionError("scoring recomputed normalisation statistics")

    monkeypatch.setattr("okeanos.dataset.compute_norm_stats", explode)
    monkeypatch.setattr("okeanos.train.compute_norm_stats", explode)
    sc.score(_args(checkpoint=ckpt, data_dir=data_dir, split="val"), ckpt)

    stored = NormStats.from_dict(tr.load_checkpoint(ckpt)["norm"])
    assert stored.split == "train"


def test_test_split_refuses_without_confirmation(trained):
    data_dir, ckpt = trained
    with pytest.raises(SystemExit, match="confirm-final"):
        sc.main(["--checkpoint", str(ckpt), "--data-dir", str(data_dir),
                 "--split", "test", "--device", "cpu"])


def test_test_split_refuses_a_second_scoring(trained, monkeypatch):
    """One-shot means one shot. A held-out split scored twice is not held out."""
    data_dir, ckpt = trained
    monkeypatch.setattr(sc, "already_scored", lambda split: [{"recorded_at": "earlier"}])
    with pytest.raises(SystemExit, match="already been scored"):
        sc.main(["--checkpoint", str(ckpt), "--data-dir", str(data_dir),
                 "--split", "test", "--confirm-final", "--device", "cpu"])


def test_force_is_recorded_so_the_override_is_visible(trained, monkeypatch):
    data_dir, ckpt = trained
    captured = {}
    monkeypatch.setattr(sc, "record", lambda row: captured.update(row) or row)
    sc.score(_args(checkpoint=ckpt, data_dir=data_dir, split="val", force=True), ckpt)
    assert captured["forced_rescore"] is True


def test_fingerprint_distinguishes_different_weights(trained, tmp_path):
    data_dir, ckpt = trained
    a = sc.checkpoint_fingerprint(ckpt)

    ck = tr.load_checkpoint(ckpt)
    for v in ck["model_state"].values():
        if v.is_floating_point():
            v.add_(1.0)
            break
    other = tmp_path / "other.pt"
    tr.save_checkpoint(other, **ck)

    assert sc.checkpoint_fingerprint(other) != a
    assert len(a) == 12


def test_missing_checkpoint_exits_rather_than_guessing(processed_dir, tmp_path):
    with pytest.raises(SystemExit, match="no checkpoint"):
        sc.score(_args(checkpoint=tmp_path / "nope.pt", data_dir=processed_dir), tmp_path / "nope.pt")


def test_train_years_survive_into_the_checkpoint(trained):
    _, ckpt = trained
    assert tr.load_checkpoint(ckpt)["train_years"] == [2010, 2011]


def test_scoring_a_checkpoint_without_train_years_still_works(trained, tmp_path):
    """Checkpoints predating the field must degrade to null, not crash."""
    data_dir, ckpt = trained
    ck = tr.load_checkpoint(ckpt)
    del ck["train_years"]
    old = tmp_path / "old.pt"
    tr.save_checkpoint(old, **ck)

    sc.score(_args(checkpoint=old, data_dir=data_dir, split="val"), old)
    assert sc.load_history()[-1]["train_years"] is None


def test_predictions_are_finite_over_ocean(trained):
    data_dir, ckpt = trained
    res = sc.score(_args(checkpoint=ckpt, data_dir=data_dir, split="val"), ckpt)
    assert np.isfinite(res["rmse"][~np.isnan(res["rmse"])]).all()
    assert res["depths"].shape == (15,)


def test_no_gradients_are_tracked_while_scoring(trained):
    data_dir, ckpt = trained
    sc.score(_args(checkpoint=ckpt, data_dir=data_dir, split="val"), ckpt)
    assert torch.is_grad_enabled()   # score() must not leak a disabled state


def test_history_refuses_to_write_into_the_real_results_dir(monkeypatch, tmp_path):
    """conftest cannot protect a directory that outlives the checkout.

    results/ is gitignored, so every branch shares one physical directory. A
    test run from a branch whose conftest predates the OKEANOS_RESULTS_DIR
    redirect writes synthetic runs into the real record, and two such rows
    reached it that way. This guard fires on the write itself, so it holds
    wherever the branch's conftest does not.
    """
    from okeanos import history

    monkeypatch.delenv("OKEANOS_RESULTS_DIR", raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "fake::test")
    with pytest.raises(RuntimeError, match="refusing to write"):
        history.record({"model": "unet", "train_years": [2010], "eval_years": [2020]})


def test_several_checkpoints_score_as_one_event(processed_dir, tmp_path, capsys):
    """Seed replicates must be one scoring event, not several attempts.

    The test guard refuses a second invocation, which is right - scoring twice
    and keeping the better answer is how a held-out split stops being held out.
    But three seeds of one frozen configuration are a single experiment, and
    reporting their mean and spread is more honest than picking one checkpoint
    on validation. They are all scored before any result is visible, so there
    is no opportunity to look and choose.
    """
    ckpts = []
    for seed in (0, 1, 2):
        out = tmp_path / f"seed{seed}"
        tr.train(_cfg(seed=seed),
                 _train_args(data_dir=processed_dir, out_dir=out))
        ckpts.append(out / "last.pt")

    before = len(sc.load_history())
    sc.main(["--checkpoint", *[str(c) for c in ckpts],
             "--data-dir", str(processed_dir), "--split", "val",
             "--max-days", "4", "--device", "cpu"])

    rows = sc.load_history()[before:]
    events = {r.get("scoring_event") for r in rows}
    assert len(events) == 1 and None not in events,         "the three rows must share one scoring_event id"
    assert len({r["checkpoint_sha"] for r in rows}) == 3,         "each checkpoint must be recorded separately"

    out = capsys.readouterr().out
    assert "one scoring event" in out
    assert "mean" in out and "sd" in out


def test_a_single_checkpoint_records_no_event(trained):
    """One checkpoint is not an event - the field would be noise in the row."""
    data_dir, ckpt = trained
    before = len(sc.load_history())
    sc.main(["--checkpoint", str(ckpt), "--data-dir", str(data_dir),
             "--split", "val", "--max-days", "4", "--device", "cpu"])
    assert sc.load_history()[before:][0].get("scoring_event") is None
