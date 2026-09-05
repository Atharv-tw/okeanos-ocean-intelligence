from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import date

class PredictionRequest(BaseModel):
    latitude: float = Field(..., description="Latitude of the location")
    longitude: float = Field(..., description="Longitude of the location")
    date: date = Field(..., description="Date for prediction")
    dataset: Optional[str] = Field(None, description="Optional dataset to use (e.g., ai, glorys)")

class ProfileItem(BaseModel):
    depth: float = Field(..., description="Depth in meters")
    temperature: float = Field(..., description="Predicted temperature at depth")

class PredictionResponse(BaseModel):
    profile: List[ProfileItem] = Field(..., description="The predicted temperature profile")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional prediction metadata")
