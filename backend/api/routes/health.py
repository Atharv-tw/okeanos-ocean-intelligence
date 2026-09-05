import time
from datetime import datetime, timezone
from fastapi import APIRouter
from api.schemas.common import SuccessResponse
from core.config import settings

health_router = APIRouter()

# Track when the app started
START_TIME = time.time()

@health_router.get("/health", response_model=SuccessResponse[dict])
async def health_check():
    """
    Returns the general health status and uptime of the service.
    """
    uptime_seconds = int(time.time() - START_TIME)
    
    data = {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.API_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "uptime": f"{uptime_seconds}s"
    }
    
    return SuccessResponse(data=data)

@health_router.get("/ready", response_model=SuccessResponse[dict])
async def readiness_check():
    """
    Indicates whether the backend is ready to serve requests.
    """
    # For now, it's always ready. When ML is integrated, model_loaded will reflect actual state.
    data = {
        "ready": True,
        "model_loaded": False
    }
    
    return SuccessResponse(data=data)
