import os
import tempfile
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    database_url: str = "postgresql+psycopg://docquery:docquery@localhost:5432/docquery"

    # LLM / Embeddings (OpenRouter via LiteLLM)
    llm_model: str = "nvidia/nemotron-3.5-super-vl:free"
    embedding_model: str = "nvidia/nemotron-3.5-embed-8b:free"
    embedding_dim: int = 4096
    openrouter_api_key: str = ""

    # Retrieval
    top_k_vector: int = 20
    top_k_keyword: int = 20
    top_k_rerank: int = 5
    rerank_model: str = "nvidia/nemotron-3.5-rerank-8b:free"
    not_found_threshold: float = 0.30

    # Limits (internal default upload path outside web/)
    max_upload_mb: int = 25
    max_pages: int = 300
    upload_dir: Path = Path(tempfile.gettempdir()) / "docquery_uploads"

    # WhatsApp
    whatsapp_provider: str = "twilio"  # twilio | console
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = "whatsapp:+14155238886"
    public_base_url: str = ""


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    if settings.openrouter_api_key:
        os.environ.setdefault("OPENROUTER_API_KEY", settings.openrouter_api_key)
    return settings

