"""Unit and integration tests for the Okeanos FastAPI service."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("torch")

from fastapi.testclient import TestClient

from okeanos.api.main import app
from okeanos.grid import DEPTHS, N_DEPTH, N_LAT, N_LON


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["version"] == "0.1.0"
    assert "model_loaded" in data
    assert "device" in data
    assert "timestamp" in data


def test_metadata_endpoint(client: TestClient):
    response = client.get("/metadata")
    assert response.status_code == 200
    data = response.json()
    assert data["grid_shape"] == [N_LAT, N_LON]
    assert len(data["depths"]) == N_DEPTH
    assert data["depths"] == DEPTHS.tolist()
    assert "in_channels" in data
    assert data["domain"]["lat_min"] == 5.0
    assert data["domain"]["lat_max"] == 30.0


def test_predict_date_missing(client: TestClient):
    # Missing date should return 404 Not Found
    response = client.get("/predict/1990-01-01")
    assert response.status_code == 404


def test_profile_missing_date(client: TestClient):
    # Profile for missing date should return 404 Not Found
    response = client.get("/profile/1990-01-01?lat=15.0&lon=75.0")
    assert response.status_code == 404


def test_profile_invalid_lat(client: TestClient):
    # Out of domain latitude (e.g. 50.0 N) should fail validation (422)
    response = client.get("/profile/2020-05-15?lat=50.0&lon=75.0")
    assert response.status_code == 422


def test_predict_tensor_valid(client: TestClient):
    # Query metadata to know exact expected in_channels
    meta = client.get("/metadata").json()
    in_ch = meta["in_channels"]

    # Create dummy input surface tensor
    tensor_payload = [[[0.0] * N_LON for _ in range(N_LAT)] for _ in range(in_ch)]
    response = client.post("/predict", json={"surface_data": tensor_payload})
    assert response.status_code == 200
    data = response.json()
    assert data["unit"] == "°C"
    assert data["shape"] == [N_DEPTH, N_LAT, N_LON]
    assert "model_loaded" in data
    assert "is_synthetic" in data

    # Verify behavioral pinning: land cells MUST be null (None), ocean cells float
    vol = data["data"]
    assert len(vol) == N_DEPTH
    assert len(vol[0]) == N_LAT
    assert len(vol[0][0]) == N_LON

    # Check top-left corner (5.0 N, 45.0 E - land cell near Somalia/Yemen or Deccan)
    # At least some land cells must be None
    flat_sample = [val for depth in vol for row in depth for val in row]
    has_nulls = any(val is None for val in flat_sample)
    has_floats = any(isinstance(val, float) for val in flat_sample)
    assert has_nulls, "Prediction volume must contain null values over land cells"
    assert has_floats, "Prediction volume must contain float values over ocean cells"
