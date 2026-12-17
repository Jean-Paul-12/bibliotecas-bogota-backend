"""Tool: recomendar_libros — Recomendaciones personalizadas basadas en perfil.

Combina el perfil del usuario (géneros/autores vistos en la sesión)
con similitud semántica de embeddings para recomendar libros del catálogo.

Se activa al finalizar la conversación o tras confirmar una reserva.
Nunca recomienda libros fuera del catálogo.
"""

from typing import Any, Dict, List, Optional

from app.agent.rag.embeddings import get_embedding
from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)


async def recomendar_libros(
    libros_consultados: List[int],
    generos_vistos: Optional[List[str]] = None,
    autores_vistos: Optional[List[str]] = None,
    excluir_ids: Optional[List[int]] = None,
    max_results: int = 4,
) -> List[Dict[str, Any]]:
    """Genera recomendaciones personalizadas de libros.

    Estrategia:
    1. Si hay libros consultados: búsqueda semántica usando los títulos/sinopsis
       como query para encontrar libros similares.
    2. Filtro por géneros vistos en la sesión.
    3. Excluir libros ya consultados.

    Args:
        libros_consultados: IDs de libros ya consultados en la sesión.
        generos_vistos: Géneros literarios vistos en la sesión.
        autores_vistos: Autores vistos en la sesión.
        excluir_ids: IDs adicionales a excluir de las recomendaciones.
        max_results: Número máximo de recomendaciones.

    Returns:
        Lista de libros recomendados con razón de recomendación.
    """
    client = get_supabase_client()
    all_exclude = set(libros_consultados or []) | set(excluir_ids or [])

    # Obtener datos de los libros consultados para construir la query semántica
    query_parts: List[str] = []

    if libros_consultados:
        consulted_result = (
            client.table("libros")
            .select("titulo, autor, genero, sinopsis")
            .in_("id", list(libros_consultados)[:5])
            .execute()
        )
        for lib in (consulted_result.data or []):
            query_parts.append(f"{lib['titulo']} {lib['genero']} {lib['sinopsis'][:100]}")

    if generos_vistos:
        query_parts.extend(generos_vistos)

    if autores_vistos:
        query_parts.extend(autores_vistos)

    if not query_parts:
        # Sin contexto: recomendar libros populares colombianos
        query_parts = ["novela colombiana literatura clásica"]

    query = " ".join(query_parts)[:500]

    # Búsqueda semántica
    embedding = await get_embedding(query)
    result = client.rpc("match_documents", {
        "query_embedding": embedding,
        "match_count": max_results * 3,  # Pedir más para tener margen al filtrar
        "match_threshold": 0.15,
        "filter_doc_type": "libro",
    }).execute()

    if not result.data:
        # Fallback: retornar libros aleatorios del catálogo
        fallback = (
            client.table("libros")
            .select("*")
            .not_.in_("id", list(all_exclude) if all_exclude else [0])
            .limit(max_results)
            .execute()
        )
        libros_fb = fallback.data or []
        return [
            {**lib, "razon": "Clásico de nuestra colección que podría interesarte."}
            for lib in libros_fb
        ]

    # Filtrar excluidos y construir resultado
    recomendaciones: List[Dict[str, Any]] = []
    seen_ids = set()

    for doc in result.data:
        meta = doc.get("metadata", {}) or {}
        libro_id = meta.get("libro_id")

        if not libro_id or libro_id in all_exclude or libro_id in seen_ids:
            continue

        seen_ids.add(libro_id)

        # Generar razón de recomendación basada en similitud temática
        genero = meta.get("genero", "")
        autor = meta.get("autor", "")
        razon = _build_reason(genero, autor, generos_vistos, autores_vistos)

        recomendaciones.append({
            "id": libro_id,
            "titulo": meta.get("titulo", ""),
            "autor": autor,
            "genero": genero,
            "anio": meta.get("anio", 0),
            "paginas": meta.get("paginas", 0),
            "sinopsis": meta.get("sinopsis", ""),
            "razon": razon,
        })

        if len(recomendaciones) >= max_results:
            break

    logger.info(
        "recomendar_libros: consultados=%s -> %d recomendaciones",
        libros_consultados, len(recomendaciones)
    )
    return recomendaciones


def _build_reason(
    genero: str,
    autor: str,
    generos_vistos: Optional[List[str]],
    autores_vistos: Optional[List[str]],
) -> str:
    """Construye una razón breve y específica de recomendación.

    Args:
        genero: Género del libro recomendado.
        autor: Autor del libro recomendado.
        generos_vistos: Géneros consultados en la sesión.
        autores_vistos: Autores consultados en la sesión.

    Returns:
        Texto breve explicando por qué se recomienda.
    """
    if autores_vistos and autor in autores_vistos:
        return f"Otro libro de {autor} que podría gustarte."
    if generos_vistos and genero in generos_vistos:
        return f"También es del género {genero}, que exploraste hoy."
    return "Título que comparte temáticas con tus búsquedas de hoy."
