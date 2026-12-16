from functools import lru_cache
import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def __init__(self, **values):
        super().__init__(**values)
        if self.elevenlabs_api_key and "ELEVENLABS_API_KEY" not in os.environ:
            os.environ["ELEVENLABS_API_KEY"] = self.elevenlabs_api_key

    erpnext_base_url: str = ""
    erpnext_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("API_KEY", "ERPNEXT_API_KEY"),
    )
    erpnext_api_secret: str = Field(
        default="",
        validation_alias=AliasChoices("API_SECRET", "ERPNEXT_API_SECRET"),
    )
    erpnext_use_service_account: bool = True
    erpnext_session_encryption_key: str = ""
    mmos_base_url: str = "https://m-mines.in"
    mmos_issuer: str = "https://m-mines.in"
    mmos_service_slug: str = "erp-assistant"
    mmos_service_key: str = ""
    streamlit_app_url: str = "http://localhost:8501"
    authority_mapping: dict[str, int] = {
        "IT": 1,
        "CEO": 1,
        "CTO": 1,
        "Heads": 2,
        "BD heads": 2,
        "Manager": 2,
    }
    default_authority_level: int = 3

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/erpnext_support"
    daily_query_limit: int = 50
    query_log_retention_days: int = 90
    chat_history_retention_days: int = 10
    admin_emails: list[str] = Field(default_factory=lambda: ["itadmin@m-mines.com"])

    jwt_secret: str = "local-development-only-change-this"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    embedding_base_url: str = "http://localhost:11434"
    embedding_model: str = "nomic-embed-text"
    embedding_dimensions: int = 768

    bharat_router_base_url: str = ""
    bharat_router_api_key: str = ""
    llm_model: str = "qwen2.5"
    bharat_router_vision_model: str = "qwen2.5-vl-7b-instruct"

    elevenlabs_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("ELEVENLABS_API_KEY", "elevenlabs_api_key"),
    )
    elevenlabs_voice_id: str = Field(
        default="XrExE9yKIg1WjnnlVkGX",
        validation_alias=AliasChoices("ELEVENLABS_VOICE_ID", "elevenlabs_voice_id"),
    )
    elevenlabs_model_id: str = Field(
        default="eleven_multilingual_v2",
        validation_alias=AliasChoices("ELEVENLABS_MODEL_ID", "elevenlabs_model_id"),
    )

    top_k: int = 5
    chunk_size: int = 900
    chunk_overlap: int = 120
    audit_log_path: str = "./audit.log"


@lru_cache
def get_settings() -> Settings:
    return Settings()
