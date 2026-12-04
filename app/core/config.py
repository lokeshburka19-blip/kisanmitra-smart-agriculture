from pathlib import Path
from typing import List, Optional
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "KisanMitra - Smart Agriculture Decision Support System"
    APP_VERSION: str = "2.0.0"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS
    CORS_ORIGINS: List[str] = ["*"]

    # Base Paths
    BASE_DIR: Path = Path(__file__).parent.parent.parent
    MODEL_DIR: Path = BASE_DIR / "models"
    CROP_MODEL_PATH: Path = MODEL_DIR / "crop_model.joblib"
    CROP_META_PATH: Path = MODEL_DIR / "crop_meta.json"
    CROP_DATA_PATH: Path = BASE_DIR / "data" / "Crop_recommendation.csv"

    # Agricultural data paths
    AGRI_DATA_DIR: Path = BASE_DIR / "data" / "agricultural"
    SEASON_DATA_PATH: Path = AGRI_DATA_DIR / "crop_seasons.json"
    FERTILIZER_DATA_PATH: Path = AGRI_DATA_DIR / "fertilizer_recommendations.json"
    DISEASE_DATA_PATH: Path = AGRI_DATA_DIR / "crop_diseases.json"
    IRRIGATION_DATA_PATH: Path = AGRI_DATA_DIR / "irrigation_recommendations.json"
    MARKET_DATA_PATH: Path = AGRI_DATA_DIR / "market_prices.csv"
    LOCATIONS_DATA_PATH: Path = AGRI_DATA_DIR / "indian_locations.json"
    MANDIS_CATALOG_PATH: Path = AGRI_DATA_DIR / "mandis_catalog.json"
    FERTILIZER_SHOPS_PATH: Path = AGRI_DATA_DIR / "fertilizer_shops.json"
    CROP_PROFILES_PATH: Path = AGRI_DATA_DIR / "crop_profiles.json"

    # MySQL Configuration (Required for historical prices, mandis, shops & history)
    DB_BACKEND: str = "mysql"  # "mysql" or "sqlite_fallback"
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str = ""
    MYSQL_DATABASE: str = "smart_agriculture"
    ALLOW_SQLITE_FALLBACK: bool = True
    SQLITE_FALLBACK_PATH: Path = BASE_DIR / "data" / "smart_agriculture_local.db"

    # External Live Market API (Disabled by default; enable ONLY if permitted & key provided)
    ENABLE_LIVE_MARKET_API: bool = False
    AGMARKNET_API_KEY: Optional[str] = None
    DATA_GOV_IN_API_KEY: Optional[str] = None

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()
