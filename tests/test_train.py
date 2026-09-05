"""The training loop's correctness properties.

The two that matter most:

* **the loss is masked.** Roughly a third of this domain is land, and deeper
  levels are land in more places still. If land contributes to the loss the
  network burns capacity on it and every reported metric is a blend of ocean
  skill and nonsense. `test_land_cannot_move_the_loss` is the direct check;
* **one batch can be driven to ~zero loss.** Ground rule 5. If the loop cannot
  memorise a single batch, no amount of training time will save it, and the bug
  is in the plumbing rather than the science.

Everything runs on the synthetic processed/ tree from conftest.py, on CPU, with
a deliberately tiny network.
"""

import numpy as np
import pytest
import torch

from conftest import LAND_ROWS
from okeanos import train as tr
from okeanos.dataset import OceanDataset, compute_norm_stats, make_loader
from okeanos.grid import DEPTHS, N_DEPTH, N_LAT, N_LON

TINY = {
    "model": {"arch": "unet", "base_channels": 8, "depth": 2, "dropout": 0.0},
    "train": {"epochs": 2, "batch_size": 2, "lr": 3e-3, "weight_decay": 0.0,
              "amp": False, "num_workers": 0, "seed": 0, "accum_steps": 1,
              "depth_weighting": False},
    "eval": {"split": "val", "save_figures": False, "metric_days": 4},
    "data": {},
}


def _cfg(**train_over):
    cfg = {k: dict(v) for k, v in TINY.items()}
    cfg["train"].update(train_over)
    return cfg


def _args(**kw):
    import argparse

    base = {"data_dir": None, "out_dir": None, "device": "cpu", "resume": None,
            "overfit_batches": 0, "limit_train_batches": None,
            "limit_val_batches": None}
    base.update(kw)
    return argparse.Namespace(**base)


# --------------------------------------------------------------------------
# masked loss
# --------------------------------------------------------------------------
@pytest.fixture
def triple():
    g = torch.Generator().manual_seed(0)
    pred = torch.randn(2, N_DEPTH, 8, 9, generator=g)
    target = torch.randn(2, N_DEPTH, 8, 9, generator=g)
    valid = torch.ones(2, N_DEPTH, 8, 9, dtype=torch.bool)
    valid[:, :, :3] = False            # a band of "land"
    return pred, target, valid


def test_land_cannot_move_the_loss(triple):
    """The single most important correctness property in the project."""
    pred, target, valid = triple
    clean = tr.masked_mse_loss(pred, target, valid)

    polluted = target.clone()
    polluted[:, :, :3] = 1e6           # wildly wrong, but only over land
    dirty = tr.masked_mse_loss(pred, polluted, valid)
    assert torch.allclose(clean, dirty, atol=1e-6)

    # ... and the converse: unmasked, that same garbage destroys the number.
    everything = torch.ones_like(valid)
    assert tr.masked_mse_loss(pred, polluted, everything) > 1e6


def test_nan_over_land_does_not_poison_the_gradient(triple):
    """NaN * 0 is NaN. Zeroing after the multiply is not enough."""
    pred, target, valid = triple
    pred = pred.clone().requires_grad_(True)
    target = target.clone()
    target[:, :, :3] = float("nan")
    tr.masked_mse_loss(pred, target, valid).backward()
    assert torch.isfinite(pred.grad).all()


def test_land_predictions_receive_no_gradient(triple):
    """Nothing the model does over land should steer a single weight."""
    pred, target, valid = triple
    pred = pred.clone().requires_grad_(True)
    tr.masked_mse_loss(pred, target, valid).backward()
    assert torch.all(pred.grad[:, :, :3] == 0)
    assert torch.any(pred.grad[:, :, 3:] != 0)


def test_perfect_prediction_scores_zero(triple):
    _, target, valid = triple
    assert tr.masked_mse_loss(target, target, valid).item() == pytest.approx(0.0)


def test_loss_rejects_mismatched_shapes(triple):
    pred, target, valid = triple
    with pytest.raises(ValueError, match="!="):
        tr.masked_mse_loss(pred[:, :3], target, valid)


def test_a_fully_invalid_batch_does_not_divide_by_zero(triple):
    pred, target, _ = triple
    loss = tr.masked_mse_loss(pred, target, torch.zeros_like(pred, dtype=torch.bool))
    assert torch.isfinite(loss)


# --------------------------------------------------------------------------
# depth weighting
# --------------------------------------------------------------------------
def test_depth_weights_lean_towards_depth():
    w = tr.depth_weights(1.0).numpy()
    assert w.shape == (N_DEPTH,)
    assert np.all(np.diff(w) > 0), "weights must increase with depth"
    assert w[-1] > w[0]


def test_depth_weights_are_normalised_to_mean_one():
    """Keeps the loss magnitude - and therefore the tuned lr - unchanged."""
    for alpha in (0.0, 0.5, 1.0, 3.0):
        assert tr.depth_weights(alpha).mean().item() == pytest.approx(1.0, abs=1e-6)


def test_zero_alpha_is_the_unweighted_loss(triple):
    pred, target, valid = triple
    plain = tr.masked_mse_loss(pred, target, valid)
    weighted = tr.masked_mse_loss(pred, target, valid, tr.depth_weights(0.0))
    assert torch.allclose(plain, weighted, atol=1e-6)


def test_weighting_shifts_the_loss_towards_deep_error(triple):
    """A deep-only error should count for more once weighting is on."""
    _, target, valid = triple
    deep = target.clone()
    deep[:, -1] += 1.0
    shallow = target.clone()
    shallow[:, 0] += 1.0
    w = tr.depth_weights(1.0)
    assert (tr.masked_mse_loss(deep, target, valid, w)
            > tr.masked_mse_loss(shallow, target, valid, w))
    # Unweighted, the two are indistinguishable - which is the problem.
    assert tr.masked_mse_loss(deep, target, valid) == pytest.approx(
        tr.masked_mse_loss(shallow, target, valid).item(), rel=1e-5)


def test_depth_weights_use_the_grid_depths():
    """Levels are unevenly spaced; the ramp is in metres, not level index."""
    w = tr.depth_weights(1.0).numpy()
    expect = 1.0 + np.log1p(DEPTHS) / np.log1p(DEPTHS.max())
    assert np.allclose(w, expect / expect.mean(), atol=1e-6)


# --------------------------------------------------------------------------
# the loop
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def one_batch(processed_dir):
    ds = OceanDataset(processed_dir, "train")
    ds.norm = compute_norm_stats(ds)
    return [next(iter(make_loader(ds, batch_size=2)))], ds


def test_a_single_batch_can_be_driven_to_near_zero_loss(one_batch):
    """Ground rule 5: prove the loop before spending hours in it.

    Runs the real run_epoch over one cached batch, so a bug in masking,
    accumulation or the optimizer step shows up here rather than after an
    overnight run.
    """
    batches, ds = one_batch
    torch.manual_seed(0)
    model = tr.build_model(_cfg(), ds.n_input)
    opt = torch.optim.AdamW(model.parameters(), lr=5e-3)
    device = torch.device("cpu")

    first = tr.run_epoch(model, batches, device, opt)
    last = first
    for _ in range(120):
        last = tr.run_epoch(model, batches, device, opt)

    assert last < 0.01 * first, f"{first:.4f} -> {last:.4f}: the loop is not learning"
    assert last < 0.02, f"loss plateaued at {last:.4f}, expected ~0"


def test_gradient_accumulation_matches_a_bigger_batch(one_batch):
    """Four micro-batches must move the weights like one batch of four.

    Not bit-identical - the masked mean is per micro-batch, so the weighting is
    slightly different - but the same direction and magnitude.
    """
    batches, ds = one_batch
    x = torch.cat([batches[0]["x"]] * 2)
    y = torch.cat([batches[0]["y"]] * 2)
    v = torch.cat([batches[0]["valid"]] * 2)
    big = [{"x": x, "y": y, "valid": v}]
    small = [{"x": x[i:i + 1], "y": y[i:i + 1], "valid": v[i:i + 1]} for i in range(4)]
    device = torch.device("cpu")

    def step(bs, accum):
        torch.manual_seed(0)
        model = tr.build_model(_cfg(), ds.n_input)
        opt = torch.optim.SGD(model.parameters(), lr=0.1)
        tr.run_epoch(model, bs, device, opt, accum_steps=accum)
        return torch.cat([p.detach().flatten() for p in model.parameters()])

    assert torch.allclose(step(big, 1), step(small, 4), atol=1e-4)


def test_a_partial_accumulation_window_is_still_applied(one_batch):
    """Three batches with accum_steps=2 must not throw the last one away."""
    batches, ds = one_batch
    b = batches[0]
    three = [{"x": b["x"][:1], "y": b["y"][:1], "valid": b["valid"][:1]}] * 3
    torch.manual_seed(0)
    model = tr.build_model(_cfg(), ds.n_input)
    before = model.outc.weight.detach().clone()
    opt = torch.optim.SGD(model.parameters(), lr=0.1)
    tr.run_epoch(model, three, torch.device("cpu"), opt, accum_steps=2)
    assert not torch.allclose(before, model.outc.weight)


def test_eval_pass_leaves_the_weights_alone(one_batch):
    batches, ds = one_batch
    torch.manual_seed(0)
    model = tr.build_model(_cfg(), ds.n_input)
    before = [p.detach().clone() for p in model.parameters()]
    loss = tr.run_epoch(model, batches, torch.device("cpu"))
    assert np.isfinite(loss)
    assert all(torch.equal(a, b) for a, b in zip(before, model.parameters(), strict=True))


def test_max_batches_bounds_the_pass(one_batch):
    batches, ds = one_batch
    model = tr.build_model(_cfg(), ds.n_input)
    many = batches * 5
    assert np.isfinite(tr.run_epoch(model, many, torch.device("cpu"), max_batches=1))


# --------------------------------------------------------------------------
# checkpoints and resume
# --------------------------------------------------------------------------
def test_training_writes_a_resumable_checkpoint(processed_dir, tmp_path):
    cfg = _cfg(epochs=2)
    out = tmp_path / "run"
    tr.train(cfg, _args(data_dir=processed_dir, out_dir=out,
                        limit_train_batches=1, limit_val_batches=1))

    assert (out / "last.pt").exists()
    assert (out / "best.pt").exists()
    assert (out / "norm_stats.npz").exists()
    assert not (out / "last.pt.part").exists(), "temp file left behind"

    ck = tr.load_checkpoint(out / "last.pt")
    for key in ("epoch", "best_metric", "model_state", "optimizer_state",
                "scheduler_state", "config", "in_channels", "norm"):
        assert key in ck, f"checkpoint is missing {key!r}"
    assert ck["epoch"] == 1
    assert ck["in_channels"] == 5


def test_resume_continues_from_the_stored_epoch(processed_dir, tmp_path):
    """A Colab session dies mid-run; the next one must not start over."""
    out = tmp_path / "run"
    args = _args(data_dir=processed_dir, out_dir=out,
                 limit_train_batches=1, limit_val_batches=1)
    tr.train(_cfg(epochs=2), args)
    first = tr.load_checkpoint(out / "last.pt")

    tr.train(_cfg(epochs=4), _args(data_dir=processed_dir, out_dir=out,
                                   resume="auto", limit_train_batches=1,
                                   limit_val_batches=1))
    second = tr.load_checkpoint(out / "last.pt")

    assert second["epoch"] == 3
    assert len(second["history"]) == 4
    assert second["history"][0]["epoch"] == 0
    # Weights carried over rather than being reinitialised.
    assert not torch.equal(first["model_state"]["outc.weight"],
                           second["model_state"]["outc.weight"])


def test_resume_reuses_the_stored_normalisation(processed_dir, tmp_path):
    """Rescaling the inputs mid-run would invalidate every learned weight."""
    out = tmp_path / "run"
    args = _args(data_dir=processed_dir, out_dir=out,
                 limit_train_batches=1, limit_val_batches=1)
    tr.train(_cfg(epochs=1), args)
    before = tr.load_checkpoint(out / "last.pt")["norm"]
    tr.train(_cfg(epochs=2), _args(data_dir=processed_dir, out_dir=out,
                                   resume="auto", limit_train_batches=1,
                                   limit_val_batches=1))
    after = tr.load_checkpoint(out / "last.pt")["norm"]
    assert np.allclose(before["y_mean"], after["y_mean"])
    assert before["split"] == "train"


def test_resume_from_a_missing_file_starts_fresh(processed_dir, tmp_path):
    out = tmp_path / "run"
    tr.train(_cfg(epochs=1), _args(data_dir=processed_dir, out_dir=out,
                                   resume=str(out / "nope.pt"),
                                   limit_train_batches=1, limit_val_batches=1))
    assert (out / "last.pt").exists()


def test_checkpoint_reloads_for_inference(processed_dir, tmp_path):
    """Inference must reapply exactly the transform training used."""
    out = tmp_path / "run"
    tr.train(_cfg(epochs=1), _args(data_dir=processed_dir, out_dir=out,
                                   limit_train_batches=1, limit_val_batches=1))
    model, norm, ck = tr.load_for_inference(out / "best.pt")

    stored = compute_norm_stats(OceanDataset(processed_dir, "train"))
    assert np.allclose(norm.y_mean, stored.y_mean)
    assert norm.split == "train"

    with torch.no_grad():
        out_t = model(torch.zeros(1, ck["in_channels"], N_LAT, N_LON))
    assert out_t.shape == (1, N_DEPTH, N_LAT, N_LON)
    degc = norm.denormalize_y(out_t)
    assert torch.isfinite(degc).all()


# --------------------------------------------------------------------------
# config and CLI
# --------------------------------------------------------------------------
def test_shipped_config_loads_and_has_what_the_loop_reads():
    cfg = tr.load_config()
    for key in ("epochs", "batch_size", "lr", "amp", "seed", "depth_weighting"):
        assert key in cfg["train"], f"configs/default.yaml is missing train.{key}"
    assert cfg["model"]["arch"] == "unet"


def test_shipped_batch_size_fits_a_four_gigabyte_card():
    """The laptop GPU has to be able to reproduce a run, not just the T4."""
    cfg = tr.load_config()
    assert cfg["train"]["batch_size"] <= 4
    assert cfg["train"].get("accum_steps", 1) >= 1


def test_cli_overrides_beat_the_file():
    cfg = tr.load_config()
    from_file = cfg["train"]["epochs"]
    over = tr.apply_overrides(tr.load_config(), _args_ns(epochs=from_file + 7))
    assert over["train"]["epochs"] == from_file + 7


def test_unset_cli_flags_leave_the_file_alone():
    cfg = tr.apply_overrides(tr.load_config(), _args_ns())
    assert cfg["train"]["epochs"] == tr.load_config()["train"]["epochs"]
    assert cfg["train"]["amp"] is tr.load_config()["train"]["amp"]


def _args_ns(**kw):
    import argparse

    base = {"epochs": None, "batch_size": None, "lr": None, "num_workers": None,
            "seed": None, "accum_steps": None, "base_channels": None,
            "depth": None, "amp": None, "depth_weighting": None}
    base.update(kw)
    return argparse.Namespace(**base)


def test_unknown_architecture_is_rejected():
    with pytest.raises(ValueError, match="arch"):
        tr.build_model({"model": {"arch": "transformer"}}, 5)


def test_overfit_mode_runs_end_to_end(processed_dir, tmp_path):
    """The --overfit-batches path is the ground-rule-5 tool; keep it working.

    Enough epochs to actually converge: the mode now refuses to return unless
    the loss collapsed, so a token five epochs is no longer a passing run.
    """
    res = tr.train(_cfg(epochs=120, lr=1e-2),
                   _args(data_dir=processed_dir, out_dir=tmp_path / "of",
                         overfit_batches=1))
    assert res["overfit"] is True
    assert np.isfinite(res["train_loss"])
    assert res["train_loss"] < res["overfit_start"] * 0.2


def test_overfit_actually_drives_the_loss_down(processed_dir, tmp_path):
    """Ground rule 5, asserted rather than assumed.

    Finiteness alone proves nothing: a loop whose gradients never reach the
    weights, or whose optimizer never steps, still reports a finite loss
    forever. The synthetic target is a smooth deterministic function of the
    inputs, so a correct loop must collapse the loss on a single batch of it.
    Anything short of a large drop means the wiring is broken, not that the
    problem is hard.
    """
    res = tr.train(_cfg(epochs=120, lr=1e-2),
                   _args(data_dir=processed_dir, out_dir=tmp_path / "b",
                         overfit_batches=1))

    assert np.isfinite(res["train_loss"]) and np.isfinite(res["overfit_start"])
    assert res["train_loss"] < res["overfit_start"] * 0.2, (
        f"loss barely moved: {res['overfit_start']:.5f} -> "
        f"{res['train_loss']:.5f}. The training loop is not learning; check "
        "that the optimizer steps and gradients flow."
    )


def test_overfit_mode_fails_when_the_loss_does_not_move(processed_dir, tmp_path):
    """The check has to be able to fail, or it certifies nothing.

    It could not, once: a run produced NaN for two hundred consecutive epochs
    and exited 0. A zero learning rate is the cheapest way to hold the loss
    flat, and a flat loss must now be an error rather than a result.
    """
    with pytest.raises(RuntimeError, match="overfitting"):
        tr.train(_cfg(epochs=20, lr=0.0),
                 _args(data_dir=processed_dir, out_dir=tmp_path / "flat",
                       overfit_batches=1))


# --------------------------------------------------------------------------
# metrics wiring
# --------------------------------------------------------------------------
def test_reported_metrics_are_per_depth_and_ignore_land(processed_dir, tmp_path):
    """The whole run has to end in the shape evaluate.py expects."""
    out = tmp_path / "run"
    cfg = _cfg(epochs=1)
    cfg["eval"]["save_figures"] = True
    res = tr.train(cfg, _args(data_dir=processed_dir, out_dir=out,
                              limit_train_batches=1, limit_val_batches=1))
    m = res["metrics"]
    assert m["rmse"].shape == (N_DEPTH,)
    assert np.isfinite(m["rmse"]).all()
    assert np.array_equal(m["depths"], DEPTHS)


def test_predictions_are_returned_in_degrees_celsius(processed_dir):
    """Metrics on normalised values would be unitless and unreportable."""
    ds = OceanDataset(processed_dir, "train")
    norm = compute_norm_stats(ds)
    sub = OceanDataset(processed_dir, "val", norm=norm, max_days=2)
    model = tr.build_model(_cfg(), ds.n_input)
    pred, true = tr.predict_split(model, sub, torch.device("cpu"), norm, batch_size=1)

    assert pred.shape == (2, N_DEPTH, N_LAT, N_LON)
    assert np.isnan(true[:, :, LAND_ROWS, :]).all(), "land must be NaN, not zero"
    assert np.nanmin(true) > 0.0 and np.nanmax(true) < 60.0


def test_final_metrics_come_from_the_best_checkpoint(processed_dir, tmp_path):
    """The reported number must be the selected model, not the last epoch.

    These diverge precisely when it matters. On the first real run, validation
    loss bottomed at epoch 5 and drifted upward for the remaining 54 - so the
    metrics reported at the end described a model the run had already rejected.
    Saving a best checkpoint and then scoring something else is not selection.
    """
    out = tmp_path / "ck"
    cfg = _cfg(epochs=3, lr=1e-2)
    cfg["eval"]["save_figures"] = True
    cfg["eval"]["metric_days"] = 4
    res = tr.train(cfg, _args(data_dir=processed_dir, out_dir=out))

    best = tr.load_checkpoint(out / "best.pt")
    assert res["scored_epoch"] == best["epoch"]

    # and the weights actually in the model at scoring time are that checkpoint's
    last = tr.load_checkpoint(out / "last.pt")
    if best["epoch"] != last["epoch"]:
        differs = any(
            not torch.equal(best["model_state"][k], last["model_state"][k])
            for k in best["model_state"]
        )
        assert differs, "best and last are identical; the test proves nothing"


def test_stage_comes_from_config_not_channel_count():
    """A Stage A run with derived channels must not be labelled Stage B.

    Adding lat, lon and day-of-year to the five GLORYS surface fields gives
    nine channels of a completely circular experiment. A count-based rule
    called that Stage B - the configuration that is valid and presentable -
    which is the exact confusion the label exists to prevent.
    """
    assert tr.resolve_stage({"stage": "A"}, 5) == "A"
    assert tr.resolve_stage({"stage": "A"}, 9) == "A"
    assert tr.resolve_stage({}, 5) == "A"          # default is the safe one
    assert tr.resolve_stage({"stage": "b"}, 7) == "B"


def test_stage_b_is_refused_when_the_data_cannot_support_it():
    """Winds are 2 of the 7 required channels and GLORYS carries none."""
    with pytest.raises(ValueError, match="stage B"):
        tr.resolve_stage({"stage": "B"}, 5)


def test_unknown_stage_is_an_error_not_a_default():
    with pytest.raises(ValueError, match="must be A or B"):
        tr.resolve_stage({"stage": "C"}, 5)
