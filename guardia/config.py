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
    gcp_project: str = Field(default="your_gcp_project_id", alias="GCP_PROJECT")
    gcp_region: str = Field(default="us-central1", alias="GCP_REGION")
    medgemma_endpoint_id: str = Field(default="your_medgemma_endpoint_id", alias="MEDGEMMA_ENDPOINT_ID")
    google_application_credentials: str = Field(default="path/to/your/service_account.json", alias="GOOGLE_APPLICATION_CREDENTIALS")

    db_path: str = "data/guardia.db"
    chroma_path: str = "data/chroma"
    data_dir: str = "data"
    downloads_dir: str = "data/downloads"

    # Models
    orchestration_model: str = "gemini-2.0-flash"
    embedding_model: str = "text-embedding-004"

    # Chunking
    max_chunk_size: int = 1000
    chunk_overlap: int = 200

    # Pipeline limits
    max_doc_chars: int = 8000


settings = Settings()


def ensure_data_dirs() -> None:
    for d in [settings.data_dir, settings.downloads_dir]:
        Path(d).mkdir(parents=True, exist_ok=True)
