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
