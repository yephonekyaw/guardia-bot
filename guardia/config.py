import os
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_token: str = Field(default="your_telegram_token", alias="TELEGRAM_TOKEN")
    google_api_key: str = Field(default="your_google_api_key", alias="GOOGLE_API_KEY")
    medgemma_base_url: str = Field(default="https://xxxx.ngrok-free.app", alias="MEDGEMMA_BASE_URL")

    db_path: str = "data/guardia.db"
    chroma_path: str = "data/chroma"
    data_dir: str = "data"
    downloads_dir: str = "data/downloads"

    # Models
    orchestration_model: str = "gemini-2.5-flash-lite"
    embedding_model: str = "gemini-embedding-001"

    # Chunking
    max_chunk_size: int = 1000
    chunk_overlap: int = 200

    # Pipeline limits
    max_doc_chars: int = 8000


settings = Settings()


def ensure_data_dirs() -> None:
    for d in [settings.data_dir, settings.downloads_dir]:
        Path(d).mkdir(parents=True, exist_ok=True)
