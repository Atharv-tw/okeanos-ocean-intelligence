from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import date

class PredictionRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90, description="Latitude of the location (-90 to 90)")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude of the location (-180 to 180)")
    date: date = Field(..., description="Date for prediction (ISO format YYYY-MM-DD)")
    dataset: Optional[str] = Field(None, pattern="^(ai|glorys|satellite)$", description="Optional dataset to use (ai, glorys, satellite)")

    class Config:
        schema_extra = {
            "example": {
                "latitude": 15.5,
                "longitude": 65.0,
                "date": "2024-01-15",
                "dataset": "ai"
            }
        }

class ProfileItem(BaseModel):
    depth: float = Field(..., description="Depth in meters")
    temperature: float = Field(..., description="Predicted temperature at depth")

class PredictionResponse(BaseModel):
    profile: List[ProfileItem] = Field(..., description="The predicted temperature profile")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional prediction metadata")

    class Config:
        schema_extra = {
            "example": {
                "profile": [
                    {"depth": 0.0, "temperature": 30.1},
                    {"depth": 5.0, "temperature": 29.8}
                ],
                "metadata": {
                    "status": "success",
                    "model_version": "mock-1.0"
                }
            }
        }
