"""Backend API tests for Ocean Explorer 3D."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or \
           "https://subsurface-explorer-2.preview.emergentagent.com"


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# --- /api/config ---
def test_config_ok(client):
    r = client.get(f"{BASE_URL}/api/config", timeout=30)
    assert r.status_code == 200
    d = r.json()
    for k in ("region", "depthLayers", "datasets", "variables", "zones", "observationDates"):
        assert k in d, f"missing {k}"
    assert len(d["depthLayers"]) == 15
    assert len(d["datasets"]) == 3
    assert len(d["variables"]) == 5
    assert len(d["zones"]) == 3
    assert len(d["observationDates"]) >= 6
    keys = {v["key"] for v in d["variables"]}
    assert {"sst", "sss", "ssh", "ucur", "uwind"} <= keys


# --- /api/floats ---
def test_floats_list(client):
    r = client.get(f"{BASE_URL}/api/floats", timeout=30)
    assert r.status_code == 200
    fl = r.json()
    assert isinstance(fl, list)
    assert len(fl) == 25, f"expected 25 floats, got {len(fl)}"
    ids = {f["id"] for f in fl}
    assert "5900137" in ids
    # No mongo _id leaked
    for f in fl:
        assert "_id" not in f
        for k in ("id", "name", "lat", "lon", "sst", "sea"):
            assert k in f


# --- /api/floats/{id} ---
def test_float_detail(client):
    r = client.get(f"{BASE_URL}/api/floats/5900137", timeout=30)
    assert r.status_code == 200
    d = r.json()
    assert d["id"] == "5900137"
    assert "profile" in d and len(d["profile"]) == 15
    assert "metrics" in d and len(d["metrics"]) == 15
    assert "_id" not in d
    p0 = d["profile"][0]
    for k in ("depth", "argo", "ai", "glorys"):
        assert k in p0


def test_float_not_found(client):
    r = client.get(f"{BASE_URL}/api/floats/9999999", timeout=30)
    assert r.status_code == 404
