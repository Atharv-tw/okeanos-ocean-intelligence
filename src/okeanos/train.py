"""Training loop for the subsurface reconstruction network.

Design constraints, in the order they cost the most if ignored:

**The loss is masked.** Roughly a third of the grid is land, and deeper levels
are land in more places still. An unmasked loss makes the network spend capacity
learning to output plausible temperatures over the Deccan plateau, and makes
every reported number a blend of ocean skill and land nonsense. `masked_mse_loss`
counts only cells the dataset marks valid; `tests/test_train.py` pins that
garbage over land cannot move it.

**Runs die.** The target hardware is a free Colab or Kaggle T4 session that can
vanish mid-epoch. State is written after every epoch - weights, optimizer,
scheduler, scaler, epoch, best metric and the normalisation statistics - and
``--resume`` picks up exactly where it stopped.

**Memory is tight.** 4 GB of VRAM locally, 16 GB on the T4. Days are streamed
from memory-mapped arrays, AMP is on by default, and gradient accumulation lets
a small batch stand in for a large one.

Usage
-----
    python -m okeanos.train --config configs/default.yaml
    python -m okeanos.train --resume                     # continue last run
    python -m okeanos.train --overfit-batches 1 --epochs 200   # ground rule 5
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
import yaml
from torch import nn

from okeanos.dataset import (
    NormStats,
    OceanDataset,
    compute_norm_stats,
    load_mask,
    make_loader,
)
from okeanos.evaluate import evaluate, report, save_curve
from okeanos.grid import DEPTHS, INPUT_VARS, N_DEPTH, SPLITS
from okeanos.history import record
from okeanos.log import get, human_time
from okeanos.models.unet import UNet
from okeanos.paths import results_dir

log = get("train")

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "default.yaml"
DEFAULT_DATA = REPO_ROOT / "data" / "processed"
DEFAULT_OUT = REPO_ROOT / "checkpoints"
RESULTS = results_dir()


# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------
def load_config(path: Path = DEFAULT_CONFIG) -> dict:
    with Path(path).open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    cfg.setdefault("model", {})
    cfg.setdefault("train", {})
    cfg.setdefault("eval", {})
    cfg.setdefault("data", {})
    return cfg


def apply_overrides(cfg: dict, args: argparse.Namespace) -> dict:
    """CLI beats file. Only flags the user actually passed are applied."""
    mapping = {
        "epochs": ("train", "epochs"),
        "batch_size": ("train", "batch_size"),
        "lr": ("train", "lr"),
        "num_workers": ("train", "num_workers"),
        "seed": ("train", "seed"),
        "accum_steps": ("train", "accum_steps"),
        "base_channels": ("model", "base_channels"),
        "depth": ("model", "depth"),
    }
    for attr, (section, key) in mapping.items():
        value = getattr(args, attr, None)
        if value is not None:
            cfg[section][key] = value
    if args.amp is not None:
        cfg["train"]["amp"] = args.amp
    if args.depth_weighting is not None:
        cfg["train"]["depth_weighting"] = args.depth_weighting
    return cfg


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def resolve_stage(cfg: dict, in_channels: int, history: int = 0) -> str:
    """Which experiment this is: A (GLORYS inputs) or B (real satellite inputs).

    Stage is a property of *where the inputs came from*, not how many there are,
    and inferring it from the channel count is wrong the moment a Stage A run
    gains a derived channel. Adding latitude, longitude and day-of-year to the
    five GLORYS surface fields gives nine channels of an entirely circular
    experiment; a count-based rule labels that Stage B - the configuration that
    is scientifically valid and presentable. That is the precise mistake the
    label exists to prevent.

    So it comes from the config, which already carried `stage:` and which
    nothing read. The count is used only to contradict a claim that cannot be
    true: Stage B means real satellite inputs, and winds are 2 of the 7 the
    problem statement requires, so fewer than 7 channels cannot be Stage B.
    """
    stage = str(cfg.get("stage", "A")).strip().upper()
    if stage not in {"A", "B"}:
        raise ValueError(f"config stage must be A or B, got {stage!r}")

    # History stacking repeats the same variables once per prior day, so the
    # channel count is (history + 1) times the number of variables. Comparing
    # the stacked count against INPUT_VARS would let three days of Stage A's
    # five channels - fifteen - look like Stage B, which is precisely the
    # inference this function exists to refuse.
    per_day = in_channels // (history + 1)
    if stage == "B" and per_day < len(INPUT_VARS):
        raise ValueError(
            f"config says stage B but the data has {per_day} variables "
            f"({in_channels} channels over {history + 1} day(s)), "
            f"and stage B requires the {len(INPUT_VARS)} in grid.INPUT_VARS - "
            "GLORYS carries no winds, so fewer than that is Stage A by "
            "definition. Fix the config or point --data-dir at Stage B arrays."
        )
    if stage == "A" and per_day >= len(INPUT_VARS):
        log.warning("config says stage A but there are %d input channels; "
                    "if these are real satellite inputs, set stage: B",
                    per_day)
    return stage


def resolve_device(name: str | None) -> torch.device:
    if name:
        return torch.device(name)
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


# --------------------------------------------------------------------------
# loss
# --------------------------------------------------------------------------
def depth_weights(alpha: float = 1.0, depths: np.ndarray = DEPTHS) -> torch.Tensor:
    """Per-level loss weights that lean towards depth, normalised to mean 1.

    Near-surface temperature is nearly given away by the SST input channel, so
    without this the network can drive the total loss down while learning almost
    nothing about the thermocline - which is the part of the answer that has any
    value. The ramp is in log-depth rather than level index because the levels
    are not evenly spaced (0-50 m holds six of the fifteen).

    Mean-1 normalisation keeps the loss magnitude comparable to the unweighted
    one, so a learning rate tuned with weighting off still works with it on.
    """
    d = np.asarray(depths, dtype="float64")
    ramp = np.log1p(d) / np.log1p(d.max())
    w = 1.0 + alpha * ramp
    w = w / w.mean()
    return torch.tensor(w, dtype=torch.float32)


def masked_mse_loss(
    pred: torch.Tensor,
    target: torch.Tensor,
    valid: torch.Tensor,
    weights: torch.Tensor | None = None,
    eps: float = 1e-8,
) -> torch.Tensor:
    """Mean squared error over valid ocean cells only.

    `valid` is (batch, n_depth, lat, lon) and is the whole point of this
    function: land cells, and ocean cells below the sea floor, contribute
    exactly nothing - not a small amount, nothing - to either the numerator or
    the denominator.
    """
    if pred.shape != target.shape:
        raise ValueError(f"pred {tuple(pred.shape)} != target {tuple(target.shape)}")
    v = valid.to(pred.dtype)
    if weights is not None:
        v = v * weights.to(pred.device, pred.dtype).reshape(1, -1, 1, 1)
    # nan_to_num guards the target: an invalid cell may hold NaN, and NaN * 0
    # is NaN, which would poison the gradient of every weight in the network.
    err = (pred - torch.nan_to_num(target)) ** 2
    return (err * v).sum() / v.sum().clamp_min(eps)


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------
def describe_variant(model: nn.Module, seed: int | None = None) -> str:
    """Short label separating the architecture arms in the run history.

    "unet" alone stopped being a sufficient identifier once the bottleneck
    became something we vary: a full-width run, a 32-channel embedding run and
    a skip-free run all record as the same model otherwise.

    `seed` is appended only when it is not the default 42, so the existing rows
    keep their labels and a replicate is visibly a replicate.
    """
    latent = getattr(model, "latent_channels", None)
    parts = ["unet-full" if latent is None else f"unet-latent{latent}"]

    # Every knob that changes the architecture has to appear, and "-noskip"
    # used to be emitted only on the latent branch - so a full-width skip-free
    # run recorded as plain "unet-full", identical to the control it was meant
    # to be compared against. A label that silently collides is worse than none.
    if not getattr(model, "use_skips", True):
        parts.append("noskip")
    if getattr(model, "zero_skips", False):
        parts.append("zeroskip")
    pool = getattr(model, "pool", "max")
    if pool != "max":
        parts.append(f"{pool}pool")
    if seed is not None and seed != 42:
        parts.append(f"seed{seed}")
    return "-".join(parts)


def build_model(cfg: dict, in_channels: int) -> nn.Module:
    m = cfg.get("model", {})
    arch = m.get("arch", "unet")
    if arch != "unet":
        raise ValueError(f"unknown model arch {arch!r}")
    latent = m.get("latent_channels")
    return UNet(
        in_channels=in_channels,
        out_channels=N_DEPTH,
        base_channels=int(m.get("base_channels", 48)),
        depth=int(m.get("depth", 4)),
        dropout=float(m.get("dropout", 0.1)),
        latent_channels=None if latent in (None, "", "none") else int(latent),
        use_skips=bool(m.get("use_skips", True)),
        zero_skips=bool(m.get("zero_skips", False)),
        pool=str(m.get("pool", "max")),
    )


# --------------------------------------------------------------------------
# epochs
# --------------------------------------------------------------------------
def run_epoch(
    model: nn.Module,
    batches,
    device: torch.device,
    optimizer: torch.optim.Optimizer | None = None,
    scaler: torch.amp.GradScaler | None = None,
    weights: torch.Tensor | None = None,
    accum_steps: int = 1,
    grad_clip: float = 0.0,
    max_batches: int | None = None,
) -> float:
    """One pass over `batches`. Training when `optimizer` is given, else eval.

    `batches` is any iterable of collated batches, which is what lets the
    overfit-one-batch check drive the real loop over a single cached batch
    instead of a parallel implementation that could diverge from it.
    """
    training = optimizer is not None
    model.train(training)
    use_amp = scaler is not None and scaler.is_enabled()

    total, count = 0.0, 0
    if training:
        optimizer.zero_grad(set_to_none=True)

    with torch.set_grad_enabled(training):
        for i, batch in enumerate(batches):
            if max_batches is not None and i >= max_batches:
                break
            x = batch["x"].to(device, non_blocking=True)
            y = batch["y"].to(device, non_blocking=True)
            v = batch["valid"].to(device, non_blocking=True)

            with torch.amp.autocast(device.type, enabled=use_amp):
                loss = masked_mse_loss(model(x), y, v, weights)

            if training:
                scaled = loss / accum_steps
                if scaler is not None:
                    scaler.scale(scaled).backward()
                else:
                    scaled.backward()
                if (i + 1) % accum_steps == 0:
                    _step(model, optimizer, scaler, grad_clip)

            total += float(loss.detach()) * x.shape[0]
            count += x.shape[0]

    # Flush a partial accumulation window so the last few batches of an epoch
    # are not silently discarded.
    if training and count and (i + 1) % accum_steps != 0:
        _step(model, optimizer, scaler, grad_clip)

    return total / count if count else float("nan")


def amp_is_usable(model: nn.Module, batch: dict, device: torch.device) -> bool:
    """Does mixed precision actually compute the right answer on this GPU?

    Normally a rhetorical question. It is not on a GTX 1650 (TU117): cuDNN 9.10
    returns a partly-NaN result from an ordinary fp16 3x3 convolution there,
    with finite inputs and finite weights and no possibility of overflow. The
    network then emits NaN everywhere and the loss is NaN from the first step.

    That failure was loud. The same defect producing *finite* garbage would not
    be, so this runs one forward pass both ways and refuses to take mixed
    precision on trust.

    **The probe uses the whole batch, never a slice.** cuDNN selects an
    algorithm per tensor shape, and only some of them are affected: at this
    layer's shape the fault appears at batch 4 and 16 but not at 1, 2, 3 or 8.
    A probe on a two-sample slice therefore passed while the real run produced
    NaN on every step. Probing anything other than the shape training will
    actually use tests the wrong kernel.

    Returns True if AMP looks sound, False if it does not.
    """
    if device.type != "cuda":
        return False
    was_training = model.training
    model.eval()
    try:
        with torch.no_grad():
            x = batch["x"].to(device)
            ref = model(x)
            if not torch.isfinite(ref).all():
                log.warning("fp32 forward is already non-finite; not blaming AMP")
                return True
            with torch.amp.autocast(device.type, enabled=True):
                got = model(x)
            if not torch.isfinite(got).all():
                bad = int((~torch.isfinite(got)).sum())
                log.error(
                    "mixed precision is broken on this GPU: %d of %d outputs are "
                    "non-finite under autocast while fp32 is clean (%s, cuDNN %s). "
                    "Falling back to fp32 - correct but slower. The T4 this is "
                    "meant to train on is a different die and is not expected to "
                    "hit this; re-check there rather than assuming.",
                    bad, got.numel(), torch.cuda.get_device_name(device),
                    torch.backends.cudnn.version(),
                )
                return False
    finally:
        model.train(was_training)
    return True


def _step(model, optimizer, scaler, grad_clip: float) -> None:
    if scaler is not None and scaler.is_enabled():
        if grad_clip > 0:
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
        scaler.step(optimizer)
        scaler.update()
    else:
        if grad_clip > 0:
            nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
        optimizer.step()
    optimizer.zero_grad(set_to_none=True)


@torch.no_grad()
def predict_split(
    model: nn.Module, dataset: OceanDataset, device: torch.device,
    norm: NormStats, batch_size: int = 4,
) -> tuple[np.ndarray, np.ndarray]:
    """Predictions and truth in degC for a (subsampled) split.

    **Always absolute temperature, even when the model regresses anomalies.**
    An anomaly run's raw output is a departure from climatology, and scoring
    that against an anomaly truth would put a number in `reports/` that is not
    the same quantity as every other row - the RMSE would look far better while
    measuring something else. The climatology is added back to both sides here,
    so the target formulation never changes what the metric means.

    Holds both volumes in RAM, so only ever call this on a dataset built with
    `stride`/`max_days`. A full validation split is ~21 GB.
    """
    model.eval()
    loader = make_loader(dataset, batch_size=batch_size)
    clim = dataset.climatology
    preds, trues = [], []
    for batch in loader:
        out = model(batch["x"].to(device)).float().cpu()
        p = norm.denormalize_y(out).numpy()
        truth = norm.denormalize_y(batch["y"]).numpy()
        if clim is not None:
            from okeanos.anomaly import doy_index
            dates = batch["date"].numpy().astype("datetime64[D]")
            back = clim[doy_index(dates)]
            p = p + back
            truth = truth + back
        preds.append(p)
        # Metrics must not see the zeros we substituted for land.
        trues.append(np.where(batch["valid"].numpy(), truth, np.nan))
    return np.concatenate(preds), np.concatenate(trues)


# --------------------------------------------------------------------------
# checkpoints
# --------------------------------------------------------------------------
def save_checkpoint(path: Path, **state) -> None:
    """Atomic write: a session killed mid-save must not leave a torn file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with tmp.open("wb") as fh:
        torch.save(state, fh)
    tmp.replace(path)


def load_checkpoint(path: Path, map_location="cpu") -> dict:
    with Path(path).open("rb") as fh:
        return torch.load(fh, map_location=map_location, weights_only=False)


def load_for_inference(path: Path, map_location="cpu") -> tuple[nn.Module, NormStats, dict]:
    """Rebuild a trained model plus the exact normalisation it was trained with."""
    ck = load_checkpoint(path, map_location)
    model = build_model(ck["config"], ck["in_channels"])
    model.load_state_dict(ck["model_state"])
    model.eval()
    return model, NormStats.from_dict(ck["norm"]), ck


# --------------------------------------------------------------------------
# training
# --------------------------------------------------------------------------
def train(cfg: dict, args: argparse.Namespace) -> dict:
    tcfg, ecfg = cfg["train"], cfg["eval"]
    data_dir = Path(args.data_dir or cfg["data"].get("processed_dir", DEFAULT_DATA))
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    out_dir = Path(args.out_dir or DEFAULT_OUT)
    out_dir.mkdir(parents=True, exist_ok=True)

    seed = int(tcfg.get("seed", 42))
    set_seed(seed)
    device = resolve_device(args.device)
    epochs = int(tcfg.get("epochs", 60))
    batch_size = int(tcfg.get("batch_size", 4))
    accum_steps = max(1, int(tcfg.get("accum_steps", 1)))
    amp = bool(tcfg.get("amp", True)) and device.type == "cuda"

    mask = load_mask(data_dir)
    # History is a data property, so it has to reach every split identically
    # - a model trained on stacked inputs and validated on single-day ones
    # would fail on a channel-count mismatch, and one that silently did not
    # would be scored on inputs it never saw.
    # `history_days`, not `history` - the latter is already the per-epoch loss
    # curve further down, and reusing the name meant the evaluation dataset was
    # constructed with a list of epoch dicts where an integer was expected.
    history_days = int(cfg.get("data", {}).get("history", 0))

    # Target formulation. "anomaly" hands the model the seasonal cycle and the
    # mean stratification for free and asks only for the departure; the
    # climatology is fitted on the *training* years and applied unchanged to
    # every split, and every metric is still computed in absolute space (see
    # predict_split), so an anomaly run stays comparable with every other row.
    target = str(cfg.get("target", "absolute")).strip().lower()
    if target not in {"absolute", "anomaly"}:
        raise ValueError(f"target must be 'absolute' or 'anomaly', got {target!r}")
    clim = clim_fp = None
    if target == "anomaly":
        from okeanos.anomaly import fingerprint, fit_climatology
        from okeanos.dataset import available_years
        train_years = available_years(data_dir, "train")
        clim = fit_climatology(data_dir, train_years)
        clim_fp = fingerprint(clim, train_years)
        log.info("target=anomaly, climatology from %s..%s, fingerprint %s",
                 train_years[0], train_years[-1], clim_fp)

    train_ds = OceanDataset(data_dir, "train", mask=mask, history=history_days,
                            climatology=clim)

    last_path = out_dir / "last.pt"
    best_path = out_dir / "best.pt"
    norm_path = out_dir / "norm_stats.npz"

    resume_from = None
    if args.resume:
        resume_from = last_path if args.resume == "auto" else Path(args.resume)
        if not resume_from.exists():
            log.warning("nothing to resume from at %s - starting fresh", resume_from)
            resume_from = None

    # Normalisation comes from the training split alone, and is reused verbatim
    # on resume so the model never sees a different input scale mid-run.
    if resume_from is not None:
        norm = NormStats.from_dict(load_checkpoint(resume_from)["norm"])
    else:
        norm = None
        if norm_path.exists():
            cached = NormStats.load(norm_path)
            # A cached file says nothing about which years produced it. One
            # written when a single year had been ingested was still sitting in
            # checkpoints/ after all ten training years landed, and would have
            # been reused in silence - the model would have trained on a decade
            # scaled by 2010 alone. Day count is the cheap check that catches it.
            if cached.split == train_ds.split and cached.n_days == len(train_ds):
                norm = cached
            else:
                log.warning(
                    "ignoring %s: built from %d %s days, this split has %d - "
                    "recomputing",
                    norm_path.name, cached.n_days, cached.split, len(train_ds),
                )
        if norm is None:
            norm = compute_norm_stats(train_ds)
            norm.save(norm_path)
    train_ds.norm = norm

    val_ds = None
    try:
        val_ds = OceanDataset(data_dir, "val", norm=norm, mask=mask,
                              history=history_days, climatology=clim)
    except (FileNotFoundError, ValueError) as exc:
        log.warning("no validation split available (%s); selecting on train loss", exc)

    in_channels = train_ds.n_input
    model = build_model(cfg, in_channels).to(device)
    log.info("%s  device=%s  amp=%s", model.describe(), device, amp)

    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=float(tcfg.get("lr", 3e-4)),
        weight_decay=float(tcfg.get("weight_decay", 1e-5)),
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(epochs, 1))
    scaler = torch.amp.GradScaler(device.type, enabled=amp)

    weights = None
    if tcfg.get("depth_weighting", False):
        weights = depth_weights(float(tcfg.get("depth_weight_alpha", 1.0)))
        log.info("depth weighting on: %s", np.array2string(weights.numpy(), precision=2))

    start_epoch, best = 0, float("inf")
    prior_history: list[dict] = []
    if resume_from is not None:
        ck = load_checkpoint(resume_from, map_location=device)
        model.load_state_dict(ck["model_state"])
        optimizer.load_state_dict(ck["optimizer_state"])
        scheduler.load_state_dict(ck["scheduler_state"])
        if ck.get("scaler_state") is not None:
            scaler.load_state_dict(ck["scaler_state"])
        start_epoch = int(ck["epoch"]) + 1
        best = float(ck["best_metric"])
        # Carry the loss curve across the restart. A run that survives three
        # Colab sessions should still produce one continuous history, not just
        # the epochs from whichever session happened to finish.
        prior_history = list(ck.get("history", []))
        log.info("resumed %s at epoch %d (best %.5f, %d prior epochs)",
                 resume_from, start_epoch, best, len(prior_history))

    train_loader = make_loader(
        train_ds, batch_size=batch_size, shuffle=True,
        num_workers=int(tcfg.get("num_workers", 0)),
        pin_memory=device.type == "cuda", drop_last=False, seed=seed,
    )
    val_loader = (
        make_loader(val_ds, batch_size=batch_size,
                    num_workers=int(tcfg.get("num_workers", 0)),
                    pin_memory=device.type == "cuda")
        if val_ds is not None else None
    )

    # Mixed precision is verified against fp32 on a real batch rather than
    # assumed to work. See amp_is_usable.
    if amp:
        probe_batch = next(iter(train_loader))
        if not amp_is_usable(model, probe_batch, device):
            amp = False
            scaler = torch.amp.GradScaler(device.type, enabled=False)

    # Ground rule 5: prove the loop before spending hours on it.
    if args.overfit_batches:
        cached = []
        for i, b in enumerate(train_loader):
            if i >= args.overfit_batches:
                break
            cached.append(b)
        log.info("overfitting %d batch(es) for %d epochs", len(cached), epochs)
        first = None
        for ep in range(epochs):
            loss = run_epoch(model, cached, device, optimizer, scaler, weights,
                             accum_steps=1, grad_clip=float(tcfg.get("grad_clip", 0.0)))
            if first is None:
                first = loss
            if ep % max(1, epochs // 10) == 0 or ep == epochs - 1:
                log.info("overfit epoch %3d  loss %.6f", ep, loss)

        # The point of this mode is to *fail* when the loop is wrong. It ran
        # 200 epochs of NaN and exited 0 once; a check that cannot fail proves
        # nothing. A correct loop drives a handful of batches into the ground.
        threshold = 0.2 * first if np.isfinite(first) else float("nan")
        ok = np.isfinite(loss) and np.isfinite(first) and loss < threshold
        log.info("overfit %s: %.6f -> %.6f (needed < %.6f)",
                 "PASSED" if ok else "FAILED", first, loss, threshold)
        if not ok:
            raise RuntimeError(
                f"overfitting {len(cached)} batch(es) for {epochs} epochs took the "
                f"loss from {first} to {loss}, not below {threshold}. The training "
                "loop, the data or the precision is wrong - fix it before spending "
                "GPU hours on a real run."
            )
        return {"train_loss": loss, "overfit": True, "overfit_start": first}

    history = list(prior_history)
    grad_clip = float(tcfg.get("grad_clip", 0.0))
    for epoch in range(start_epoch, epochs):
        t0 = time.time()
        tr = run_epoch(model, train_loader, device, optimizer, scaler, weights,
                       accum_steps=accum_steps, grad_clip=grad_clip,
                       max_batches=args.limit_train_batches)
        # A whole epoch of non-finite loss is not a bad epoch, it is a broken
        # run. Continuing would checkpoint NaN weights over a good `last.pt`
        # and report a loss curve made of holes.
        if not np.isfinite(tr):
            raise RuntimeError(
                f"training loss is {tr} at epoch {epoch}; refusing to continue. "
                "Check the inputs for NaN and try --no-amp."
            )
        va = (
            run_epoch(model, val_loader, device, weights=weights,
                      max_batches=args.limit_val_batches)
            if val_loader is not None else tr
        )
        scheduler.step()
        history.append({"epoch": epoch, "train": tr, "val": va})
        log.info("epoch %3d/%d  train %.5f  val %.5f  lr %.2e  %s",
                 epoch, epochs - 1, tr, va, scheduler.get_last_lr()[0],
                 human_time(time.time() - t0))

        improved = va < best
        if improved:
            best = va
        state = {
            "epoch": epoch, "best_metric": best,
            "model_state": model.state_dict(),
            "optimizer_state": optimizer.state_dict(),
            "scheduler_state": scheduler.state_dict(),
            "scaler_state": scaler.state_dict() if amp else None,
            "config": cfg, "in_channels": in_channels,
            "norm": norm.to_dict(), "history": history,
            # Which years produced these weights. Without it a checkpoint
            # scored months later cannot say what it was trained on, and the
            # history row it generates is uninterpretable.
            "train_years": train_ds.years,
        }
        save_checkpoint(last_path, **state)
        if improved:
            save_checkpoint(best_path, **state)

    results = {"best_metric": best, "history": history, "checkpoint": str(last_path)}

    # Score the BEST checkpoint, not whatever the last epoch happened to leave
    # in memory. The two diverge exactly when it matters: on the first real run
    # validation loss bottomed at epoch 5 and drifted upward for the remaining
    # 54, so the reported metrics came from a model measurably worse than the
    # one the run had already selected and saved. Checkpoint selection that the
    # reported number then ignores is not selection.
    if best_path.exists():
        ck = load_checkpoint(best_path, map_location=device)
        model.load_state_dict(ck["model_state"])
        log.info("scoring best checkpoint (epoch %s, val %.5f), not epoch %d",
                 ck.get("epoch"), ck.get("best_metric", float("nan")), epochs - 1)
        results["scored_epoch"] = ck.get("epoch")

    # Prediction and truth are held in RAM. The full validation split is 2.0 GiB
    # of float32 across both - an earlier comment here claimed ~21 GB and used
    # that to justify a 60-day cap, which is why the network was scored on a
    # different evaluation set from the baselines it is compared against.
    # metric_days: 0 means the whole split.
    if val_ds is not None and ecfg.get("save_figures", True):
        metric_days = int(ecfg.get("metric_days", 0)) or None
        sub = OceanDataset(data_dir, ecfg.get("split", "val"), norm=norm,
                           history=history_days, climatology=clim,
                           mask=mask, max_days=metric_days)
        pred, true = predict_split(model, sub, device, norm, batch_size)
        res = evaluate(pred, true, mask)
        log.info("%s", report(res, name=f"unet [{sub.split}, {len(sub)} days]"))
        RESULTS.mkdir(exist_ok=True)
        save_curve(res, RESULTS / "rmse_by_depth_unet.png", title="U-Net")
        results["metrics"] = res

        # The network has to land in the same places the baselines do, or the
        # one model the project exists to build is the one model absent from
        # the comparison. baseline_unet.npz is what report.py reads; the
        # history row is what makes the run comparable to the ladder later.
        np.savez(RESULTS / "baseline_unet.npz",
                 **{k: v for k, v in res.items() if isinstance(v, np.ndarray)})
        meta = {
            "model": "unet",
            "train_years": train_ds.years,
            "eval_split": sub.split,
            "eval_years": sub.years,
            "eval_days": len(sub),
            "in_channels": in_channels,
            "history": history_days,
            "stage": resolve_stage(cfg, in_channels, history_days),
            "params": sum(p.numel() for p in model.parameters()),
            # Architecture variant. Three runs of "unet" that differ only in
            # their bottleneck are indistinguishable in history.jsonl without
            # this, and telling comparable rows apart after the fact is the
            # whole point of keeping the file.
            "latent_channels": getattr(model, "latent_channels", None),
            "use_skips": getattr(model, "use_skips", True),
            "pool": getattr(model, "pool", "max"),
            "zero_skips": getattr(model, "zero_skips", False),
            "variant": describe_variant(model, seed),
            # Which epoch the reported numbers came from. The scored checkpoint
            # is the best one, not the last, and on the 2026-09-02 run that was
            # epoch 8 of 60 - a fact worth having in the record rather than
            # only in a log line.
            "scored_epoch": results.get("scored_epoch"),
            # Which machine produced this. Runs now exist from three devices -
            # CPU for the regression baselines, a GTX 1650 locally, a Kaggle
            # T4 - and at margins of half a percent the device is part of the
            # provenance rather than a footnote.
            "device": str(device),
            "gpu": (torch.cuda.get_device_name(0)
                    if torch.cuda.is_available() and str(device).startswith("cuda")
                    else None),
            "torch": torch.__version__,
            "epochs_completed": epochs,
            "batch_size": batch_size,
            "accum_steps": accum_steps,
            "lr": float(tcfg.get("lr", 3e-4)),
            "amp": amp,
            # Without this, replicates of one configuration are indistinguishable
            # rows and the run-to-run spread cannot be recovered from the file -
            # which is the whole point of running them.
            "seed": seed,
            "target": target,
            "clim_fingerprint": clim_fp,
            "best_metric": best,
            "mean_rmse": res["rmse_mean"],
            "mean_corr": res["corr_mean"],
        }
        with (RESULTS / "baseline_unet.json").open("w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        record({**meta,
                "rmse_mean_sub": res["rmse_mean_sub"],
                "corr_mean_sub": res["corr_mean_sub"],
                "rmse_thermocline": res["rmse_thermocline"],
                "corr_thermocline": res["corr_thermocline"]})

    return results


# --------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--device", default=None, help="cuda, cpu; default: auto")
    ap.add_argument("--resume", nargs="?", const="auto", default=None,
                    metavar="PATH", help="resume from PATH, or the last checkpoint")

    ap.add_argument("--epochs", type=int, default=None)
    ap.add_argument("--batch-size", type=int, default=None)
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--accum-steps", type=int, default=None)
    ap.add_argument("--num-workers", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--base-channels", type=int, default=None)
    ap.add_argument("--depth", type=int, default=None)

    amp = ap.add_mutually_exclusive_group()
    amp.add_argument("--amp", dest="amp", action="store_true", default=None)
    amp.add_argument("--no-amp", dest="amp", action="store_false")
    dw = ap.add_mutually_exclusive_group()
    dw.add_argument("--depth-weighting", dest="depth_weighting",
                    action="store_true", default=None)
    dw.add_argument("--no-depth-weighting", dest="depth_weighting", action="store_false")

    ap.add_argument("--overfit-batches", type=int, default=0,
                    help="train on N batches only, to prove the loop (ground rule 5)")
    ap.add_argument("--limit-train-batches", type=int, default=None)
    ap.add_argument("--limit-val-batches", type=int, default=None)
    args = ap.parse_args(argv)

    cfg = apply_overrides(load_config(args.config), args)
    log.info("splits: %s", "  ".join(f"{k}:{v[0][:4]}-{v[1][:4]}" for k, v in SPLITS.items()))
    train(cfg, args)


if __name__ == "__main__":
    main()
