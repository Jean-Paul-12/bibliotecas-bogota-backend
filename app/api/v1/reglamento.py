"""API del reglamento de préstamo (texto completo por secciones)."""

from typing import Any, Dict, List

from fastapi import APIRouter

from app.services.reglamento_catalog import load_reglamento_sections

router = APIRouter()


@router.get("/sections", response_model=List[Dict[str, Any]])
async def get_reglamento_sections() -> List[Dict[str, Any]]:
    """Devuelve todas las secciones del reglamento para la UI del chat."""
    return load_reglamento_sections()