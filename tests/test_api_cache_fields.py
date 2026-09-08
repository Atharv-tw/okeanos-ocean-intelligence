"""Unit tests for FieldsReader, PredictionCache, and build_cache script."""

from pathlib import Path

import numpy as np
import pytest

from okeanos.api.cache import PredictionCache, compute_fingerprint
from okeanos.api.fields import FieldsReader
from okeanos.api.service import ModelService
from okeanos.grid import N_DEPTH, N_INPUT, N_LAT, N_LON


@pytest.fixture
def synthetic_data_dir(tmp_path: Path) -> Path:
    """Creates synthetic X_<year>.npy, Y_<year>.npy, t_<year>.npy, and mask.npy for testing."""
    data_dir = tmp_path / "data" / "processed"
    data_dir.mkdir(parents=True)

    # 3 days in year 2020
    dates = np.array(["2020-01-01", "2020-01-02", "2020-01-03"], dtype="datetime64[D]")
    np.save(data_dir / "t_2020.npy", dates)

    # Surface inputs X: (3, 5, 101, 241)
    x_data = np.random.randn(3, N_INPUT, N_LAT, N_LON).astype(np.float32)
    np.save(data_dir / "X_2020.npy", x_data)

    # Subsurface targets Y: (3, 15, 101, 241)
    y_data = np.random.randn(3, N_DEPTH, N_LAT, N_LON).astype(np.float32)
    np.save(data_dir / "Y_2020.npy", y_data)

    # Mask (ocean everywhere except lat=0, lon=0)
    mask = np.ones((N_LAT, N_LON), dtype=bool)
    mask[0, 0] = False
    np.save(data_dir / "mask.npy", mask)

    return data_dir


def test_fields_reader(synthetic_data_dir: Path):
    reader = FieldsReader(data_dir=synthetic_data_dir)

    # Test date index lookup
    idx = reader.get_date_index(2020, "2020-01-02")
    assert idx == 1

    invalid_idx = reader.get_date_index(2020, "2020-12-31")
    assert invalid_idx is None

    # Test get_surface
    x_surf = reader.get_surface("2020-01-02")
    assert x_surf is not None
    assert x_surf.shape == (N_INPUT, N_LAT, N_LON)
    assert x_surf.dtype == np.float32

    # Test get_target
    y_target = reader.get_target("2020-01-02")
    assert y_target is not None
    assert y_target.shape == (N_DEPTH, N_LAT, N_LON)
    assert y_target.dtype == np.float32

    # Test missing date
    assert reader.get_surface("2025-01-01") is None


def test_prediction_cache_float16_and_fingerprint(tmp_path: Path):
    cache_dir = tmp_path / "cache"
    cache = PredictionCache(cache_dir=cache_dir)

    ckpt_path = tmp_path / "dummy_checkpoint.pt"
    ckpt_path.write_bytes(b"dummy_weights_12345")

    fingerprint = compute_fingerprint(checkpoint_path=ckpt_path)
    assert len(fingerprint) == 16

    # Test volume caching
    vol_f32 = np.random.randn(N_DEPTH, N_LAT, N_LON).astype(np.float32)
    vol_f32[0, 0, 0] = np.nan  # Land cell NaN

    cache.put("2020-01-01", vol_f32, fingerprint=fingerprint)

    # Verify cache validity
    assert cache.is_valid(fingerprint) is True
    assert cache.is_valid("wrong_fingerprint") is False

    # Retrieve volume
    retrieved = cache.get("2020-01-01", expected_fingerprint=fingerprint)
    assert retrieved is not None
    assert retrieved.dtype == np.float32
    assert retrieved.shape == (N_DEPTH, N_LAT, N_LON)
    assert np.isnan(retrieved[0, 0, 0])  # NaN preserved

    # Temperature values should match float16 precision
    np.testing.assert_allclose(retrieved[1:], vol_f32[1:], rtol=1e-3, atol=1e-3)

    # Rejection on stale fingerprint
    stale_get = cache.get("2020-01-01", expected_fingerprint="stale_hash")
    assert stale_get is None


def test_model_service_cache_integration(
    synthetic_data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # This exercises the cache, not the model, so an untrained network is fine -
    # but it has to be asked for. Without the flag ModelService refuses to
    # start, because an untrained net returns fabricated temperatures labelled
    # as degrees Celsius and nothing downstream can tell.
    monkeypatch.setenv("OKEANOS_ALLOW_UNTRAINED", "1")
    cache_dir = synthetic_data_dir.parent / "cache"
    service = ModelService(data_dir=synthetic_data_dir, checkpoint_path=tmp_path / "nonexistent.pt")

    # First call: cache miss, computes inference and caches result
    vol1, time1 = service.predict_date("2020-01-01")
    assert vol1.shape == (N_DEPTH, N_LAT, N_LON)

    # Verify cached file was written
    cached_file = cache_dir / "pred_2020-01-01.npy"
    assert cached_file.exists()
    assert np.load(cached_file).dtype == np.float16

    # Clear RAM LRU cache to force disk cache reading
    service._volume_cache.clear()

    # Second call: cache hit from float16 disk cache
    vol2, time2 = service.predict_date("2020-01-01")
    assert vol2.shape == (N_DEPTH, N_LAT, N_LON)
    np.testing.assert_allclose(vol1[1:], vol2[1:], rtol=1e-3, atol=1e-3)


def test_build_cache_cli(synthetic_data_dir: Path, tmp_path: Path, monkeypatch):
    from scripts.build_cache import main

    cache_dir = tmp_path / "cache_cli"
    ckpt_path = tmp_path / "nonexistent_ckpt.pt"

    test_args = [
        "build_cache.py",
        "--data-dir", str(synthetic_data_dir),
        "--cache-dir", str(cache_dir),
        "--checkpoint", str(ckpt_path),
        "--years", "2020",
        "--device", "cpu",
    ]

    monkeypatch.setattr("sys.argv", test_args)
    ret = main()
    assert ret == 0

    assert (cache_dir / "metadata.json").exists()
    assert (cache_dir / "pred_2020-01-01.npy").exists()
    assert (cache_dir / "pred_2020-01-02.npy").exists()
    assert (cache_dir / "pred_2020-01-03.npy").exists()

    arr = np.load(cache_dir / "pred_2020-01-01.npy")
    assert arr.shape == (N_DEPTH, N_LAT, N_LON)
    assert arr.dtype == np.float16

