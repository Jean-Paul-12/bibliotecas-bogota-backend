"""Normalización de consultas por autor antes de ``buscar_libros``."""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Tuple

from app.agent.schemas import IntentClassification

# Apellidos / autores frecuentes en el catálogo
_KNOWN_AUTHOR_FRAGMENTS: dict[str, str] = {
    "garcía márquez": "Gabriel García Márquez",
    "garcia marquez": "Gabriel García Márquez",
    "márquez": "Gabriel García Márquez",
    "marquez": "Gabriel García Márquez",
    "gabriel garcía márquez": "Gabriel García Márquez",
    "gabriel garcia marquez": "Gabriel García Márquez",
    "hemingway": "Ernest Hemingway",
    "borges": "Jorge Luis Borges",
    "isaacs": "Jorge Isaacs",
    "jorge isaacs": "Jorge Isaacs",
}

# Frases que indican búsqueda por autor, no tema semántico
_AUTHOR_PREFIX = re.compile(
    r"(?:"
    r"mu[eé]str(?:ame|a|ar)|ens[eé][ñn]ame|lista(?:r)?|qu[eé]\s+tienen|"
    r"tienen|hay|busco|buscar|quiero|dame|obras?|libros?"
    r")\s+(?:de\s+)?(.+)$",
    re.IGNORECASE,
)

_DESCRIPTIVE_TEMA = re.compile(
    r"\b(sobre|acerca|tem[aá]tica|novela\s+corta|violencia|mar|historia\s+de)\b",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c)).strip()


def _canonical_author(name: str) -> Optional[str]:
    key = _normalize(name)
    if key in _KNOWN_AUTHOR_FRAGMENTS:
        return _KNOWN_AUTHOR_FRAGMENTS[key]
    for frag, full in _KNOWN_AUTHOR_FRAGMENTS.items():
        if frag in key or key in frag:
            return full
    cleaned = name.strip().rstrip("?.!¡¿")
    if 2 <= len(cleaned.split()) <= 5 and not _DESCRIPTIVE_TEMA.search(cleaned):
        return cleaned
    return None


def extract_autor_from_message(message: str) -> Optional[str]:
    """Intenta extraer un autor del mensaje en lenguaje natural."""
    text = message.strip()
    m = _AUTHOR_PREFIX.search(text)
    if m:
        candidate = m.group(1).strip().rstrip("?.!¡¿")
        if len(candidate) >= 3:
            return _canonical_author(candidate)
    msg_norm = _normalize(text)
    for frag, full in sorted(_KNOWN_AUTHOR_FRAGMENTS.items(), key=lambda x: -len(x[0])):
        if frag in msg_norm:
            return full
    return None


def tema_parece_autor(tema: str) -> bool:
    """True si el tema del clasificador es un nombre de autor, no una descripción."""
    if not tema or _DESCRIPTIVE_TEMA.search(tema):
        return False
    words = [w for w in tema.split() if w]
    if len(words) > 6:
        return False
    return _canonical_author(tema) is not None


def normalize_catalog_search(
    classification: IntentClassification,
    user_message: str,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Devuelve (titulo, autor, tema) listos para ``buscar_libros``."""
    titulo = classification.titulo
    autor = classification.autor
    tema = classification.tema

    if not autor:
        from_msg = extract_autor_from_message(user_message)
        if from_msg:
            autor = from_msg

    if not autor and tema and tema_parece_autor(tema):
        autor = _canonical_author(tema) or tema.strip()
        tema = None

    if autor and tema:
        tema_norm = _normalize(tema)
        autor_norm = _normalize(autor)
        if tema_norm in autor_norm or autor_norm in tema_norm:
            tema = None

    return titulo, autor, tema