import os
from pydantic import BaseSettings

class Settings(BaseSettings):
    # Base application settings
    APP_NAME: str = os.getenv("APP_NAME", "OceanEmbed Backend")
    API_VERSION: str = os.getenv("API_VERSION", "1.0.0")
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", 8000))
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    
    # Model specific settings
    MODEL_PATH: str = os.getenv("MODEL_PATH", "models/latest.pt")
    USE_GPU: bool = os.getenv("USE_GPU", "False").lower() == "true"

    class Config:
        env_file = ".env"

settings = Settings()
