"""Configuración centralizada de la aplicación usando pydantic-settings.

Todas las variables de entorno se cargan desde el archivo .env o desde el
entorno del sistema. Se validan tipos y se exponen como atributos tipados.
"""

from functools import lru_cache
from typing import Annotated, List

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración global de la aplicación BibliotecasBot.

    Attributes:
        openai_api_key: Clave secreta de OpenAI. Nunca exponer al cliente.
        openai_model: Modelo de chat a usar (default: gpt-4o-mini; recomendado prod: gpt-4.1).
        openai_embedding_model: Modelo de embeddings para RAG.
        supabase_url: URL pública del proyecto Supabase.
        supabase_service_role_key: Clave secreta del servidor (service_role o sb_secret_*).
            NUNCA enviar al frontend.
        cors_origins: Lista de orígenes permitidos por CORS.
        rate_limit: Límite de solicitudes en formato "N/period".
        data_retention_days: Días de retención de datos personales.
        consent_version: Versión de la política de privacidad vigente.
        environment: Entorno de ejecución (development | production).
    """

    # ── OpenAI ────────────────────────────────────────────────────────────────
    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    # Temperatura redactor (escala OpenAI 0–2). 0.5 ≈ «5/10» en controles habituales.
    openai_temperature: float = 0.6
    openai_temperature_literario: float = 0.6

    # ── Tavily (búsqueda web literaria) ─────────────────────────────────────────
    tavily_api_key: str | None = None
    tavily_max_results: int = 5

    # ── Supabase ──────────────────────────────────────────────────────────────
    supabase_url: str
    supabase_service_role_key: str = Field(
        validation_alias=AliasChoices(
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_SECRET_KEY",
        ),
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    cors_origins: Annotated[List[str], NoDecode] = ["http://localhost:5173"]

    # ── Rate limit ────────────────────────────────────────────────────────────
    rate_limit: str = "60/minute"

    # ── Retención y gobernanza ────────────────────────────────────────────────
    data_retention_days: int = 1095  # 3 años
    consent_version: str = "1.0.0"

    # ── Entorno ───────────────────────────────────────────────────────────────
    environment: str = "development"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: object) -> List[str]:
        """Parsea CORS_ORIGINS desde string CSV o lista.

        Args:
            v: Valor crudo de la variable de entorno.

        Returns:
            Lista de orígenes permitidos.
        """
        if isinstance(v, str):
            # Puede llegar como JSON ["..."] o como CSV "a,b,c"
            stripped = v.strip()
            if stripped.startswith("["):
                import json
                try:
                    return json.loads(stripped)
                except Exception:
                    pass
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(v, list):
            return list(v)
        return [str(v)]

    @property
    def is_production(self) -> bool:
        """Retorna True si el entorno es producción."""
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Retorna la instancia singleton de Settings.

    Usa @lru_cache para garantizar que solo se crea una instancia
    durante el ciclo de vida de la aplicación.

    Returns:
        Instancia configurada de Settings.
    """
    return Settings()  # type: ignore[call-arg]
