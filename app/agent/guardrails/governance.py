"""Guardrails de gobernanza: registro de auditoría y cumplimiento.

Registra en Supabase cada evento relevante de guardrail para:
- Auditoría de seguridad.
- Cumplimiento de la Ley 1581 de 2012 (Habeas Data).
- Monitoreo y mejora continua del sistema.

La tabla audit_events guarda: tipo de evento, user_id (si disponible),
mensaje abreviado (sin PII), acción tomada y timestamp.
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)


async def log_audit_event(
    event_type: str,
    details: Dict[str, Any],
    user_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
) -> None:
    """Registra un evento de auditoría en Supabase.

    Los eventos de auditoría no deben contener PII. Los mensajes
    se truncan a 200 caracteres para el log.

    Args:
        event_type: Tipo de evento (ej: 'input_blocked', 'output_pii_detected').
        details: Detalles del evento (sin PII).
        user_id: UUID del usuario (opcional).
        conversation_id: UUID de la conversación (opcional).
    """
    try:
        client = get_supabase_client()
        client.table("audit_events").insert({
            "event_type": event_type,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "details": json.dumps(details, ensure_ascii=False, default=str)[:2000],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as exc:
        # El fallo de auditoría no debe interrumpir la respuesta al usuario
        logger.error("Error al registrar evento de auditoría: %s", exc)


def check_data_retention(created_at_iso: str, retention_days: int) -> bool:
    """Verifica si un registro supera el período de retención.

    Args:
        created_at_iso: Timestamp ISO del registro.
        retention_days: Días máximos de retención configurados.

    Returns:
        True si el registro debe ser eliminado.
    """
    try:
        created = datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
        age_days = (datetime.now(timezone.utc) - created).days
        return age_days > retention_days
    except (ValueError, TypeError):
        return False


SAFE_RESPONSE_BLOCKED = (
    "Lo siento, no puedo procesar ese mensaje. "
    "Por favor intenta con una pregunta sobre el catálogo de libros o el reglamento de préstamo."
)

SAFE_RESPONSE_OUT_OF_SCOPE = (
    "Esa pregunta está fuera de lo que puedo atender aquí. "
    "Soy Biblio: te ayudo con el **catálogo y el reglamento de la red** (datos de nuestra base), "
    "y también con **dudas literarias** sobre autores, obras y lectura. "
    "¿Buscamos un libro o te cuento sobre algún tema del mundo literario?"
)
