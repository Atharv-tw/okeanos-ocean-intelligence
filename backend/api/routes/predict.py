from fastapi import APIRouter, HTTPException, Depends
from api.schemas.prediction import PredictionRequest, PredictionResponse
from api.schemas.common import SuccessResponse
from services.predictor import Predictor
from services.model_service import ModelService
from utils.logger import setup_logger

logger = setup_logger(__name__)

predict_router = APIRouter()

# Dependency injection for services
def get_model_service() -> ModelService:
    # In a real app, this might be a singleton loaded on app startup
    return ModelService()

def get_predictor(model_service: ModelService = Depends(get_model_service)) -> Predictor:
    return Predictor(model_service)

@predict_router.post("/predict", response_model=SuccessResponse[PredictionResponse], summary="Predict Temperature Profile", response_description="Standardized prediction response with temperature profile and metadata")
async def predict_profile(
    request: PredictionRequest, 
    predictor: Predictor = Depends(get_predictor)
):
    """
    API endpoint for predicting temperature profiles for a specific location and date.
    Returns a normalized profile mapping depths to predicted temperatures.
    """
    logger.info(f"Received /predict request: {request}")
    try:
        response = predictor.predict(request)
        return SuccessResponse(data=response)
    except Exception as e:
        logger.error(f"Prediction failed: {str(e)}")
        raise e  # Will be caught by global exception handler
