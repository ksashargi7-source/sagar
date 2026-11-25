from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    erpnext_base_url: str = ""
    erpnext_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("API_KEY", "ERPNEXT_API_KEY"),
    )
    erpnext_api_secret: str = Field(
        default="",
        validation_alias=AliasChoices("API_SECRET", "ERPNEXT_API_SECRET"),
    )
    erpnext_session_encryption_key: str = ""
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

    top_k: int = 5
    chunk_size: int = 900
    chunk_overlap: int = 120
    audit_log_path: str = "./audit.log"


@lru_cache
def get_settings() -> Settings:
    return Settings()
