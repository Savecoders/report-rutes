"""Typed application settings loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/ruta_patrimonial/config.py -> repo root is 3 levels up from backend/
BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime configuration for Ruta Patrimonial Quito."""

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    google_api_key: str | None = Field(default=None, alias="GOOGLE_API_KEY")
    gemini_chat_model: str = Field(
        default="gemini-3.1-flash-lite", alias="GEMINI_CHAT_MODEL"
    )
    gemini_vision_model: str = Field(
        default="gemini-3.1-flash-lite", alias="GEMINI_VISION_MODEL"
    )
    gemini_embedding_model: str = Field(
        default="gemini-embedding-2", alias="GEMINI_EMBEDDING_MODEL"
    )
    gemini_temperature: float = Field(default=0.0, alias="GEMINI_TEMPERATURE")

    chroma_persist_dir: Path = Field(
        default=BACKEND_DIR / "data" / "chroma", alias="CHROMA_PERSIST_DIR"
    )
    checkpointer_backend: Literal["memory", "sqlite"] = Field(
        default="memory", alias="CHECKPOINTER_BACKEND"
    )
    sqlite_checkpoint_path: Path = Field(
        default=BACKEND_DIR / "data" / "checkpoints.sqlite",
        alias="SQLITE_CHECKPOINT_PATH",
    )
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173", alias="CORS_ORIGINS"
    )
    enable_phoenix: bool = Field(default=False, alias="ENABLE_PHOENIX")
    phoenix_collector_endpoint: str = Field(
        default="http://localhost:6006/v1/traces",
        alias="PHOENIX_COLLECTOR_ENDPOINT",
    )
    max_upload_bytes: int = 5 * 1024 * 1024

    @property
    def docs_dir(self) -> Path:
        return REPO_ROOT / "docs"

    @property
    def kb_dir(self) -> Path:
        return self.docs_dir / "base_conocimiento"

    @property
    def fichas_path(self) -> Path:
        return self.docs_dir / "datos_mapa" / "fichas_atractivos_turisticos.txt"

    @property
    def graph_path(self) -> Path:
        return self.docs_dir / "datos_mapa" / "grafo_centro_historico_walk.graphml"

    @property
    def sample_plaque_path(self) -> Path:
        return self.docs_dir / "imagenes" / "placa_compania_de_jesus.png"

    @property
    def data_dir(self) -> Path:
        return BACKEND_DIR / "data"

    @property
    def derived_dir(self) -> Path:
        return self.data_dir / "derived"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def reservations_path(self) -> Path:
        return self.data_dir / "registro_itinerarios.txt"

    @property
    def resolved_chroma_dir(self) -> Path:
        if self.chroma_persist_dir.is_absolute():
            return self.chroma_persist_dir
        return BACKEND_DIR / self.chroma_persist_dir

    @property
    def resolved_sqlite_path(self) -> Path:
        if self.sqlite_checkpoint_path.is_absolute():
            return self.sqlite_checkpoint_path
        return BACKEND_DIR / self.sqlite_checkpoint_path

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
