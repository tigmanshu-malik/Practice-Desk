from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "practice-desk-api"
    api_v1_prefix: str = "/api/v1"
    secret_key: str
    database_url: str
    redis_url: str
    max_upload_bytes: int = Field(50 * 1024 * 1024, gt=0)
    max_request_bytes: int = Field(64 * 1024 * 1024, gt=0)
    max_batch_files: int = Field(10, gt=0)
    max_document_pages: int = Field(300, gt=0)
    max_image_side: int = Field(16000, gt=0)
    max_image_pixels: int = Field(40_000_000, gt=0)
    max_workspace_documents: int = Field(1000, gt=0)
    max_manual_retries: int = Field(3, ge=0)
    # AI providers. "auto" uses Gemini when a key is configured, otherwise the offline provider.
    ai_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = Field(768, gt=0)
    ai_timeout_seconds: float = Field(60, gt=0)
    vision_ocr_confidence_threshold: float = Field(100, ge=0, le=100)
    retrieval_top_k: int = Field(8, gt=0, le=50)
    cache_ttl_seconds: int = Field(300, gt=0)

    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[3] / ".env",
                                      case_sensitive=False, extra="ignore")

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        if len(value) < 32 or value.startswith("replace-with-"):
            raise ValueError("Generate a private SECRET_KEY of at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()

