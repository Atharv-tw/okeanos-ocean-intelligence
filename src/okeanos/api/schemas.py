"""Pydantic schemas for request and response validation in the Okeanos API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from okeanos.api import __version__
from okeanos.grid import (
    DEPTHS,
    INPUT_VARS,
    LAT_MAX,
    LAT_MIN,
    LON_MAX,
    LON_MIN,
    N_DEPTH,
    N_LAT,
    N_LON,
    RESOLUTION,
    SPLITS,
)


class HealthResponse(BaseModel):
    """Health check payload."""
    status: str = Field("healthy", description="Service health state")
    version: str = Field(__version__, description="API version")
    model_loaded: bool = Field(..., description="Whether a trained checkpoint is loaded")
    checkpoint_path: str | None = Field(None, description="Loaded checkpoint file path")
    device: str = Field(..., description="Compute device (cpu or cuda)")
    timestamp: str = Field(..., description="ISO 8601 UTC timestamp")

class ReadyResponse(BaseModel):
    """Readiness check payload."""
    ready: bool = Field(..., description="Whether the service is ready to serve requests")
    model_loaded: bool = Field(..., description="Whether the real model is loaded")


class MetadataResponse(BaseModel):
    """Grid and model metadata payload."""
    stage: str = Field("B", description="Training stage of the model")
    domain: dict[str, Any] = Field(
        default_factory=lambda: {
            "lat_min": LAT_MIN,
            "lat_max": LAT_MAX,
            "lon_min": LON_MIN,
            "lon_max": LON_MAX,
            "resolution": RESOLUTION,
        },
        description="Spatial extent and resolution of the grid",
    )
    grid_shape: list[int] = Field(
        default_factory=lambda: [N_LAT, N_LON],
        description="Grid dimensions [n_lat, n_lon]",
    )
    depths: list[float] = Field(
        default_factory=lambda: DEPTHS.tolist(),
        description="The 15 target depth levels in meters",
    )
    input_vars: list[str] = Field(
        default_factory=lambda: list(INPUT_VARS),
        description="Surface input channels in exact model tensor order",
    )
    in_channels: int = Field(..., description="Number of input surface channels (5 for Stage A, 7 for Stage B)")
    splits: dict[str, Any] = Field(
        default_factory=lambda: {k: list(v) for k, v in SPLITS.items()},
        description="Train/Val/Test temporal split boundaries",
    )
    model_arch: str = Field(..., description="Model architecture name")
    model_loaded: bool = Field(..., description="Whether a trained checkpoint is loaded")
    stage: str | None = Field(None, description="Experiment stage; only Stage B uses satellite inputs")
    checkpoint_id: str | None = Field(None, description="Loaded checkpoint identifier or filename")
    checkpoint_fingerprint: str | None = Field(None, description="SHA-256 fingerprint of the checkpoint")
    training_years: list[int] = Field(default_factory=list, description="Years used for model training")


class PredictTensorRequest(BaseModel):
    """Request body for raw 5-channel or 7-channel surface tensor input."""
    surface_data: list[list[list[float]]] = Field(
        ...,
        description="Surface channels nested as [channel][lat][lon]",
        json_schema_extra={"examples": [[[0.0] * N_LON] * N_LAT] * 5},
    )


class DepthPointValue(BaseModel):
    """Temperature value at a specific depth level for a point."""
    depth_m: float = Field(..., description="Depth in meters")
    temp_c: float | None = Field(None, description="Predicted temperature in °C (null over land)")


class PredictProfileResponse(BaseModel):
    """Vertical temperature profile response for a date and lat/lon point."""
    date: str = Field(..., description="Date of the profile (YYYY-MM-DD)")
    lat: float
    lon: float
    is_ocean: bool = Field(..., description="True if cell is ocean, False if land")
    model_loaded: bool = Field(..., description="True if real trained model was used, False if fallback")
    is_synthetic: bool = Field(..., description="True if output is from an untrained practice model")
    profile: list[DepthPointValue] = Field(..., description="15-level vertical temperature profile")


class ValidateResponse(BaseModel):
    """Validation response providing ground truth data (e.g. Argo Climatology)."""
    date: str = Field(..., description="Date of the profile (YYYY-MM-DD)")
    lat: float
    lon: float
    is_synthetic: bool = Field(..., description="True if the validation data was generated instead of read from disk")
    source: str = Field(..., description="Source of the validation data (e.g. RG_ArgoClim)")
    profile: list[DepthPointValue] = Field(..., description="15-level vertical temperature validation profile")


class PredictResponse(BaseModel):
    """Full 3D temperature prediction volume response."""
    date: str | None = Field(None, description="Target date (YYYY-MM-DD) if loaded from disk")
    shape: list[int] = Field(
        default_factory=lambda: [N_DEPTH, N_LAT, N_LON],
        description="Volume shape [n_depth, n_lat, n_lon]",
    )
    depths: list[float] = Field(
        default_factory=lambda: DEPTHS.tolist(),
        description="The 15 target depth levels in meters",
    )
    unit: str = Field("°C", description="Temperature unit")
    model_loaded: bool = Field(..., description="True if real trained model was used, False if fallback")
    is_synthetic: bool = Field(..., description="True if output is from an untrained practice model")
    inference_time_ms: float = Field(..., description="Inference execution time in milliseconds")
    data: list[list[list[float | None]]] = Field(
        ...,
        description="3D temperature field nested as [depth][lat][lon] (null over land)",
    )


class PredictSliceResponse(BaseModel):
    """One reconstructed temperature layer for efficient map rendering."""

    date: str = Field(..., description="Target date (YYYY-MM-DD)")
    depth_m: float = Field(..., description="Requested standard depth in metres")
    shape: list[int] = Field(
        default_factory=lambda: [N_LAT, N_LON],
        description="Slice shape [n_lat, n_lon]",
    )
    unit: str = Field("°C", description="Temperature unit")
    model_loaded: bool = Field(..., description="True only when a trained checkpoint produced the field")
    stage: str | None = Field(None, description="Experiment stage that produced this field")
    is_synthetic: bool = Field(..., description="True when an untrained fallback produced the field")
    inference_time_ms: float = Field(..., description="Inference execution time in milliseconds")
    data: list[list[float | None]] = Field(
        ...,
        description="Temperature field nested as [lat][lon], null over land or below the seabed",
    )
