from fastapi import APIRouter, HTTPException, Depends
from api.schemas.prediction import PredictionRequest, PredictionResponse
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

@predict_router.post("/predict", response_model=PredictionResponse)
async def predict_profile(
    request: PredictionRequest, 
    predictor: Predictor = Depends(get_predictor)
):
    """
    API endpoint for getting temperature predictions for a specific location and date.
    """
    logger.info(f"Received /predict request: {request}")
    try:
        response = predictor.predict(request)
        return response
    except Exception as e:
        logger.error(f"Prediction failed: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error during prediction")
