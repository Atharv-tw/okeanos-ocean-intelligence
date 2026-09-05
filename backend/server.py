from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import math
import logging
from pathlib import Path
from typing import List
from datetime import datetime, timezone, timedelta
from api.routes.predict import predict_router
from api.routes.health import health_router
from api.middleware import LoggingMiddleware
from fastapi.responses import JSONResponse
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI(title="Ocean Explorer 3D API")
api_router = APIRouter(prefix="/api")

# ---------------------------------------------------------------------------
# Static scientific configuration (North Indian Ocean PoC)
# ---------------------------------------------------------------------------
DEPTH_LAYERS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000]

REGION = {"latMin": 5, "latMax": 30, "lonMin": 45, "lonMax": 105}

DATASETS = [
    {"key": "ai", "label": "AI Reconstruction", "desc": "Subsurface field reconstructed from surface embeddings"},
    {"key": "glorys", "label": "GLORYS Reference", "desc": "Physical reanalysis reference product"},
    {"key": "satellite", "label": "Satellite Input", "desc": "Surface-only satellite observations"},
]

VARIABLES = [
    {"key": "sst", "label": "SST", "long": "Sea Surface Temperature", "unit": "°C", "min": 15, "max": 32, "ramp": "turbo"},
    {"key": "sss", "label": "SSS", "long": "Sea Surface Salinity", "unit": "PSU", "min": 32, "max": 37, "ramp": "haline"},
    {"key": "ssh", "label": "SSH/SLA", "long": "Sea Surface Height Anomaly", "unit": "cm", "min": -20, "max": 20, "ramp": "viridis"},
    {"key": "ucur", "label": "U/V Current", "long": "Surface Current Velocity", "unit": "m/s", "min": 0, "max": 1.5, "ramp": "turbo"},
    {"key": "uwind", "label": "U/V Wind", "long": "Surface Wind Speed", "unit": "m/s", "min": 0, "max": 15, "ramp": "viridis"},
]

ZONES = [
    {"key": "epipelagic", "label": "Epipelagic", "range": "0–200 m", "min": 0, "max": 200},
    {"key": "mesopelagic", "label": "Mesopelagic", "range": "200–1000 m", "min": 200, "max": 1000},
    {"key": "bathypelagic", "label": "Bathypelagic", "range": ">1000 m", "min": 1000, "max": 4000},
]

OBSERVATION_DATES = [
    "2024-01-15", "2024-02-15", "2024-03-15", "2024-04-15",
    "2024-05-15", "2024-06-15",
]

# Deterministic pseudo-random helpers -------------------------------------------------

def _hash01(seed: float) -> float:
    x = math.sin(seed * 12.9898) * 43758.5453
    return x - math.floor(x)


def temp_profile(depth: float, sst: float, thermocline: float, offset: float = 0.0) -> float:
    """Realistic temperature-vs-depth curve for the North Indian Ocean."""
    deep = 3.8
    mixed = min(depth, 30.0) / 30.0
    ml = sst - 0.4 * mixed
    decay = math.exp(-((max(depth - 30.0, 0.0) / thermocline) ** 1.15))
    val = deep + (ml - deep) * decay + offset
    return round(max(deep, val), 2)


def build_floats():
    floats = []
    # Named clusters across Arabian Sea + Bay of Bengal
    seeds = [
        ("Arabian Sea", 12, 62), ("Arabian Sea", 18, 66), ("Arabian Sea", 15, 58),
        ("Arabian Sea", 20, 63), ("Arabian Sea", 10, 65), ("Arabian Sea", 22, 60),
        ("Arabian Sea", 8, 68), ("Arabian Sea", 16, 55), ("Arabian Sea", 24, 65),
        ("Arabian Sea", 13, 70), ("Arabian Sea", 19, 59), ("Arabian Sea", 11, 72),
        ("Bay of Bengal", 14, 88), ("Bay of Bengal", 18, 90), ("Bay of Bengal", 10, 85),
        ("Bay of Bengal", 20, 87), ("Bay of Bengal", 8, 92), ("Bay of Bengal", 16, 94),
        ("Bay of Bengal", 12, 84), ("Bay of Bengal", 22, 89), ("Bay of Bengal", 15, 96),
        ("Bay of Bengal", 9, 82), ("Bay of Bengal", 25, 90), ("Bay of Bengal", 7, 95),
        ("Equatorial Belt", 6, 78),
    ]
    for i, (sea, blat, blon) in enumerate(seeds):
        s = i + 1
        lat = round(blat + (_hash01(s * 1.3) - 0.5) * 3, 3)
        lon = round(blon + (_hash01(s * 2.7) - 0.5) * 3, 3)
        base_sst = 30.5 if sea == "Bay of Bengal" else 29.2
        sst = round(base_sst + (_hash01(s * 3.1) - 0.5) * 2.4, 2)
        thermocline = 90 + _hash01(s * 4.2) * 70  # 90-160m
        deepest = [500, 700, 1000, 2000][int(_hash01(s * 5.5) * 4) % 4]
        fid = 5900000 + s * 137

        profile = []
        metrics = []
        for d in DEPTH_LAYERS:
            argo = temp_profile(d, sst, thermocline, 0.0)
            ai = temp_profile(d, sst, thermocline, (_hash01(s + d * 0.01) - 0.5) * 0.35)
            glorys = temp_profile(d, sst, thermocline, (_hash01(s + d * 0.02) - 0.5) * 0.9)
            profile.append({"depth": d, "argo": argo, "ai": ai, "glorys": glorys})
            rmse = round(abs(ai - argo) + 0.05 + _hash01(s + d) * 0.25, 3)
            corr = round(0.995 - _hash01(s + d * 0.5) * 0.06 - d / 40000, 3)
            bias = round(ai - argo, 3)
            metrics.append({"depth": d, "rmse": rmse, "correlation": corr, "bias": bias})

        overall_rmse = round(sum(m["rmse"] for m in metrics) / len(metrics), 3)
        overall_corr = round(sum(m["correlation"] for m in metrics) / len(metrics), 3)

        floats.append({
            "id": str(fid),
            "name": f"ARGO {fid}",
            "sea": sea,
            "lat": lat,
            "lon": lon,
            "sst": sst,
            "thermocline": round(thermocline, 1),
            "deepestProfile": deepest,
            "status": "Active" if _hash01(s * 6.1) > 0.15 else "Delayed",
            "lastTransmission": (datetime(2024, 6, 15) - timedelta(days=int(_hash01(s * 7) * 10))).strftime("%Y-%m-%d"),
            "cycle": 40 + int(_hash01(s * 8) * 180),
            "overallRmse": overall_rmse,
            "overallCorr": overall_corr,
            "profile": profile,
            "metrics": metrics,
        })
    return floats


async def seed():
    count = await db.floats.count_documents({})
    if count == 0:
        await db.floats.insert_many(build_floats())
        logger.info("Seeded %d ARGO floats", len(DEPTH_LAYERS) and 25)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@api_router.get("/")
async def root():
    return {"message": "Ocean Explorer 3D API", "region": REGION}


@api_router.get("/config")
async def get_config():
    return {
        "region": REGION,
        "depthLayers": DEPTH_LAYERS,
        "datasets": DATASETS,
        "variables": VARIABLES,
        "zones": ZONES,
        "observationDates": OBSERVATION_DATES,
    }


@api_router.get("/floats")
async def get_floats():
    docs = await db.floats.find({}, {"_id": 0, "profile": 0, "metrics": 0}).to_list(200)
    return docs


@api_router.get("/floats/{float_id}")
async def get_float(float_id: str):
    doc = await db.floats.find_one({"id": float_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Float not found")
    return doc

api_router.include_router(predict_router)

app.include_router(health_router)
app.include_router(api_router)

app.add_middleware(LoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    if request.url.path.startswith(("/api/predict", "/health", "/ready")):
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": exc.errors()
                }
            }
        )
    return await request_validation_exception_handler(request, exc)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    if request.url.path.startswith(("/api/predict", "/health", "/ready")):
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred."
                }
            }
        )
    # Re-raise to let FastAPI's default 500 handler catch it for legacy endpoints
    raise exc

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def _startup():
    await seed()


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
