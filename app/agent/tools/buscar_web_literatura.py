"""Tool: buscar_web_literatura — búsqueda web vía Tavily (solo invocada desde consulta_literaria)."""

from __future__ import annotations

from typing import Any, Dict

from app.core.logging import get_logger
from app.services.tavily_client import tavily_search

logger = get_logger(__name__)


async def buscar_web_literatura(query: str) -> Dict[str, Any]:
    """Busca en la web información literaria o cultural del libro.

    El orquestador valida alcance antes de llamar a esta tool.
    """
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "query_empty", "results": []}

    logger.info("buscar_web_literatura: query=%r", q[:80])
    return await tavily_search(q)