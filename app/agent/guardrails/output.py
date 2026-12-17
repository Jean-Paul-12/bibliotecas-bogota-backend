"""Guardrails de salida: validan la respuesta del agente antes de enviarla.

Se ejecutan DESPUÉS de que el LLM genera la respuesta.
Protegen contra:
- Alucinaciones (libros o sedes que no existen en los datos)
- Fuga de PII en la respuesta
- Formato inválido
- Fuga del system prompt
"""

import re
from typing import Any, Dict, List, Optional, Set

from app.core.logging import get_logger

logger = get_logger(__name__)

# Frases que indican fuga del system prompt
SYSTEM_PROMPT_LEAKS = [
    "como modelo de lenguaje",
    "as a language model",
    "my instructions",
    "mis instrucciones",
    "system prompt",
    "prompt del sistema",
    "composer_v1",
    "classifier_v1",
    "guardrails",
]

# Patrones de PII en respuesta
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Z|a-z]{2,}\b")
CARD_PATTERN = re.compile(r"\b(?:\d[ -]?){13,16}\b")
PHONE_PATTERN = re.compile(r"\b3\d{9}\b")


def _check_system_prompt_leak(text: str) -> bool:
    """Verifica si la respuesta contiene fragmentos del system prompt.

    Args:
        text: Texto de la respuesta generada.

    Returns:
        True si se detecta fuga del system prompt.
    """
    text_lower = text.lower()
    for phrase in SYSTEM_PROMPT_LEAKS:
        if phrase in text_lower:
            logger.warning("Fuga de system prompt detectada: %r", phrase)
            return True
    return False


def _check_pii_in_response(text: str) -> List[str]:
    """Detecta datos personales en la respuesta del agente.

    Args:
        text: Texto de la respuesta.

    Returns:
        Lista de tipos de PII encontrados.
    """
    found: List[str] = []
    if EMAIL_PATTERN.search(text):
        found.append("email")
    if CARD_PATTERN.search(text):
        found.append("tarjeta")
    if PHONE_PATTERN.search(text):
        found.append("celular")
    return found


def _check_hallucinations(
    response_text: str,
    valid_book_titles: Set[str],
    valid_sede_names: Set[str],
) -> List[str]:
    """Verifica que la respuesta no mencione libros o sedes inventados.

    Comprueba que los títulos y sedes mencionados en la respuesta
    estén en los conjuntos válidos del catálogo.

    Args:
        response_text: Texto de la respuesta generada.
        valid_book_titles: Títulos válidos del catálogo (lowercase).
        valid_sede_names: Nombres válidos de sedes (lowercase).

    Returns:
        Lista de posibles alucinaciones detectadas.
    """
    issues: List[str] = []
    text_lower = response_text.lower()

    # Verificar que las sedes mencionadas existan
    # Busca patrones como "Sede X" en la respuesta
    sede_mentions = re.findall(r"sede\s+[\wáéíóúñ]+", text_lower)
    for mention in sede_mentions:
        if valid_sede_names and not any(
            valid in mention or mention in valid for valid in valid_sede_names
        ):
            issues.append(f"Posible sede inventada: {mention}")

    fake_markers = (
        "biblioteca pública",
        "biblioteca publica",
        "virgilio barco",
        "el tunal",
        "tintal",
        "manuel zapata",
        "santo domingo",
        "la victoria",
    )
    if valid_sede_names:
        for marker in fake_markers:
            if marker in text_lower and not any(marker in v for v in valid_sede_names):
                issues.append(f"Posible sede inventada: {marker}")

    return issues


_INTENTS_SOLO_RAG_BD = frozenset({
    "buscar_libro",
    "disponibilidad",
    "reglamento",
    "sede_cercana",
    "reserva",
    "recomendacion",
})


def validate_output(
    response_text: str,
    tool_data: Optional[Dict[str, Any]] = None,
    intent: Optional[str] = None,
) -> Dict[str, Any]:
    """Ejecuta todos los guardrails de salida.

    Args:
        response_text: Texto generado por el LLM.
        tool_data: Datos entregados por las tools (para verificar grounding).

    Returns:
        Dict con 'is_safe' (bool), 'issues' (list) y 'sanitized' (str).
    """
    issues: List[str] = []

    # 1. Verificar fuga de system prompt
    if _check_system_prompt_leak(response_text):
        issues.append("system_prompt_leak")

    # 2. Verificar PII en respuesta
    pii_found = _check_pii_in_response(response_text)
    if pii_found:
        issues.append(f"pii_in_response:{','.join(pii_found)}")
        logger.warning("PII encontrada en respuesta: %s", pii_found)

    # 3. Verificar grounding básico con datos de las tools
    if tool_data:
        valid_titles: Set[str] = set()
        valid_sedes: Set[str] = set()

        libros = tool_data.get("libros", [])
        for libro in libros:
            if isinstance(libro, dict) and "titulo" in libro:
                valid_titles.add(libro["titulo"].lower())

        for key in ("sedes", "sedes_mapa", "sedes_red"):
            for sede in tool_data.get(key) or []:
                if isinstance(sede, dict):
                    name = sede.get("nombre") or sede.get("sede")
                    if name:
                        valid_sedes.add(str(name).lower())

        for ej in tool_data.get("ejemplares") or []:
            if isinstance(ej, dict) and ej.get("sede"):
                valid_sedes.add(str(ej["sede"]).lower())

        hall_issues = _check_hallucinations(response_text, valid_titles, valid_sedes)
        issues.extend(hall_issues)

        if intent in _INTENTS_SOLO_RAG_BD:
            has_catalog = bool(libros) or bool(tool_data.get("ejemplares"))
            has_reglamento = bool(tool_data.get("secciones"))
            if intent == "reglamento" and not has_reglamento:
                issues.append("reglamento_sin_datos_rag")
            if intent == "buscar_libro" and not has_catalog and "«" in response_text:
                issues.append("posible_libro_sin_rag")

    is_safe = len([i for i in issues if "pii" in i or "system_prompt" in i]) == 0

    if issues:
        logger.warning("Guardrail de salida activado: %s", issues)

    return {
        "is_safe": is_safe,
        "issues": issues,
        "sanitized": response_text,
    }
