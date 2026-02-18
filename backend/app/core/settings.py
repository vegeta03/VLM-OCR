from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "GLM-OCR Web API"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_debug: bool = False

    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        description="Comma-separated allowed origins for frontend access.",
    )

    # GLM-OCR and Ollama config.
    glmocr_config_path: str = "config/glmocr.local.yaml"
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "glm-ocr:q8_0"

    max_upload_bytes: int = 50 * 1024 * 1024
    temp_dir: str = ".tmp"

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def resolved_config_path(self) -> Path:
        return Path(self.glmocr_config_path).resolve()

    @property
    def resolved_temp_dir(self) -> Path:
        return Path(self.temp_dir).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
