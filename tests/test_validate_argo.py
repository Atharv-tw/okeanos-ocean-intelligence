import numpy as np
import pytest

pytest.importorskip("gsw")
pytest.importorskip("torch")

from okeanos.grid import LAT, LON
from okeanos.validate_argo import aggregate_to_argo, to_monthly

# Mock import gsw, or skip if not available, but gsw should be available since the script uses it.
# To be completely safe offline:
import gsw


def test_pressure_to_depth_conversion():
    """Verify TEOS-10 conversion produces reasonable physical depths."""
    # At 1000 dbar, the depth should be roughly 990m depending on latitude.
    # We test at 15 deg latitude (middle of our domain).
    pressure_dbar = np.array([[1000.0]])
    latitude = np.array([[15.0]])

    depth_m = -gsw.z_from_p(pressure_dbar, latitude)

    # 1000 dbar -> ~990m depth (not 1000m)
    assert 980.0 < depth_m[0, 0] < 995.0

def test_to_monthly():
    """Verify that daily predictions are averaged properly into 12 calendar months."""
    import pandas as pd

    # Create 365 days of synthetic data
    times = pd.date_range("2020-01-01", "2020-12-31", freq="D").values.astype("datetime64[D]")
    n_days = len(times)

    # shape: (n_days, depth, lat, lon)
    arr = np.zeros((n_days, 15, 2, 2), dtype=np.float32)

    # Make January data = 1.0, February data = 2.0
    months = times.astype("datetime64[M]").astype(int) % 12 + 1
    arr[months == 1] = 1.0
    arr[months == 2] = 2.0
    arr[months == 3] = 3.0

    monthly = to_monthly(arr, times)

    assert monthly.shape == (12, 15, 2, 2)
    assert np.allclose(monthly[0], 1.0)
    assert np.allclose(monthly[1], 2.0)
    assert np.allclose(monthly[2], 3.0)

def test_aggregate_to_argo():
    """Verify 0.25 deg predictions block-average properly to sparse ARGO grid."""
    # Let's create a small 0.25 prediction patch
    # LAT, LON are predefined in okeanos.grid
    n_depth = 1

    # Shape: (time, depth, lat, lon)
    pred_monthly = np.ones((12, n_depth, len(LAT), len(LON)), dtype=np.float32)

    # Let's set a distinct value in a 1.0 x 1.0 box around LAT[10], LON[10]
    center_lat = LAT[10]
    center_lon = LON[10]

    # Set this 1x1 degree block to 5.0

    # Set this 1x1 degree block to 5.0
    for i, lat_val in enumerate(LAT):
        for j, lon_val in enumerate(LON):
            if np.abs(lat_val - center_lat) <= 0.5 and np.abs(lon_val - center_lon) <= 0.5:
                pred_monthly[:, :, i, j] = 5.0

    # Define an ARGO grid exactly at the center
    argo_lat = np.array([center_lat])
    argo_lon = np.array([center_lon])

    out = aggregate_to_argo(pred_monthly, argo_lat, argo_lon)

    assert out.shape == (12, n_depth, 1, 1)
    # The output should perfectly average out to 5.0 since the whole block is 5.0
    assert np.nanmean(out) == 5.0

    # If we define an ARGO point far away (e.g., LAT[-1], LON[-1]), it should be 1.0
    argo_lat_far = np.array([LAT[-1]])
    argo_lon_far = np.array([LON[-1]])
    out_far = aggregate_to_argo(pred_monthly, argo_lat_far, argo_lon_far)
    assert np.nanmean(out_far) == 1.0
