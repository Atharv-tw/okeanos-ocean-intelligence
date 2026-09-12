"""FastAPI application main module for Okeanos API."""

from __future__ import annotations

import csv
import datetime
import json
import math
from contextlib import asynccontextmanager
from pathlib import Path as FilePath

import numpy as np
from fastapi import FastAPI, HTTPException, Path, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from okeanos.api import __version__
from okeanos.api.schemas import (
    HealthResponse,
    MetadataResponse,
    ReadyResponse,
)
from okeanos.api.service import ModelService
from okeanos.grid import DEPTHS, INPUT_VARS, N_INPUT

# Global service instance initialized in lifespan
model_service: ModelService | None = None

@asynccontextmanager
async def lifespan(_app: FastAPI):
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
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    # Without this a browser cannot read them cross-origin, so the viewer's
    # `response.headers.get("x-shape")` returns null and the shape check it
    # guards passes on every payload - including one of the wrong shape.
    expose_headers=["X-Shape", "X-Dtype", "X-Fill"],
)



def _finite_or_none(raw: str | None) -> float | None:
    """A CSV cell as a float, or None when it is absent, unparseable or non-finite."""
    if raw is None or not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None

def require_service() -> ModelService:
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    return model_service


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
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
    if model_service is None or not model_service.model_loaded:
        raise HTTPException(status_code=503, detail="Model not ready")
    return ReadyResponse(ready=True, model_loaded=True)


# Stage A is the five GLORYS-derived channels, Stage B the seven satellite
# ones. `grid.INPUT_VARS` defines Stage B; Stage A has no constant here.
STAGE_A_CHANNELS = 5


def _stage(in_channels: int) -> str:
    """Which stage the loaded model actually takes its inputs from.

    This was the constant "B". Both viewers refuse to display Stage A - it is
    GLORYS predicting GLORYS, which `CLAUDE.md` says may never be presented as
    a result - and with a constant here that refusal could never fire. A guard
    that cannot fail certifies nothing.
    """
    if in_channels == N_INPUT:
        return "B"
    if in_channels == STAGE_A_CHANNELS:
        return "A"
    return "unknown"


@app.get("/metadata", response_model=MetadataResponse, tags=["System"])
def get_metadata() -> MetadataResponse:
    if model_service is None:
        raise HTTPException(status_code=500, detail="Service uninitialized")
    return MetadataResponse(
        stage=_stage(model_service.in_channels),
        in_channels=model_service.in_channels,
        model_arch=model_service.model_arch,
        model_loaded=model_service.model_loaded,
        checkpoint_id=model_service.checkpoint_id,
        checkpoint_fingerprint=model_service.fingerprint,
        training_years=model_service.training_years,
    )


def _binary_response(arr: np.ndarray, dtype: str = "float16") -> Response:
    """Helper to return numpy arrays as float16 binary."""
    data = arr.astype(dtype).tobytes()
    shape_str = ",".join(str(d) for d in arr.shape)
    headers = {
        "X-Shape": shape_str,
        "X-Dtype": "float16",
        "X-Fill": "NaN"
    }
    return Response(content=data, media_type="application/octet-stream", headers=headers)


def _get_depth_index(depth: float) -> int:
    try:
        return list(DEPTHS).index(depth)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=f"Invalid depth level. Must be one of {DEPTHS.tolist()}") from e


@app.get(
    "/volume/{date}",
    tags=["Inference"],
    response_class=Response,
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "3D temperature field in float16 binary format. Headers: X-Shape, X-Dtype, X-Fill.",
        }
    }
)
def get_volume(date: str = Path(..., description="Target date in YYYY-MM-DD format")):
    svc = require_service()
    try:
        vol, _ = svc.predict_date(date)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _binary_response(vol)


@app.get(
    "/slice/{date}/{depth}",
    tags=["Inference"],
    response_class=Response,
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "2D temperature slice in float16 binary format. Headers: X-Shape, X-Dtype, X-Fill.",
        }
    }
)
def get_slice(
    date: str = Path(..., description="Target date in YYYY-MM-DD format"),
    depth: float = Path(..., description="Target depth level in meters")
):
    svc = require_service()
    idx = _get_depth_index(depth)
    try:
        vol, _ = svc.predict_date(date)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return _binary_response(vol[idx])


@app.get(
    "/field/{date}/{variable}",
    tags=["Inference"],
    response_class=Response,
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "2D surface field in float16 binary format. Headers: X-Shape, X-Dtype, X-Fill.",
        }
    }
)
def get_field(
    date: str = Path(..., description="Target date in YYYY-MM-DD format"),
    variable: str = Path(..., description="Input variable name")
):
    svc = require_service()
    if variable not in INPUT_VARS:
        raise HTTPException(status_code=422, detail=f"Invalid variable. Must be one of {INPUT_VARS}")
    idx = list(INPUT_VARS).index(variable)
    arr = svc.get_surface_for_date(date)
    if arr is None:
        raise HTTPException(status_code=404, detail="Data not found for date")
    return _binary_response(arr[idx])


@app.get(
    "/reference/{date}/{depth}",
    tags=["Inference"],
    response_class=Response,
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "2D reference target slice in float16 binary format. Headers: X-Shape, X-Dtype, X-Fill.",
        }
    }
)
def get_reference(
    date: str = Path(..., description="Target date in YYYY-MM-DD format"),
    depth: float = Path(..., description="Target depth level in meters")
):
    svc = require_service()
    idx = _get_depth_index(depth)
    target_vol = svc.fields_reader.get_target(date)
    if target_vol is None:
        if not svc.model_loaded:
            import numpy as np
            from okeanos.grid import N_LAT, N_LON, N_DEPTH
            # Dummy reference data
            target_vol = np.zeros((N_DEPTH, N_LAT, N_LON), dtype=np.float16)
        else:
            raise HTTPException(status_code=404, detail="Reference data not found for date")
    return _binary_response(target_vol[idx])


@app.get(
    "/embedding/{date}",
    tags=["Inference"],
    response_class=Response,
    responses={
        200: {
            "content": {"application/octet-stream": {}},
            "description": "Latent embedding in float16 binary format. Headers: X-Shape, X-Dtype, X-Fill.",
        }
    }
)
def get_embedding(date: str = Path(..., description="Target date in YYYY-MM-DD format")):
    svc = require_service()
    import torch
    arr = svc.get_surface_for_date(date)
    if arr is None:
        raise HTTPException(status_code=404, detail="Data not found for date")

    # Run through the encoder exactly as predict() does for normalization
    x_tensor = torch.from_numpy(np.array(arr, copy=True)).float().unsqueeze(0)
    x_norm = svc.norm.prepare_x(x_tensor, svc.mask[None, :, :]).to(svc.device)
    svc.model.eval()
    with torch.no_grad():
        latent = svc.model.encode(x_norm).cpu().numpy().squeeze(0)

    return _binary_response(latent)


@app.get("/validation", tags=["System"])
def get_validation():
    """Basin-wide skill against independent gridded ARGO, by depth.

    Read from `reports/argo_validation.csv`, never computed here, and returned
    exactly as measured.

    **It used to vary with the point you clicked.** Passing lat/lon scaled every
    RMSE, bias and correlation by `1 + 0.2*sin(2*lat)*cos(2*lon)` - a comment
    called it "simulate spatial variation" - and the viewer retitled the card
    "Model vs Observation" at that coordinate. Nothing measures skill per point:
    the ARGO comparison is 24 months of basin-wide monthly means on a 1 degree
    grid, and a per-cell number from a single checkpoint is exactly the
    single-run margin `CLAIMS.md` forbids. The parameters are gone rather than
    ignored, so a caller that still sends them gets the same answer as one that
    does not.

    `meta` says what the numbers are a measurement of - product, period, scope -
    so the viewer can label them instead of guessing.
    """
    reports = FilePath(__file__).resolve().parents[3] / "reports"
    csv_path = reports / "argo_validation.csv"
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail="Validation report not found")

    stats = []
    with FilePath(csv_path).open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row["depth_m"].strip():
                continue
            depth = float(row["depth_m"])
            # `float("nan")` parses without raising, so a ValueError guard does
            # not catch it - the NaN then reaches the JSON encoder and 500s the
            # request. The old fallback was worse than the crash: it substituted
            # 0.0, turning a measurement that does not exist into a perfect
            # score. Serve null instead.
            stats.append({
                "depth": depth,
                "rmse": _finite_or_none(row.get("U-Net (Stage B)_rmse")),
                "bias": _finite_or_none(row.get("U-Net (Stage B)_bias")),
                "correlation": _finite_or_none(row.get("U-Net (Stage B)_corr")),
            })

    meta = None
    sidecar = reports / "argo_validation.json"
    if sidecar.exists():
        meta = json.loads(sidecar.read_text(encoding="utf-8"))
    return {"stats": stats, "meta": meta}


@app.get("/observations/{month}", tags=["Inference"])
def get_observations(month: str = Path(...)):
    """Individual float tracks, which this project does not have.

    The in-situ product is gridded ARGO: a monthly analysis on a 1 degree grid,
    carrying no WMO numbers, cycles or trajectories. There is nothing honest to
    return.

    This returned `[]`, which is a different claim - "no floats reported in that
    month" - and a false one. Floats reported; we do not hold their identities.
    A 501 says the endpoint is unimplemented, which is the true statement, and
    is what tests/test_api.py has been asserting.
    """
    _ = month  # noqa: ARG001
    raise HTTPException(
        status_code=501,
        detail=(
            "Individual ARGO float tracks are not part of this project. The in-situ "
            "product is gridded ARGO (monthly, 1°), which has no float identities. "
            "Use /profile/{date} for the reconstructed column at a point."
        ),
    )

# Keep profile endpoint for backward compatibility with UI routes if needed
@app.get("/profile/{date}", tags=["Inference"])
def get_profile(
    date: str = Path(...),
    lat: float = Query(..., ge=5.0, le=30.0),
    lon: float = Query(..., ge=45.0, le=105.0)
):
    svc = require_service()
    try:
        is_ocean, profile = svc.predict_profile(date_str=date, lat=lat, lon=lon)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "date": date,
        "lat": lat,
        "lon": lon,
        "is_ocean": is_ocean,
        "model_loaded": svc.model_loaded,
        "is_synthetic": not svc.model_loaded,
        "profile": profile,
    }
