
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "DealMind AI"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = ""
    database_runtime_url: str = Field(default="", repr=False)
    redis_url: str = ""

    jwt_secret_key: str = Field(default="", repr=False)
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    groq_api_key: str = Field(default="", repr=False)
    groq_model: str = ""

    hindsight_api_url: str = ""
    hindsight_api_key: str = Field(default="", repr=False)

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
