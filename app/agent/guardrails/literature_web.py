"""Filtra cuándo el agente puede usar búsqueda web (Tavily) en consultas literarias."""

from __future__ import annotations

import re
from typing import Optional

from app.agent.schemas import IntentClassification

# Temas claramente fuera de literatura/lectura/cultura del libro
_OFF_TOPIC_PATTERNS = re.compile(
    r"|".join(
        re.escape(p)
        for p in (
            "bitcoin",
            "criptomoneda",
            "acciones ",
            "bolsa de valores",
            "precio del dólar",
            "receta de cocina",
            "horóscopo",
            "partido de fútbol",
            "resultado del partido",
            "apuesta deportiva",
            "código python",
            "error 500",
            "react native",
        )
    ),
    re.IGNORECASE,
)

_LITERATURE_SIGNALS = re.compile(
    r"\b("
    r"literatura|libro|libros|novela|poes[ií]a|autor|autora|escritor|escritora|lectura|"
    r"cuento|ensayo|g[eé]nero|realismo m[aá]gico|boom latinoamericano|"
    r"premio|nobel|booker|rae|sinopsis|biograf[ií]a|obra|obras|"
    r"biblioteca|bibliotecario|poeta|dramaturg|cr[oó]nica|memorias|"
    r"márquez|marquez|borges|garcía|garcia|hemingway|isaacs|kafka|"
    r"publicaci[oó]n|editorial|reseña|crítica literaria|"
    r"actualidad literaria|nuevo libro|lanzamiento literario"
    r")\b",
    re.IGNORECASE,
)


def build_tavily_query(classification: IntentClassification, user_message: str) -> str:
    """Arma la consulta enviada a Tavily a partir de entidades y mensaje."""
    parts: list[str] = []
    if classification.autor:
        parts.append(classification.autor.strip())
    if classification.titulo:
        parts.append(classification.titulo.strip())
    if classification.tema:
        parts.append(classification.tema.strip())
    if parts:
        return " ".join(parts)[:400]
    return user_message.strip()[:400]


def should_use_tavily(
    user_message: str,
    classification: IntentClassification,
    *,
    api_configured: bool,
) -> bool:
    """True si conviene llamar a Tavily para este turno."""
    if not api_configured:
        return False
    if classification.intent != "consulta_literaria":
        return False

    msg = user_message.strip()
    if len(msg) < 4:
        return False

    if _OFF_TOPIC_PATTERNS.search(msg):
        return False

    if classification.autor or classification.titulo or classification.tema:
        return True

    if _LITERATURE_SIGNALS.search(msg):
        return True

    # Preguntas abiertas ya clasificadas como literarias
    return True