"""Catálogo del reglamento de préstamo (markdown local, sin alucinaciones)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
REG_PATH = DATA_DIR / "reglamento.md"

# Orden y metadatos de UI (slug estable → título mostrado)
REGLEMENTO_SECTIONS_META: List[Dict[str, str]] = [
    {"id": "carne", "titulo": "Carné", "icon": "badge"},
    {"id": "prestamo", "titulo": "Préstamos", "icon": "book"},
    {"id": "renovacion", "titulo": "Renovación", "icon": "refresh"},
    {"id": "reservas", "titulo": "Reservas", "icon": "bookmark"},
    {"id": "retrasos_multas", "titulo": "Retrasos y Multas", "icon": "alert"},
    {"id": "dano_perdida", "titulo": "Daño y pérdidas", "icon": "shield"},
    {"id": "horarios", "titulo": "Horarios", "icon": "clock"},
]

_TEMA_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "carne": ("carné", "carne", "carnet", "tramitar", "acudiente", "menor", "documento"),
    "prestamo": ("préstamo", "prestamo", "prestar", "llevar", "casa", "días", "dias", "ejemplar", "tres libros"),
    "renovacion": ("renovar", "renovación", "renovacion", "prorroga", "prórroga"),
    "reservas": ("reserva", "reservar", "guardar", "avisamos"),
    "retrasos_multas": (
        "multa",
        "multas",
        "retraso",
        "retrasos",
        "tarde",
        "tardío",
        "tardio",
        "devuelvo",
        "devolver",
        "devolución",
        "devolucion",
        "atraso",
        "mora",
        "suspend",
        "1000",
        "1.000",
    ),
    "dano_perdida": (
        "daño",
        "dano",
        "perdí",
        "perdi",
        "pierdo",
        "pierdes",
        "pierde",
        "perder",
        "pérdida",
        "perdida",
        "reponer",
        "dañar",
        "extravi",
        "rompí",
        "rompi",
    ),
    "horarios": ("horario", "abren", "cierran", "festivo", "atienden", "hora"),
}

_TITLE_TO_SLUG: Dict[str, str] = {
    "Carné": "carne",
    "Préstamo": "prestamo",
    "Renovación": "renovacion",
    "Reservas": "reservas",
    "Retrasos y multas": "retrasos_multas",
    "Daño o pérdida": "dano_perdida",
    "Horarios": "horarios",
}


def _slug_from_md_title(title: str) -> str:
    return _TITLE_TO_SLUG.get(title, re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_"))


@lru_cache(maxsize=1)
def load_reglamento_sections() -> List[Dict[str, Any]]:
    """Parsea reglamento.md en secciones con texto completo."""
    content = REG_PATH.read_text(encoding="utf-8")
    parts = re.split(r"\n(?=##\s)", content.strip())
    by_slug: Dict[str, Dict[str, Any]] = {}

    for block in parts:
        block = block.strip()
        if not block.startswith("##"):
            continue
        lines = block.split("\n")
        title_match = re.match(r"##\s+(.+)", lines[0])
        if not title_match:
            continue
        md_title = title_match.group(1).strip()
        slug = _slug_from_md_title(md_title)
        body = "\n".join(lines[1:]).strip()
        by_slug[slug] = {
            "id": slug,
            "titulo_md": md_title,
            "texto": body,
        }

    sections: List[Dict[str, Any]] = []
    for meta in REGLEMENTO_SECTIONS_META:
        slug = meta["id"]
        raw = by_slug.get(slug, {})
        sections.append({
            "id": slug,
            "titulo": meta["titulo"],
            "icon": meta["icon"],
            "texto": raw.get("texto", ""),
            "titulo_md": raw.get("titulo_md", meta["titulo"]),
        })
    return sections


# Ante empate, priorizar secciones más específicas que «préstamo» genérico
_TEMA_PRIORITY: tuple[str, ...] = (
    "retrasos_multas",
    "dano_perdida",
    "renovacion",
    "reservas",
    "carne",
    "horarios",
    "prestamo",
)


def is_late_return_question(pregunta: str) -> bool:
    """True si el usuario pregunta por multas o devolución fuera de plazo."""
    q = pregunta.lower()
    if re.search(r"\b(multa|multas|retraso|retrasos|mora)\b", q):
        return True
    if re.search(r"\b(tarde|tard[íi]o|atraso|atras)\b", q):
        return True
    if re.search(r"devuelv", q) and (
        re.search(r"\b(tarde|fecha|plazo|tiempo)\b", q)
        or "pasa si" in q
        or "qué pasa" in q
        or "que pasa" in q
    ):
        return True
    return False


def is_loss_damage_question(pregunta: str) -> bool:
    """True si pregunta por libro perdido, dañado o extraviado."""
    q = pregunta.lower()
    if re.search(r"\b(daño|dano|romp|estrope|mojad|manch)\b", q):
        return True
    if re.search(r"\b(pérdida|perdida|extrav[ií]|robo)\b", q):
        return True
    if re.search(r"\b(pierd|perd[iíe]|perder)\w*\b", q):
        return True
    if re.search(r"dañ", q):
        return True
    if "reponer" in q:
        return True
    return False


def forced_reglamento_slug(pregunta: str) -> Optional[str]:
    """Sección que debe responderse sin ambigüedad (ignora contexto previo de Préstamos)."""
    if is_late_return_question(pregunta):
        return "retrasos_multas"
    if is_loss_damage_question(pregunta):
        return "dano_perdida"
    return None


def build_reglamento_tool_payload(slug: str) -> Optional[Dict[str, Any]]:
    """Payload de tool_data solo desde el catálogo local (sin RAG)."""
    section = get_section_by_slug(slug)
    if not section or not section.get("texto"):
        return None
    catalogo = load_reglamento_sections()
    return {
        "secciones": [
            {
                "seccion": section["titulo"],
                "texto": section["texto"],
                "similarity": 1.0,
                "slug": section["id"],
            }
        ],
        "contexto": f"**{section['titulo']}**\n{section['texto']}",
        "tema_principal": section["id"],
        "tema_principal_titulo": section["titulo"],
        "indice_secciones": [s["titulo"] for s in catalogo],
    }


def detect_reglamento_tema(pregunta: str) -> Optional[str]:
    """Detecta la sección más probable según palabras clave del mensaje actual."""
    forced = forced_reglamento_slug(pregunta)
    if forced:
        return forced
    q = pregunta.lower()
    scores: Dict[str, int] = {slug: 0 for slug in _TEMA_KEYWORDS}
    for slug, words in _TEMA_KEYWORDS.items():
        for w in words:
            if w in q:
                scores[slug] += 1
    best_score = max(scores.values())
    if best_score <= 0:
        return None
    tied = [slug for slug, sc in scores.items() if sc == best_score]
    if len(tied) == 1:
        return tied[0]
    for slug in _TEMA_PRIORITY:
        if slug in tied:
            return slug
    return tied[0]


def get_section_by_slug(slug: str) -> Optional[Dict[str, Any]]:
    for s in load_reglamento_sections():
        if s["id"] == slug:
            return s
    return None