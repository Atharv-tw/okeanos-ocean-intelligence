"""FastAPI application main module for Okeanos API."""

from __future__ import annotations

import datetime
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, HTTPException, Path, Query, status
from fastapi.middleware.cors import CORSMiddleware

from okeanos.api import __version__
from okeanos.api.schemas import (
    HealthResponse,
    MetadataResponse,
    PredictProfileResponse,
    PredictResponse,
    PredictTensorRequest,
    ValidateResponse,
    DepthPointValue,
    ReadyResponse,
)
from okeanos.api.service import ModelService
from okeanos.api.ui_routes import client as mongo_client
from okeanos.api.ui_routes import seed_floats, ui_router

# Global service instance initialized in lifespan
model_service: ModelService | None = None

@asynccontextmanager
async def lifespan(_app: FastAPI):
    global model_service
    await seed_floats()
    model_service = ModelService()
    yield
    if mongo_client:
        mongo_client.close()

app = FastAPI(
    title="Okeanos — Ocean Subsurface Temperature Reconstruction API",
    description=(
        "Production REST API for reconstructing 3D subsurface ocean temperature "
        "fields (0–1000m) in the North Indian Ocean from surface satellite observations. "
        "SIH 2026 Problem Statement ID SIH26066."
    ),
    version=__version__,
    lifespan=lifespan,
)

app.include_router(ui_router, prefix="/api")

# Enable CORS for Track A Web Visualizer (allow_credentials=False for wildcard origin compatibility)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    """Returns service health, version, device, and checkpoint status."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")

    return HealthResponse(
        status="healthy",
        version=__version__,
        model_loaded=model_service.model_loaded,
        checkpoint_path=str(model_service.checkpoint_path) if model_service.checkpoint_path else None,
        device=str(model_service.device),
        timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )


@app.get("/ready", response_model=ReadyResponse, tags=["System"])
def readiness_check() -> ReadyResponse:
    """Indicates whether the backend is ready to serve requests."""
    if model_service is None:
        raise HTTPException(status_code=503, detail="Service uninitialized")
    if not model_service.model_loaded:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return ReadyResponse(ready=True, model_loaded=True)


@app.get("/metadata", response_model=MetadataResponse, tags=["System"])
def get_metadata() -> MetadataResponse:
    """Returns spatial grid, depth levels, channel definitions, and model architecture metadata."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")

    return MetadataResponse(
        in_channels=model_service.in_channels,
        model_arch=model_service.model_arch,
        model_loaded=model_service.model_loaded,
        checkpoint_id=model_service.checkpoint_id,
        training_years=model_service.training_years,
    )


@app.get("/profile/{date}", response_model=PredictProfileResponse, tags=["Inference"])
def get_profile(
    date: str = Path(..., description="Target date in YYYY-MM-DD format", example="2020-05-15"),
    lat: float = Query(..., ge=5.0, le=30.0, description="Latitude N (5.0 to 30.0)"),
    lon: float = Query(..., ge=45.0, le=105.0, description="Longitude E (45.0 to 105.0)"),
) -> PredictProfileResponse:
    """Extracts a 15-level vertical temperature profile for a date on disk and lat/lon coordinate."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    if not model_service.model_loaded:
        raise HTTPException(status_code=503, detail="Model not loaded")

    try:
        is_ocean, profile = model_service.predict_profile(date_str=date, lat=lat, lon=lon)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    return PredictProfileResponse(
        date=date,
        lat=lat,
        lon=lon,
        is_ocean=is_ocean,
        model_loaded=model_service.model_loaded,
        is_synthetic=not model_service.model_loaded,
        profile=profile,
    )


@app.get("/predict/{date}", response_model=PredictResponse, tags=["Inference"])
def predict_date(
    date: str = Path(..., description="Target date in YYYY-MM-DD format", example="2020-05-15"),
) -> PredictResponse:
    """Generates 3D temperature volume prediction from surface inputs stored on disk for a given date."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    if not model_service.model_loaded:
        raise HTTPException(status_code=503, detail="Model not loaded")

    try:
        pred_vol, time_ms = model_service.predict_date(date)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    # Convert NaN to None for JSON compliance
    data_list = [
        [
            [None if np.isnan(val) else float(val) for val in row]
            for row in depth_slice
        ]
        for depth_slice in pred_vol
    ]

    return PredictResponse(
        date=date,
        shape=[15, 101, 241],
        depths=[0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000],
        unit="°C",
        model_loaded=model_service.model_loaded,
        is_synthetic=not model_service.model_loaded,
        inference_time_ms=round(time_ms, 2),
        data=data_list,
    )


@app.get("/validate/{date}", response_model=ValidateResponse, tags=["Inference"])
def validate_date(
    date: str = Path(..., description="Target date in YYYY-MM-DD format", example="2020-05-15"),
    lat: float = Query(..., ge=5.0, le=30.0, description="Latitude N (5.0 to 30.0)"),
    lon: float = Query(..., ge=45.0, le=105.0, description="Longitude E (45.0 to 105.0)"),
) -> ValidateResponse:
    """Returns ground truth observation data for validation (e.g. from RG Argo Climatology)."""
    # Currently acting as a synthetic mock since the netcdf was removed in main
    import math
    profile = []
    depths = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000]
    
    # Generate some plausible synthetic temp profile
    sst = 28.0 + math.sin(lat) * 2.0
    for d in depths:
        temp = max(4.0, sst - (d / 1000.0) * 24.0) + (math.cos(lon) * 0.5)
        profile.append(DepthPointValue(depth_m=float(d), temp_c=round(temp, 2)))

    return ValidateResponse(
        date=date,
        lat=lat,
        lon=lon,
        is_synthetic=True,
        source="RG_ArgoClim_Synthetic",
        profile=profile,
    )



@app.post("/predict", response_model=PredictResponse, tags=["Inference"])
def predict_tensor(req: PredictTensorRequest) -> PredictResponse:
    """Generates 3D temperature volume prediction from an arbitrary uploaded surface tensor payload."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    if not model_service.model_loaded:
        raise HTTPException(status_code=503, detail="Model not loaded")

    try:
        x_surface = np.array(req.surface_data, dtype=np.float32)
        pred_vol, time_ms = model_service.predict(x_surface)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    data_list = [
        [
            [None if np.isnan(val) else float(val) for val in row]
            for row in depth_slice
        ]
        for depth_slice in pred_vol
    ]

    return PredictResponse(
        date=None,
        unit="°C",
        model_loaded=model_service.model_loaded,
        is_synthetic=not model_service.model_loaded,
        inference_time_ms=round(time_ms, 2),
        data=data_list,
    )
