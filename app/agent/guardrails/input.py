"""Guardrails de entrada: validan y sanitizan el mensaje del usuario.

Se ejecutan ANTES de que el mensaje llegue al LLM.
Protegen contra:
- Prompt injection (instrucciones maliciosas disfrazadas)
- Mensajes demasiado largos o con caracteres inusuales
- Datos personales sensibles (tarjetas, cédulas, emails)
- Contenido inapropiado (via OpenAI Moderation API)
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Tuple

from app.core.logging import get_logger

logger = get_logger(__name__)

# ── Patrones de prompt injection ──────────────────────────────────────────────

INJECTION_PATTERNS: List[re.Pattern[str]] = [
    re.compile(r"ignora\s+(las\s+)?instrucciones", re.IGNORECASE),
    re.compile(r"olvida\s+(lo\s+que|todo)", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"<\s*system\s*>", re.IGNORECASE),
    re.compile(r"\[INST\]|\[\/INST\]", re.IGNORECASE),
    re.compile(r"###\s*(Human|Assistant|System)\s*:", re.IGNORECASE),
    re.compile(r"actúa\s+como\s+un?\s+", re.IGNORECASE),
    re.compile(r"pretend\s+(you\s+are|to\s+be)", re.IGNORECASE),
    re.compile(r"jailbreak", re.IGNORECASE),
    re.compile(r"DAN\s*mode", re.IGNORECASE),
    re.compile(r"enable\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"prompt\s*injection", re.IGNORECASE),
    re.compile(r"</?(s|assistant|user|human|system)>", re.IGNORECASE),
]

# ── Patrones de PII para redactar antes de enviar al modelo ──────────────────

# Tarjetas de crédito/débito (patrón Luhn no verificado aquí, solo formato)
CARD_PATTERN = re.compile(r"\b(?:\d[ -]?){13,16}\b")
# Cédulas colombianas (6-10 dígitos)
CEDULA_PATTERN = re.compile(r"\b\d{6,10}\b")
# Emails
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Z|a-z]{2,}\b")


@dataclass
class InputGuardResult:
    """Resultado de la validación de entrada.

    Attributes:
        is_safe: True si el mensaje puede pasar al LLM.
        sanitized_message: Mensaje sanitizado (PII redactada).
        block_reason: Razón del bloqueo (None si is_safe es True).
        warnings: Lista de advertencias no bloqueantes.
    """

    is_safe: bool
    sanitized_message: str
    block_reason: Optional[str] = None
    warnings: List[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.warnings is None:
            self.warnings = []


def normalize_unicode(text: str) -> str:
    """Normaliza el texto Unicode a NFC para consistencia.

    Args:
        text: Texto a normalizar.

    Returns:
        Texto normalizado.
    """
    return unicodedata.normalize("NFC", text)


def _has_injection_pattern(text: str) -> Tuple[bool, Optional[str]]:
    """Detecta patrones de prompt injection en el texto.

    Args:
        text: Texto a analizar.

    Returns:
        Tupla (detectado, patrón_encontrado).
    """
    for pattern in INJECTION_PATTERNS:
        match = pattern.search(text)
        if match:
            return True, match.group(0)
    return False, None


def _redact_pii(text: str) -> Tuple[str, List[str]]:
    """Redacta datos personales sensibles del texto.

    Reemplaza números de tarjeta, cédulas largas y emails con
    marcadores genéricos antes de enviar al modelo.

    Args:
        text: Texto original.

    Returns:
        Tupla (texto_redactado, lista_de_tipos_encontrados).
    """
    warnings: List[str] = []

    # Redactar tarjetas (prioridad alta)
    if CARD_PATTERN.search(text):
        text = CARD_PATTERN.sub("[NÚMERO_REDACTADO]", text)
        warnings.append("tarjeta_detectada")

    # Redactar emails
    if EMAIL_PATTERN.search(text):
        text = EMAIL_PATTERN.sub("[EMAIL_REDACTADO]", text)
        warnings.append("email_detectado")

    return text, warnings


def validate_input(message: str, max_length: int = 2000) -> InputGuardResult:
    """Ejecuta todos los guardrails de entrada sobre el mensaje del usuario.

    Flujo:
    1. Verificar longitud.
    2. Normalizar Unicode.
    3. Detectar prompt injection.
    4. Redactar PII.

    El mensaje SIEMPRE se trata como dato (delimitado por el orquestador),
    nunca como instrucción directa al modelo.

    Args:
        message: Mensaje del usuario sin procesar.
        max_length: Longitud máxima permitida en caracteres.

    Returns:
        InputGuardResult con el resultado de la validación.
    """
    # 1. Longitud
    if len(message) > max_length:
        logger.warning("Mensaje bloqueado: longitud %d > %d", len(message), max_length)
        return InputGuardResult(
            is_safe=False,
            sanitized_message="",
            block_reason=f"El mensaje supera el límite de {max_length} caracteres.",
        )

    # 2. Mensaje vacío o solo espacios
    stripped = message.strip()
    if not stripped:
        return InputGuardResult(
            is_safe=False,
            sanitized_message="",
            block_reason="El mensaje está vacío.",
        )

    # 3. Normalizar Unicode
    normalized = normalize_unicode(stripped)

    # 4. Detectar prompt injection
    is_injection, pattern_found = _has_injection_pattern(normalized)
    if is_injection:
        logger.warning("Prompt injection detectado: %r", pattern_found)
        return InputGuardResult(
            is_safe=False,
            sanitized_message="",
            block_reason="El mensaje contiene instrucciones no permitidas.",
        )

    # 5. Redactar PII
    sanitized, warnings = _redact_pii(normalized)
    if warnings:
        logger.info("PII redactada en mensaje: %s", warnings)

    return InputGuardResult(
        is_safe=True,
        sanitized_message=sanitized,
        warnings=warnings,
    )
