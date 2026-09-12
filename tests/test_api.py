"""Unit and integration tests for the Okeanos FastAPI service."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("torch")

from fastapi.testclient import TestClient

from okeanos.api.main import app
from okeanos.grid import N_DEPTH, N_LAT, N_LON


@pytest.fixture
def client():
    """A client whose service has a mask independent of the repository's data."""
    import numpy as np

    from okeanos.api import main as api_main

    with TestClient(app) as test_client:
        svc = api_main.model_service
        original = svc.mask
        original_loaded = svc.model_loaded

        mask = np.ones((N_LAT, N_LON), dtype=bool)
        mask[:12, :] = False
        svc.mask = mask
        svc.model_loaded = True

        try:
            yield test_client
        finally:
            svc.mask = original
            svc.model_loaded = original_loaded


def test_health_endpoint(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "model_loaded" in data


def test_metadata_endpoint(client: TestClient):
    response = client.get("/metadata")
    assert response.status_code == 200
    data = response.json()
    assert data["stage"] == "B"
    assert data["in_channels"] == 7
    assert data["grid_shape"] == [N_LAT, N_LON]
    assert len(data["depths"]) == N_DEPTH


def test_volume_date_missing(client: TestClient):
    # Missing date should return 404 Not Found
    response = client.get("/volume/1990-01-01")
    assert response.status_code == 404


def test_invalid_depth(client: TestClient):
    # Invalid depth should return 422
    response = client.get("/slice/2020-05-15/999.0")
    assert response.status_code == 422


def test_invalid_field(client: TestClient):
    response = client.get("/field/2020-05-15/invalid_var")
    assert response.status_code == 422


def test_observations_not_implemented(client: TestClient):
    response = client.get("/observations/2020-01")
    assert response.status_code == 501


# --- regression pins for the Stage A / fabrication defects ------------------
#
# Each of these corresponds to a way the service returned a plausible number
# that was wrong. They are cheap; the failures they pin were not.


def test_serves_stage_b_not_stage_a(client: TestClient):
    """Stage A is GLORYS predicting GLORYS and may never be presented."""
    data = client.get("/metadata").json()
    assert data["in_channels"] == 7, "5 channels is Stage A by definition"
    assert data.get("stage") == "B"


def test_input_vars_match_channel_count(client: TestClient):
    """These two fields contradicted each other: 7 names, in_channels 5."""
    data = client.get("/metadata").json()
    assert len(data["input_vars"]) == data["in_channels"]


def test_below_sea_floor_is_null_not_a_number():
    """The 2-D surface mask broadcast over 15 depths reported temperatures for
    2,916 cells at 1000 m where there is no water (DECISIONS.md 6.12)."""
    import numpy as np

    from okeanos.api import main as api_main

    with TestClient(app):
        svc = api_main.model_service
        t_files = sorted(svc.data_dir.glob("t_*.npy"))
        if not t_files:
            pytest.skip(f"no dated archive at {svc.data_dir}")
        date = str(np.load(t_files[0])[0])

        valid = np.asarray(svc.valid)
        deep_dry = valid[0] & ~valid[-1]
        if not deep_dry.any():
            pytest.skip("this mask has no cell that is ocean at 0 m and dry at 1000 m")
        rows, cols = np.nonzero(deep_dry)
        i, j = int(rows[0]), int(cols[0])

        vol, _ = svc.predict_date(date)
        assert np.isnan(vol[-1, i, j]), "1000 m must be NaN below the sea floor"
        assert np.isfinite(vol[0, i, j]), "0 m is ocean here and must be a number"


def test_refuses_to_serve_an_untrained_model(tmp_path, monkeypatch):
    """An untrained net plus identity normalisation returns raw activations
    labelled degrees Celsius, and /health used to report healthy anyway."""
    from okeanos.api.service import ModelService

    monkeypatch.delenv("OKEANOS_ALLOW_UNTRAINED", raising=False)
    with pytest.raises(RuntimeError, match="Refusing to serve an untrained model"):
        ModelService(checkpoint_path=tmp_path / "absent.pt")


def test_validation_serves_null_not_zero_for_a_missing_measurement(client: TestClient):
    """A NaN in the CSV used to 500 the request; the guard before that
    substituted 0.0, turning an absent measurement into a perfect score."""
    response = client.get("/validation")
    if response.status_code == 404:
        pytest.skip("reports/argo_validation.csv not present")
    assert response.status_code == 200
    stats = response.json()["stats"]
    assert stats, "expected per-depth rows"
    for row in stats:
        for key in ("rmse", "bias", "correlation"):
            assert row[key] is None or isinstance(row[key], float)


def test_stage_is_derived_from_the_channel_count(client: TestClient):
    """The Stage B guard in both viewers has to be able to fail.

    /metadata returned the constant "B", so a service loaded with a 5-channel
    Stage A checkpoint would still have announced Stage B and been displayed.
    """
    from okeanos.api.main import _stage

    assert _stage(7) == "B"
    assert _stage(5) == "A"
    assert _stage(6) == "unknown", "an unrecognised width must not claim Stage B"

    data = client.get("/metadata").json()
    assert data["stage"] == _stage(data["in_channels"])


def test_binary_shape_headers_are_readable_cross_origin(client: TestClient):
    """The viewer checks X-Shape before decoding. CORS has to let it see it."""
    # CORS response headers only appear when the request carries an Origin,
    # which is exactly the case the viewer is in and TestClient is not.
    response = client.get("/slice/2022-06-15/0",
                          headers={"Origin": "http://localhost:3000"})
    if response.status_code == 404:
        pytest.skip("no data on disk for that date")
    exposed = [h.strip() for h in
               response.headers.get("access-control-expose-headers", "").split(",")]
    assert "X-Shape" in exposed, "a shape check reading null passes on any payload"


def test_validation_does_not_vary_with_the_point(client: TestClient):
    """Skill is basin-wide. It must not change with a coordinate.

    /validation took lat and lon and scaled every RMSE, bias and correlation by
    `1 + 0.2*sin(2*lat)*cos(2*lon)` - "to simulate spatial variation" - while
    the viewer retitled the card "Model vs Observation" at that point. Nothing
    in this project measures skill per cell: the ARGO comparison is 24 months of
    basin-wide monthly means on a 1 degree grid.
    """
    plain = client.get("/validation")
    if plain.status_code == 404:
        pytest.skip("reports/argo_validation.csv not present")
    for lat, lon in ((15.0, 88.0), (25.0, 60.0), (8.5, 77.25)):
        located = client.get("/validation", params={"lat": lat, "lon": lon})
        assert located.status_code == 200
        assert located.json()["stats"] == plain.json()["stats"], (
            f"skill changed at {lat},{lon} - the numbers are being invented")


def test_validation_says_what_it_measured(client: TestClient):
    """A skill number without its product and period invites being read as the
    error at the point the user clicked."""
    response = client.get("/validation")
    if response.status_code == 404:
        pytest.skip("reports/argo_validation.csv not present")
    meta = response.json().get("meta")
    if meta is None:
        pytest.skip("reports/argo_validation.json not generated yet")
    assert meta["scope"] == "basin-wide"
    assert meta["product"], "the reference product has to be named"
    assert meta["matched_months"] > 0
