"""Cliente HTTP para la API de búsqueda Tavily (uso en el agente Biblio)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


async def tavily_search(
    query: str,
    *,
    max_results: Optional[int] = None,
    search_depth: str = "basic",
    include_answer: bool = True,
) -> Dict[str, Any]:
    """Ejecuta una búsqueda en Tavily.

    Args:
        query: Consulta de búsqueda.
        max_results: Número máximo de resultados (default desde settings).
        search_depth: ``basic`` o ``advanced``.
        include_answer: Incluir resumen breve de Tavily si está disponible.

    Returns:
        Dict normalizado con ``ok``, ``answer``, ``results`` o ``error``.
    """
    settings = get_settings()
    api_key = (settings.tavily_api_key or "").strip()
    if not api_key:
        return {"ok": False, "error": "tavily_not_configured", "results": []}

    limit = max_results if max_results is not None else settings.tavily_max_results
    payload = {
        "api_key": api_key,
        "query": query[:500],
        "search_depth": search_depth,
        "include_answer": include_answer,
        "max_results": max(1, min(limit, 10)),
        "topic": "general",
    }

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            response = await client.post(TAVILY_SEARCH_URL, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        logger.warning("Tavily HTTP %s: %s", exc.response.status_code, exc.response.text[:200])
        return {
            "ok": False,
            "error": "tavily_http_error",
            "status_code": exc.response.status_code,
            "results": [],
        }
    except Exception as exc:
        logger.exception("Tavily request failed")
        return {"ok": False, "error": "tavily_request_failed", "detail": str(exc), "results": []}

    results: List[Dict[str, Any]] = []
    for item in data.get("results") or []:
        if not isinstance(item, dict):
            continue
        results.append(
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "content": (item.get("content") or "")[:1200],
                "score": item.get("score"),
            }
        )

    return {
        "ok": True,
        "query": query,
        "answer": data.get("answer"),
        "results": results,
    }