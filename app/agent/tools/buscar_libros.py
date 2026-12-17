"""Tool: buscar_libros — Búsqueda de libros por título, autor o tema.

Combina dos estrategias:
1. Fuzzy matching (rapidfuzz) para búsquedas por título o autor.
2. Búsqueda semántica pgvector para temas descriptivos como
   'novela corta sobre el mar' o 'algo sobre la violencia en Colombia'.

Siempre devuelve solo libros que existen en la base de datos.
"""

import unicodedata
from typing import Any, Dict, List, Optional

from rapidfuzz import fuzz

from app.agent.author_query import tema_parece_autor
from app.agent.rag.retriever import search_libros_por_tema
from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)

# Umbral mínimo de similitud para fuzzy matching (0-100)
FUZZY_THRESHOLD = 55


def _normalize(text: str) -> str:
    """Normaliza texto eliminando tildes y pasando a minúsculas.

    Args:
        text: Texto a normalizar.

    Returns:
        Texto normalizado sin tildes en minúsculas.
    """
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _author_match(query_norm: str, aut_norm: str, threshold: int = FUZZY_THRESHOLD) -> bool:
    """True si el autor del catálogo coincide con la consulta de autor (no por título)."""
    if not query_norm or not aut_norm:
        return False
    if query_norm in aut_norm or aut_norm in query_norm:
        return True
    if fuzz.partial_ratio(query_norm, aut_norm) >= threshold:
        return True
    if fuzz.token_set_ratio(query_norm, aut_norm) >= threshold:
        return True
    tokens = [t for t in query_norm.split() if len(t) >= 3]
    if len(tokens) >= 2 and all(tok in aut_norm for tok in tokens[-2:]):
        return True
    if len(tokens) == 1 and tokens[0] in aut_norm:
        return True
    return False


def _title_match(query_norm: str, tit_norm: str, threshold: int = FUZZY_THRESHOLD) -> bool:
    """Coincidencia fuzzy solo contra el título."""
    if not query_norm or not tit_norm:
        return False
    if query_norm in tit_norm or tit_norm in query_norm:
        return True
    if fuzz.partial_ratio(query_norm, tit_norm) >= threshold:
        return True
    if fuzz.token_set_ratio(query_norm, tit_norm) >= threshold:
        return True
    return False


async def buscar_libros(
    titulo: Optional[str] = None,
    autor: Optional[str] = None,
    tema: Optional[str] = None,
    max_paginas: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Busca libros en el catálogo por título, autor o tema.

    Estrategia:
    - Si hay título o autor: fuzzy matching sobre todos los libros.
    - Si hay tema (y no título/autor): búsqueda semántica con pgvector.
    - Si hay max_paginas: filtra los resultados por número de páginas.

    Args:
        titulo: Título parcial o completo a buscar.
        autor: Nombre parcial o completo del autor.
        tema: Descripción temática libre (ej: 'violencia en Colombia').
        max_paginas: Filtrar libros con menos de N páginas (para 'corto').

    Returns:
        Lista de libros encontrados con todos sus campos.
    """
    client = get_supabase_client()

    # Cargar todos los libros de la BD (catálogo pequeño = 24 libros)
    result = client.table("libros").select("*").execute()
    all_libros: List[Dict[str, Any]] = result.data or []

    if not all_libros:
        logger.warning("El catálogo de libros está vacío")
        return []

    found_libros: List[Dict[str, Any]] = []

    # Tema que en realidad es autor → fuzzy por autor (evita pgvector colando títulos ajenos).
    if not titulo and not autor and tema and tema_parece_autor(tema):
        autor = tema
        tema = None
        logger.info("buscar_libros: tema reinterpretado como autor %r", autor)

    autor_filtro_norm = _normalize(autor) if autor else ""

    # ── Búsqueda por título y/o autor ─────────────────────────────────────────
    # Si la consulta es por autor, solo comparamos el campo autor (evita «María» por parecerse a «Márquez»).
    if titulo or autor:
        matched_ids: set[int] = set()
        titulo_norm = _normalize(titulo) if titulo else ""
        autor_norm = _normalize(autor) if autor else ""

        for lib in all_libros:
            tit_norm = _normalize(lib.get("titulo", ""))
            aut_norm = _normalize(lib.get("autor", ""))
            hits = False
            if autor_norm and _author_match(autor_norm, aut_norm):
                hits = True
            if titulo_norm and _title_match(titulo_norm, tit_norm):
                hits = True
            if hits:
                matched_ids.add(lib["id"])

        sort_query = autor_norm or titulo_norm
        found_libros = [lib for lib in all_libros if lib["id"] in matched_ids]
        found_libros.sort(
            key=lambda lib: max(
                fuzz.partial_ratio(sort_query, _normalize(lib.get("autor", ""))),
                fuzz.partial_ratio(sort_query, _normalize(lib.get("titulo", ""))),
            ),
            reverse=True,
        )

    # ── Búsqueda semántica por tema ───────────────────────────────────────────
    elif tema:
        semantic_docs = await search_libros_por_tema(tema, top_k=8)
        semantic_ids = []
        for doc in semantic_docs:
            meta = doc.get("metadata", {})
            if isinstance(meta, dict) and "libro_id" in meta:
                semantic_ids.append(meta["libro_id"])

        found_libros = [lib for lib in all_libros if lib["id"] in semantic_ids]
        # Mantener el orden de relevancia semántica
        id_order = {lib_id: idx for idx, lib_id in enumerate(semantic_ids)}
        found_libros.sort(key=lambda lib: id_order.get(lib["id"], 999))

    # ── Filtro por páginas (para 'corto', 'novela corta') ─────────────────────
    if max_paginas and found_libros:
        found_libros = [lib for lib in found_libros if lib.get("paginas", 9999) <= max_paginas]

    # ── Filtro estricto por autor solicitado ───────────────────────────────────
    if autor_filtro_norm and found_libros:
        strict = [
            lib
            for lib in found_libros
            if _author_match(autor_filtro_norm, _normalize(lib.get("autor", "")))
        ]
        if strict:
            found_libros = strict

    logger.info(
        "buscar_libros: titulo=%r, autor=%r, tema=%r -> %d resultados",
        titulo, autor, tema, len(found_libros)
    )
    return found_libros


def filter_libros_por_autor(
    libros: List[Dict[str, Any]],
    autor: Optional[str],
) -> List[Dict[str, Any]]:
    """Deja solo ejemplares cuyo campo autor coincide con la consulta (post-filtro)."""
    if not autor or not libros:
        return libros
    aq = _normalize(autor)
    return [
        lib
        for lib in libros
        if _author_match(aq, _normalize(lib.get("autor", "")))
    ]
