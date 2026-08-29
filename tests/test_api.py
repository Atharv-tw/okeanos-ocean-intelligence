"""Unit and integration tests for the Okeanos FastAPI service."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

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
    assert len(data["input_vars"]) == 7
    assert data["domain"]["lat_min"] == 5.0
    assert data["domain"]["lat_max"] == 30.0


def test_predict_point_valid(client: TestClient):
    # Test valid lat/lon point in Arabian Sea (15.0 N, 70.0 E)
    response = client.get("/predict/point?lat=15.0&lon=70.0")
    assert response.status_code == 200
    data = response.json()
    assert data["lat"] == 15.0
    assert data["lon"] == 70.0
    assert "is_ocean" in data
    assert len(data["profile"]) == N_DEPTH
    assert data["profile"][0]["depth_m"] == 0.0


def test_predict_point_invalid_lat(client: TestClient):
    # Latitude out of domain (e.g. 50.0 N) should fail validation
    response = client.get("/predict/point?lat=50.0&lon=70.0")
    assert response.status_code == 422


def test_predict_date(client: TestClient):
    response = client.post("/predict/date", json={"date": "2020-05-15"})
    assert response.status_code == 200
    data = response.json()
    assert data["date"] == "2020-05-15"
    assert data["unit"] == "°C"
    assert data["shape"] == [N_DEPTH, N_LAT, N_LON]
    assert len(data["data"]) == N_DEPTH
    assert len(data["data"][0]) == N_LAT
    assert len(data["data"][0][0]) == N_LON
