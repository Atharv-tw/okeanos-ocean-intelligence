from typing import List, Dict, Any
from utils.logger import setup_logger

logger = setup_logger(__name__)

class ModelService:
    def __init__(self):
        """
        Initializes the model service.
        Currently, this does NOT load any PyTorch models to keep it lightweight.
        The real model loading logic will go here later.
        """
        logger.info("Initializing ModelService (Mock mode)")
        self.is_loaded = True # Mocking that it's always ready

    def predict(self, latitude: float, longitude: float, date_str: str, dataset: str = None) -> List[Dict[str, float]]:
        """
        Performs the model inference.
        For now, this returns a deterministic mock prediction profile.
        Later, this function body will be replaced by:
            return self.loaded_model.predict(...)
        """
        logger.info(f"Generating mock prediction for lat={latitude}, lon={longitude}, date={date_str}")
        
        # Deterministic mock predictions based on a static list of depths
        mock_depths = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000]
        
        # Base temperature varying slightly by latitude for mock purposes
        base_temp = max(5.0, 30.0 - abs(latitude) * 0.5) 
        
        profile = []
        for d in mock_depths:
            # Simple mock thermocline decay logic
            temp = max(4.0, base_temp * (0.95 ** (d / 10.0)))
            profile.append({
                "depth": float(d),
                "temperature": round(temp, 2)
            })
            
        return profile
