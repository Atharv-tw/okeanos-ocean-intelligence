import pytest
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"]["status"] == "healthy"
    assert "version" in data["data"]
    assert "uptime" in data["data"]

def test_ready_endpoint():
    response = client.get("/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"]["ready"] is True
    assert "model_loaded" in data["data"]

def test_predict_endpoint_success():
    payload = {
        "latitude": 15.0,
        "longitude": 65.0,
        "date": "2024-01-15",
        "dataset": "ai"
    }
    response = client.post("/api/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "profile" in data["data"]
    assert len(data["data"]["profile"]) > 0
    assert "metadata" in data["data"]
    assert data["data"]["profile"][0]["depth"] == 0.0

def test_predict_endpoint_validation_error():
    # latitude out of bounds (-90 to 90)
    payload = {
        "latitude": 150.0,
        "longitude": 65.0,
        "date": "2024-01-15"
    }
    response = client.post("/api/predict", json=payload)
    assert response.status_code == 422
    data = response.json()
    assert data["success"] is False
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert "details" in data["error"]
