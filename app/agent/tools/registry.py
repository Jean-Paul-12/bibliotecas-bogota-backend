"""Registro centralizado de tools del agente.

Exporta todas las tools como un dict con nombre -> función,
facilitando la validación contra el allowlist de guardrails.
También define los schemas de argumentos para validación Pydantic.
"""

from typing import Any, Callable, Dict

from pydantic import BaseModel, Field

# Importar todas las tools
from app.agent.tools.buscar_libros import buscar_libros
from app.agent.tools.disponibilidad import disponibilidad
from app.agent.tools.consultar_reglamento import consultar_reglamento
from app.agent.tools.sede_mas_cercana import sede_mas_cercana
from app.agent.tools.recomendar_libros import recomendar_libros
from app.agent.tools.proponer_reserva import proponer_reserva
from app.agent.tools.buscar_web_literatura import buscar_web_literatura


# ── Schemas de argumentos para validación ─────────────────────────────────────

class BuscarLibrosArgs(BaseModel):
    """Argumentos de buscar_libros."""
    titulo: str | None = Field(default=None, description="Título parcial o completo.")
    autor: str | None = Field(default=None, description="Nombre del autor.")
    tema: str | None = Field(default=None, description="Tema o descripción temática.")
    max_paginas: int | None = Field(default=None, ge=1, le=2000, description="Límite de páginas.")


class DisponibilidadArgs(BaseModel):
    """Argumentos de disponibilidad."""
    libro_id: int = Field(gt=0, description="ID del libro.")


class ConsultarReglamentoArgs(BaseModel):
    """Argumentos de consultar_reglamento."""
    pregunta: str = Field(min_length=3, max_length=500, description="Pregunta sobre el reglamento.")


class SedeMasCercanaArgs(BaseModel):
    """Argumentos de sede_mas_cercana."""
    libro_id: int = Field(gt=0, description="ID del libro.")
    lat: float = Field(ge=-90, le=90, description="Latitud del usuario.")
    lng: float = Field(ge=-180, le=180, description="Longitud del usuario.")


class RecomendarLibrosArgs(BaseModel):
    """Argumentos de recomendar_libros."""
    libros_consultados: list[int] = Field(default_factory=list)
    generos_vistos: list[str] = Field(default_factory=list)
    autores_vistos: list[str] = Field(default_factory=list)
    excluir_ids: list[int] = Field(default_factory=list)


class ProponerReservaArgs(BaseModel):
    """Argumentos de proponer_reserva."""
    libro_id: int = Field(gt=0, description="ID del libro.")
    sede_id: int = Field(gt=0, description="ID de la sede.")


class BuscarWebLiteraturaArgs(BaseModel):
    """Argumentos de buscar_web_literatura."""
    query: str = Field(min_length=3, max_length=500, description="Consulta web literaria.")


# ── Registro ───────────────────────────────────────────────────────────────────

TOOLS: Dict[str, Callable[..., Any]] = {
    "buscar_libros": buscar_libros,
    "disponibilidad": disponibilidad,
    "consultar_reglamento": consultar_reglamento,
    "sede_mas_cercana": sede_mas_cercana,
    "recomendar_libros": recomendar_libros,
    "proponer_reserva": proponer_reserva,
    "buscar_web_literatura": buscar_web_literatura,
}

TOOL_ARG_SCHEMAS: Dict[str, type[BaseModel]] = {
    "buscar_libros": BuscarLibrosArgs,
    "disponibilidad": DisponibilidadArgs,
    "consultar_reglamento": ConsultarReglamentoArgs,
    "sede_mas_cercana": SedeMasCercanaArgs,
    "recomendar_libros": RecomendarLibrosArgs,
    "proponer_reserva": ProponerReservaArgs,
    "buscar_web_literatura": BuscarWebLiteraturaArgs,
}
