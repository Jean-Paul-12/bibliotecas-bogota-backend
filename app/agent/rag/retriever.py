"""Recuperación semántica de documentos usando pgvector en Supabase.

Busca los fragmentos más relevantes del catálogo y el reglamento
usando similitud coseno sobre embeddings de 1536 dimensiones.

La función match_documents es una RPC de Supabase que usa el operador
<=> de pgvector para calcular la distancia coseno.
"""

from typing import Any, Dict, List, Optional

from app.agent.rag.embeddings import get_embedding
from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)


async def semantic_search(
    query: str,
    doc_type: Optional[str] = None,
    match_count: int = 5,
    match_threshold: float = 0.3,
) -> List[Dict[str, Any]]:
    """Busca documentos semánticamente similares a la consulta.

    Genera el embedding de la consulta y llama a la función RPC
    match_documents en Supabase para encontrar los fragmentos más
    relevantes.

    Args:
        query: Texto de la consulta del usuario.
        doc_type: Tipo de documento a filtrar ('libro', 'reglamento', None para ambos).
        match_count: Número máximo de resultados a retornar.
        match_threshold: Umbral mínimo de similitud (0-1).

    Returns:
        Lista de documentos relevantes con su contenido y metadatos.
    """
    logger.debug("Búsqueda semántica: query=%r, doc_type=%r", query[:50], doc_type)

    embedding = await get_embedding(query)
    client = get_supabase_client()

    params: Dict[str, Any] = {
        "query_embedding": embedding,
        "match_count": match_count,
        "match_threshold": match_threshold,
    }
    if doc_type:
        params["filter_doc_type"] = doc_type

    result = client.rpc("match_documents", params).execute()

    if not result.data:
        logger.debug("Sin resultados semánticos para: %r", query[:50])
        return []

    logger.debug("Encontrados %d documentos relevantes", len(result.data))
    return result.data


async def search_reglamento(pregunta: str, top_k: int = 3) -> List[Dict[str, Any]]:
    """Busca secciones relevantes del reglamento de préstamo.

    Especialización de semantic_search para consultas de reglamento.

    Args:
        pregunta: Pregunta sobre el reglamento.
        top_k: Número de secciones a retornar.

    Returns:
        Lista de secciones del reglamento ordenadas por relevancia.
    """
    return await semantic_search(
        query=pregunta,
        doc_type="reglamento",
        match_count=top_k,
        match_threshold=0.25,
    )


async def search_libros_por_tema(tema: str, top_k: int = 8) -> List[Dict[str, Any]]:
    """Busca libros por tema o descripción usando similitud semántica.

    Permite queries como 'novela corta sobre el mar' o
    'algo sobre la violencia en Colombia'.

    Args:
        tema: Descripción temática o query libre.
        top_k: Número de libros a retornar.

    Returns:
        Lista de documentos de tipo 'libro' ordenados por relevancia.
    """
    return await semantic_search(
        query=tema,
        doc_type="libro",
        match_count=top_k,
        match_threshold=0.2,
    )
