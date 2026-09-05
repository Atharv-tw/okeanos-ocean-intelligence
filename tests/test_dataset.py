
"""What the Dataset has to guarantee before any training result means anything.

Three properties, in order of how much damage they do when wrong:

1. no day crosses a split boundary - a leaked test day makes every score a lie;
2. `valid` is False over land AND below the sea floor, because that is what the
   loss and the metrics are restricted to;
3. normalisation statistics come from the training split alone.

Everything runs against the synthetic processed/ tree built in conftest.py, so
none of it waits on the real 13-year download.
"""

from pathlib import Path

import numpy as np
import pytest
import torch

from conftest import LAND_ROWS, write_synthetic_mask, write_synthetic_year
from okeanos import dataset as ds
from okeanos.grid import N_DEPTH, N_LAT, N_LON, SPLITS

DATA_B = Path(__file__).resolve().parents[1] / "data" / "processed_b"


@pytest.fixture(scope="module")
def train_ds(processed_dir):
    return ds.OceanDataset(processed_dir, "train")


@pytest.fixture(scope="module")
def norm(train_ds):
    return ds.compute_norm_stats(train_ds)


# --- shapes ---------------------------------------------------------------
def test_item_has_the_shapes_the_model_and_loss_expect(train_ds):
    item = train_ds[0]
    assert item["x"].shape == (train_ds.n_input, N_LAT, N_LON)
    assert item["y"].shape == (N_DEPTH, N_LAT, N_LON)
    assert item["valid"].shape == (N_DEPTH, N_LAT, N_LON)
    assert item["x"].dtype == torch.float32
    assert item["valid"].dtype == torch.bool


def test_input_channel_count_is_read_from_the_data(processed_dir, tmp_path):
    """Stage B adds winds; nothing may assume 5."""
    write_synthetic_year(tmp_path, 2010, days=3, n_input=7)
    write_synthetic_mask(tmp_path)
    assert ds.OceanDataset(tmp_path, "train").n_input == 7
    assert ds.OceanDataset(processed_dir, "train").n_input == 5


def test_batches_collate_to_the_model_input_shape(train_ds):
    batch = next(iter(ds.make_loader(train_ds, batch_size=3)))
    assert batch["x"].shape == (3, train_ds.n_input, N_LAT, N_LON)
    assert batch["y"].shape == (3, N_DEPTH, N_LAT, N_LON)


# --- splits ---------------------------------------------------------------
def test_every_day_falls_inside_its_split_window(processed_dir):
    for split in SPLITS:
        d = ds.OceanDataset(processed_dir, split)
        lo, hi = ds.split_bounds(split)
        assert d.dates.min() >= lo
        assert d.dates.max() <= hi


def test_no_test_date_appears_in_the_training_split(processed_dir):
    """The failure mode that quietly inflates every published number."""
    train = ds.OceanDataset(processed_dir, "train")
    test = ds.OceanDataset(processed_dir, "test")
    val = ds.OceanDataset(processed_dir, "val")
    assert not set(train.dates.tolist()) & set(test.dates.tolist())
    assert not set(train.dates.tolist()) & set(val.dates.tolist())
    assert not set(val.dates.tolist()) & set(test.dates.tolist())


def test_split_years_come_from_the_grid_module():
    assert ds.split_years("train")[0] == int(SPLITS["train"][0][:4])
    assert ds.split_years("test") == [2022]
    with pytest.raises(KeyError):
        ds.split_years("holdout")


def test_a_year_outside_the_window_is_ignored(tmp_path):
    """A stray file must not silently join a split it does not belong to."""
    write_synthetic_year(tmp_path, 2010, days=3)
    write_synthetic_mask(tmp_path)
    with pytest.raises(FileNotFoundError):
        ds.OceanDataset(tmp_path, "test")


def test_dates_are_in_chronological_order(train_ds):
    assert np.all(np.diff(train_ds.dates) > np.timedelta64(0, "D"))


def test_subsampling_spans_the_whole_window(train_ds, processed_dir):
    sub = ds.OceanDataset(processed_dir, "train", max_days=4)
    assert len(sub) == 4
    assert sub.dates[0] == train_ds.dates[0]
    assert sub.dates[-1] == train_ds.dates[-1]


# --- land and validity ----------------------------------------------------
def test_valid_is_false_over_land(train_ds):
    item = train_ds[0]
    assert not item["valid"][:, LAND_ROWS, :].any(), "land marked as valid"
    assert item["valid"][:, -1, :].all(), "open ocean marked invalid"


def test_valid_tightens_with_depth_where_the_sea_floor_rises(train_ds):
    """The 2D mask is a surface mask; deep levels are land in more places.

    Scoring a deep level on cells where GLORYS has no water there would compare
    the model against NaN dressed up as zero.
    """
    valid = train_ds[0]["valid"].numpy()
    per_level = valid.sum(axis=(1, 2))
    assert per_level[-1] < per_level[0]
    assert np.all(np.diff(per_level) <= 0)


def test_no_nans_reach_the_model(train_ds):
    """NaN * 0 is NaN, so a single NaN in y poisons every gradient."""
    for i in (0, len(train_ds) - 1):
        item = train_ds[i]
        assert torch.isfinite(item["x"]).all()
        assert torch.isfinite(item["y"]).all()


def test_land_cells_are_zeroed_not_left_as_garbage(train_ds):
    item = train_ds[0]
    assert torch.all(item["x"][:, LAND_ROWS, :] == 0)
    assert torch.all(item["y"][:, LAND_ROWS, :] == 0)


def test_mask_shape_is_validated(tmp_path):
    write_synthetic_year(tmp_path, 2010, days=2)
    with (tmp_path / "mask.npy").open("wb") as fh:
        np.save(fh, np.ones((10, 10), dtype=bool))
    with pytest.raises(ValueError, match="mask has shape"):
        ds.OceanDataset(tmp_path, "train")


def test_missing_mask_is_an_explicit_error(tmp_path):
    write_synthetic_year(tmp_path, 2010, days=2)
    with pytest.raises(FileNotFoundError, match="mask.npy"):
        ds.OceanDataset(tmp_path, "train")


# --- memory ---------------------------------------------------------------
def test_arrays_are_memory_mapped(train_ds):
    """13 years of targets are ~155 GB against 7.3 GB of RAM."""
    X, Y = train_ds._open(0)
    assert isinstance(X, np.memmap)
    assert isinstance(Y, np.memmap)


def test_dataset_survives_pickling_to_a_worker(train_ds):
    """Windows spawns DataLoader workers; memmaps do not pickle."""
    import pickle

    clone = pickle.loads(pickle.dumps(train_ds))
    assert clone[0]["x"].shape == train_ds[0]["x"].shape


# --- normalisation --------------------------------------------------------
def test_normalised_ocean_data_is_centred(train_ds, norm):
    train_ds.norm = norm
    try:
        stacked = np.stack([train_ds[i]["y"].numpy() for i in range(len(train_ds))])
        valid = np.stack([train_ds[i]["valid"].numpy() for i in range(len(train_ds))])
    finally:
        train_ds.norm = None
    for d in range(N_DEPTH):
        vals = stacked[:, d][valid[:, d]]
        assert abs(vals.mean()) < 0.2
        assert 0.5 < vals.std() < 2.0


def test_statistics_ignore_land(processed_dir, norm):
    """Land is NaN; a nanmean-free implementation would return NaN for every
    channel and the loss would be NaN from the first step."""
    assert np.isfinite(norm.x_mean).all()
    assert np.isfinite(norm.y_mean).all()
    assert (norm.y_std > 0).all()
    # Surface levels are warmer than 1000 m in the synthetic field, as in life.
    assert norm.y_mean[0] > norm.y_mean[-1]


def test_statistics_come_from_the_training_split_only(processed_dir, norm):
    """Fitting the scaler on val or test leaks the evaluation period."""
    val_stats = ds.compute_norm_stats(ds.OceanDataset(processed_dir, "val"))
    assert norm.split == "train"
    assert norm.n_days == len(ds.OceanDataset(processed_dir, "train"))
    assert not np.allclose(norm.y_mean, val_stats.y_mean)


def test_normalisation_round_trips(norm):
    y = np.random.default_rng(0).normal(20, 3, (N_DEPTH, 8, 9)).astype("float32")
    back = norm.denormalize_y(norm.normalize_y(y))
    assert np.allclose(back, y, atol=1e-3)


def test_normalisation_round_trips_for_tensors(norm):
    y = torch.randn(2, N_DEPTH, 8, 9)
    back = norm.denormalize_y(norm.normalize_y(y))
    assert torch.allclose(back, y, atol=1e-3)


def test_stats_survive_a_save_load_cycle(norm, tmp_path):
    """np.savez appends '.npz' to a bare path; the file must land where asked."""
    path = tmp_path / "norm_stats.npz"
    norm.save(path)
    assert path.exists()
    assert not (tmp_path / "norm_stats.npz.npz").exists()
    again = ds.NormStats.load(path)
    assert np.allclose(again.x_mean, norm.x_mean)
    assert np.allclose(again.y_std, norm.y_std)
    assert again.split == "train"


def test_stats_survive_a_checkpoint_round_trip(norm):
    again = ds.NormStats.from_dict(norm.to_dict())
    assert np.allclose(again.y_mean, norm.y_mean)
    assert again.n_days == norm.n_days


def test_constant_channel_does_not_divide_by_zero(tmp_path):
    """A dead channel would otherwise scale by 1/0 and NaN the whole run."""
    write_synthetic_year(tmp_path, 2010, days=2)
    write_synthetic_mask(tmp_path)
    flat = np.load(tmp_path / "X_2010.npy")
    flat[:, 2] = 7.0
    with (tmp_path / "X_2010.npy").open("wb") as fh:
        np.save(fh, flat)

    d = ds.OceanDataset(tmp_path, "train")
    stats = ds.compute_norm_stats(d)
    assert stats.x_std[2] == 1.0
    d.norm = stats
    assert torch.isfinite(d[0]["x"]).all()


def test_prepare_x_normalises_before_filling_land():
    """Order matters: land must become the training mean, not a raw zero.

    Filling first puts 0 degC and 0 PSU into land, which normalise to a large
    negative outlier sitting beside real ocean. The network was trained on land
    as zero *after* normalisation - the channel mean - so filling first is a
    train/inference mismatch that produces plausible numbers and no error.
    """
    import numpy as np

    from okeanos.dataset import NormStats

    n = NormStats(
        x_mean=np.array([28.0], dtype="float32"),
        x_std=np.array([2.0], dtype="float32"),
        y_mean=np.array([20.0], dtype="float32"),
        y_std=np.array([5.0], dtype="float32"),
        split="train", n_days=1,
    )
    x = np.array([[[[28.0, np.nan]]]], dtype="float32")   # one ocean, one land
    out = n.prepare_x(x)

    assert out[0, 0, 0, 0] == 0.0, "ocean at the mean should normalise to 0"
    assert out[0, 0, 0, 1] == 0.0, "land should be the mean, i.e. 0"

    # the wrong order, for contrast: 0 degC is 14 standard deviations out
    wrong = n.normalize_x(np.nan_to_num(x))
    assert wrong[0, 0, 0, 1] == -14.0


def test_prepare_x_applies_the_mask_not_just_finiteness():
    """A finite value over land is still land.

    Wind products are global and carry real numbers over land, so finiteness
    alone does not identify ocean - the mask has to be applied too.
    """
    import numpy as np

    from okeanos.dataset import NormStats

    n = NormStats(
        x_mean=np.array([0.0], dtype="float32"),
        x_std=np.array([1.0], dtype="float32"),
        y_mean=np.array([0.0], dtype="float32"),
        y_std=np.array([1.0], dtype="float32"),
        split="train", n_days=1,
    )
    x = np.array([[[[5.0, 5.0]]]], dtype="float32")
    mask = np.array([[[True, False]]])
    out = n.prepare_x(x, mask)
    assert out[0, 0, 0, 0] == 5.0
    assert out[0, 0, 0, 1] == 0.0, "finite over land must still be filled"


def test_prepare_x_round_trips_torch():
    import numpy as np
    import torch

    from okeanos.dataset import NormStats

    n = NormStats(
        x_mean=np.array([1.0], dtype="float32"),
        x_std=np.array([1.0], dtype="float32"),
        y_mean=np.array([0.0], dtype="float32"),
        y_std=np.array([1.0], dtype="float32"),
        split="train", n_days=1,
    )
    out = n.prepare_x(torch.tensor([[[[1.0, float("nan")]]]]))
    assert isinstance(out, torch.Tensor)
    assert torch.allclose(out, torch.zeros_like(out))


def test_history_stacks_prior_days_and_keeps_today_first():
    """Channels 0..C-1 must be today, so a history model's control matches.

    If the ordering were reversed, a model trained with history would see a
    different "today" from the one trained without, and the comparison between
    them would not be a comparison of history at all.
    """
    import numpy as np

    from okeanos.dataset import OceanDataset

    d0 = OceanDataset(data_dir=DATA_B, split="val", history=0, max_days=20)
    d3 = OceanDataset(data_dir=DATA_B, split="val", history=3, max_days=20)

    assert d3.n_input == d0.n_input * 4
    assert d3.n_raw_input == d0.n_raw_input

    i0 = int(np.nonzero(d0.dates == d3.dates[0])[0][0])
    np.testing.assert_allclose(d3[0]["x"][: d0.n_input].numpy(),
                               d0[i0]["x"].numpy(), atol=1e-5)


def test_history_drops_days_without_a_full_history():
    """Rather than padding, or borrowing across the year boundary."""
    from okeanos.dataset import OceanDataset

    d0 = OceanDataset(data_dir=DATA_B, split="val", history=0)
    d5 = OceanDataset(data_dir=DATA_B, split="val", history=5)
    # two years in the val split, so five days lost from each
    assert len(d0) - len(d5) == 10


def test_stats_tile_over_stacked_channels():
    """One set of statistics is correct for every repeated copy."""
    import numpy as np

    from okeanos.dataset import NormStats

    n = NormStats(
        x_mean=np.array([1.0, 2.0], dtype="float32"),
        x_std=np.array([1.0, 1.0], dtype="float32"),
        y_mean=np.array([0.0], dtype="float32"),
        y_std=np.array([1.0], dtype="float32"),
        split="train", n_days=1,
    )
    x = np.array([[[[1.0]], [[2.0]], [[1.0]], [[2.0]]]], dtype="float32")
    out = n.prepare_x(x)
    assert np.allclose(out, 0.0), "each copy should take the same statistics"

    with pytest.raises(ValueError, match="not a multiple"):
        n.prepare_x(np.zeros((1, 3, 1, 1), dtype="float32"))
