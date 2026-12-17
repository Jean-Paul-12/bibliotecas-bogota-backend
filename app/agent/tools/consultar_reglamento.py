"""Tool: consultar_reglamento — Búsqueda RAG en el reglamento de préstamo.

Usa pgvector para encontrar las secciones del reglamento más relevantes
para la pregunta del usuario. Devuelve el texto de las secciones y sus
títulos para que el LLM redactor pueda construir una respuesta anclada.
"""

from typing import Any, Dict, List, Optional

from app.agent.rag.retriever import search_reglamento
from app.core.logging import get_logger
from app.services.reglamento_catalog import (
    detect_reglamento_tema,
    forced_reglamento_slug,
    get_section_by_slug,
    load_reglamento_sections,
)

logger = get_logger(__name__)


async def consultar_reglamento(
    pregunta: str,
    top_k: int = 3,
    *,
    tema_desde: Optional[str] = None,
) -> Dict[str, Any]:
    """Consulta el reglamento de préstamo usando búsqueda semántica.

    Recupera las secciones del reglamento más relevantes para la pregunta,
    anclando la respuesta en el texto real del documento.

    Args:
        pregunta: Pregunta sobre el reglamento (ej: 'cuánto es la multa?').
        top_k: Número de secciones a recuperar.

    Returns:
        Dict con 'secciones' (lista de secciones relevantes) y
        'contexto' (texto concatenado listo para incluir en el prompt).
    """
    logger.debug("consultar_reglamento: %r", pregunta[:60])

    q_tema = (tema_desde or pregunta).strip()
    tema_slug = forced_reglamento_slug(q_tema) or detect_reglamento_tema(q_tema)
    tema_section = get_section_by_slug(tema_slug) if tema_slug else None

    rag_query = pregunta if pregunta.strip() else q_tema
    docs = await search_reglamento(rag_query, top_k=top_k)

    secciones: List[Dict[str, Any]] = []
    seen_titles: set[str] = set()

    if tema_section and tema_section.get("texto"):
        secciones.append({
            "seccion": tema_section["titulo"],
            "texto": tema_section["texto"],
            "similarity": 1.0,
            "slug": tema_section["id"],
        })
        seen_titles.add(tema_section["titulo"].lower())

    if tema_slug in ("retrasos_multas", "dano_perdida") and len(secciones) == 1:
        # Pregunta clara de multas o pérdida: no mezclar con préstamo u otras secciones
        docs = []

    for doc in docs:
        meta = doc.get("metadata", {}) or {}
        titulo = meta.get("seccion", "Sin título")
        if titulo.lower() in seen_titles:
            continue
        secciones.append({
            "seccion": titulo,
            "texto": doc.get("content", ""),
            "similarity": doc.get("similarity", 0),
        })
        seen_titles.add(titulo.lower())
        if len(secciones) >= top_k:
            break

    if not secciones:
        logger.warning("No se encontraron secciones relevantes para: %r", pregunta[:60])
        # Fallback: retornar el contexto básico del reglamento
        secciones = [{
            "seccion": "Reglamento general",
            "texto": (
                "El reglamento completo está disponible en cualquier sede de la red. "
                "Los préstamos duran 15 días, se pueden renovar una vez y la multa "
                "por retraso es de $1.000 pesos por día."
            ),
            "similarity": 0,
        }]

    contexto = "\n\n---\n\n".join(
        f"**{s['seccion']}**\n{s['texto']}" for s in secciones
    )

    logger.info(
        "consultar_reglamento: %r -> %d secciones encontradas",
        pregunta[:40], len(secciones)
    )
    catalogo = load_reglamento_sections()

    return {
        "secciones": secciones,
        "contexto": contexto,
        "tema_principal": tema_slug,
        "tema_principal_titulo": tema_section["titulo"] if tema_section else None,
        "indice_secciones": [s["titulo"] for s in catalogo],
    }
