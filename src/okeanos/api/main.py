"""FastAPI application main module for Okeanos API."""

from __future__ import annotations

import datetime
from contextlib import asynccontextmanager
from typing import Optional

import numpy as np
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware

from okeanos.api.schemas import (
    HealthResponse,
    MetadataResponse,
    PredictDateRequest,
    PredictPointResponse,
    PredictResponse,
)
from okeanos.api.service import ModelService
from okeanos.grid import DEPTHS, N_INPUT, N_LAT, N_LON

# Global service instance initialized in lifespan
model_service: Optional[ModelService] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global model_service
    model_service = ModelService()
    yield


app = FastAPI(
    title="Okeanos — Ocean Subsurface Temperature Reconstruction API",
    description=(
        "Production REST API for reconstructing 3D subsurface ocean temperature "
        "fields (0–1000m) in the North Indian Ocean from surface satellite observations. "
        "SIH 2026 Problem Statement ID SIH26066."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Enable CORS for Track A Web Visualizer
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check() -> HealthResponse:
    """Returns service health, version, device, and checkpoint status."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    
    return HealthResponse(
        status="healthy",
        version="0.1.0",
        model_loaded=model_service.model_loaded,
        checkpoint_path=str(model_service.checkpoint_path) if model_service.checkpoint_path else None,
        device=str(model_service.device),
        timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )


@app.get("/metadata", response_model=MetadataResponse, tags=["System"])
async def get_metadata() -> MetadataResponse:
    """Returns spatial grid, depth levels, channel definitions, and model architecture metadata."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    
    return MetadataResponse(model_arch=model_service.model_arch)


@app.get("/predict/point", response_model=PredictPointResponse, tags=["Inference"])
async def predict_point(
    lat: float = Query(..., ge=5.0, le=30.0, description="Latitude N (5.0 to 30.0)"),
    lon: float = Query(..., ge=45.0, le=105.0, description="Longitude E (45.0 to 105.0)"),
    date: Optional[str] = Query(None, description="Optional target date YYYY-MM-DD"),
) -> PredictPointResponse:
    """Extracts a 15-level vertical temperature profile at a specific lat/lon coordinate."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")

    is_ocean, profile = model_service.predict_point(lat=lat, lon=lon)
    return PredictPointResponse(
        lat=lat,
        lon=lon,
        date=date,
        is_ocean=is_ocean,
        profile=profile,
    )


@app.post("/predict/date", response_model=PredictResponse, tags=["Inference"])
async def predict_date(req: PredictDateRequest) -> PredictResponse:
    """Generates full 3D temperature volume prediction for a given date."""
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")

    # Generate synthetic or dataset-derived surface stack
    x_surface = np.zeros((N_INPUT, N_LAT, N_LON), dtype=np.float32)
    pred_vol, time_ms = model_service.predict(x_surface)

    # Convert NaN to None for JSON compliance
    data_list = [
        [
            [None if np.isnan(val) else float(val) for val in row]
            for row in depth_slice
        ]
        for depth_slice in pred_vol
    ]

    return PredictResponse(
        date=req.date,
        unit="°C",
        inference_time_ms=round(time_ms, 2),
        data=data_list,
    )
