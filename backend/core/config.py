import os
from pydantic import BaseSettings

class Settings(BaseSettings):
    # Base application settings
    APP_NAME: str = "Ocean Explorer 3D API"
    
    # Model specific settings
    MODEL_PATH: str = os.getenv("MODEL_PATH", "models/latest.pt")
    USE_GPU: bool = os.getenv("USE_GPU", "False").lower() == "true"

    class Config:
        env_file = ".env"

settings = Settings()
