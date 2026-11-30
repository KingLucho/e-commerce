from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = Field(validation_alias="DATABASE_URL")
    productos_api_url: str = Field(
        default="http://productos-api:8080", validation_alias="PRODUCTOS_API_URL"
    )
    jwt_secret: str = Field(validation_alias="JWT_SECRET", min_length=32)
    web_origins: str = Field(
        default="http://localhost:8080,http://127.0.0.1:8080",
        validation_alias="WEB_ORIGINS",
    )

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )
