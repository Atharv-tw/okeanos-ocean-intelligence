"""Pydantic schemas for request and response validation in the Okeanos API."""

from __future__ import annotations

from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator

from okeanos.grid import DEPTHS, INPUT_VARS, LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, N_DEPTH, N_LAT, N_LON, RESOLUTION, SPLITS


class HealthResponse(BaseModel):
    """Health check payload."""
    status: str = Field("healthy", description="Service health state")
    version: str = Field(..., description="API version")
    model_loaded: bool = Field(..., description="Whether a trained checkpoint is loaded")
    checkpoint_path: Optional[str] = Field(None, description="Loaded checkpoint file path")
    device: str = Field(..., description="Compute device (cpu or cuda)")
    timestamp: str = Field(..., description="ISO 8601 UTC timestamp")


class MetadataResponse(BaseModel):
    """Grid and model metadata payload."""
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
    grid_shape: List[int] = Field(
        default_factory=lambda: [N_LAT, N_LON],
        description="Grid dimensions [n_lat, n_lon]",
    )
    depths: List[float] = Field(
        default_factory=lambda: DEPTHS.tolist(),
        description="The 15 target depth levels in meters",
    )
    input_vars: List[str] = Field(
        default_factory=lambda: list(INPUT_VARS),
        description="Surface input channels in exact model tensor order",
    )
    splits: dict[str, Any] = Field(
        default_factory=lambda: {k: list(v) for k, v in SPLITS.items()},
        description="Train/Val/Test temporal split boundaries",
    )
    model_arch: str = Field(..., description="Model architecture name")


class PredictDateRequest(BaseModel):
    """Request prediction for a specific date on disk."""
    date: str = Field(..., description="Target date in YYYY-MM-DD format", example="2020-05-15")


class PredictPointRequest(BaseModel):
    """Request vertical temperature profile at a specific lat/lon point."""
    lat: float = Field(..., description="Latitude in degrees North (5.0 to 30.0)")
    lon: float = Field(..., description="Longitude in degrees East (45.0 to 105.0)")
    date: Optional[str] = Field(None, description="Optional target date YYYY-MM-DD")

    @field_validator("lat")
    @classmethod
    def check_lat(cls, v: float) -> float:
        if not (LAT_MIN <= v <= LAT_MAX):
            raise ValueError(f"lat {v} outside domain [{LAT_MIN}, {LAT_MAX}]")
        return v

    @field_validator("lon")
    @classmethod
    def check_lon(cls, v: float) -> float:
        if not (LON_MIN <= v <= LON_MAX):
            raise ValueError(f"lon {v} outside domain [{LON_MIN}, {LON_MAX}]")
        return v


class DepthPointValue(BaseModel):
    """Temperature value at a specific depth level for a point."""
    depth_m: float = Field(..., description="Depth in meters")
    temp_c: Optional[float] = Field(None, description="Predicted temperature in °C (null over land)")


class PredictPointResponse(BaseModel):
    """Vertical temperature profile response for a lat/lon point."""
    lat: float
    lon: float
    date: Optional[str] = None
    is_ocean: bool = Field(..., description="True if cell is ocean, False if land")
    profile: List[DepthPointValue] = Field(..., description="15-level vertical temperature profile")


class PredictResponse(BaseModel):
    """Full 3D temperature prediction volume response."""
    shape: List[int] = Field(
        default_factory=lambda: [N_DEPTH, N_LAT, N_LON],
        description="Volume shape [n_depth, n_lat, n_lon]",
    )
    depths: List[float] = Field(
        default_factory=lambda: DEPTHS.tolist(),
        description="The 15 target depth levels in meters",
    )
    date: Optional[str] = None
    unit: str = Field("°C", description="Temperature unit")
    inference_time_ms: float = Field(..., description="Inference execution time in milliseconds")
    data: List[List[List[Optional[float]]]] = Field(
        ...,
        description="3D temperature field nested as [depth][lat][lon] (null over land)",
    )
