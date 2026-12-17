"""Tool: proponer_reserva — Crea una reserva pendiente de aprobación humana.

IMPORTANTE: Esta tool NO guarda la reserva. Solo crea un 'pending_action'
en Supabase que vence a los 10 minutos. El usuario debe confirmar desde la UI
presionando el botón "Confirmar reserva" para que se persista.

Esto implementa el patrón Human-in-the-Loop (HITL) requerido por el
guardrail de acciones (actions.py).
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
import uuid

from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)

PENDING_ACTION_EXPIRE_MINUTES = 10
MAX_LIBROS_ACTIVOS = 3  # Reglamento: hasta 3 libros al mismo tiempo
ESTADOS_ACTIVOS = ("reservada", "en_prestamo")


async def proponer_reserva(
    libro_id: int,
    sede_id: int,
    user_id: str,
) -> Dict[str, Any]:
    """Crea un pending_action para una reserva pendiente de confirmación.

    El agente llama a esta tool cuando el usuario quiere reservar un libro.
    La reserva NO se persiste hasta que el usuario confirme desde la UI.

    Args:
        libro_id: ID del libro a reservar.
        sede_id: ID de la sede donde se recoge.
        user_id: UUID del usuario que solicita la reserva.

    Returns:
        Dict con 'pending_id', 'libro_titulo', 'sede_nombre' y 'expires_at'.
    """
    client = get_supabase_client()

    # Verificar que el libro existe
    libro_result = client.table("libros").select("id, titulo").eq("id", libro_id).execute()
    if not libro_result.data:
        return {"error": f"El libro con ID {libro_id} no existe en el catálogo."}

    # Verificar que la sede existe
    sede_result = client.table("sedes").select("id, nombre").eq("id", sede_id).execute()
    if not sede_result.data:
        return {"error": f"La sede con ID {sede_id} no existe."}

    # Reglas del reglamento: sin duplicados y máximo 3 libros al mismo tiempo
    activas = (
        client.table("reservations")
        .select("libro_id")
        .eq("user_id", user_id)
        .in_("status", list(ESTADOS_ACTIVOS))
        .execute()
    ).data or []
    if any(r.get("libro_id") == libro_id for r in activas):
        return {
            "error": "ya_reservado",
            "libro_titulo": libro_result.data[0]["titulo"],
            "sede_nombre": sede_result.data[0]["nombre"],
        }
    if len(activas) >= MAX_LIBROS_ACTIVOS:
        return {
            "error": "limite_libros",
            "libro_titulo": libro_result.data[0]["titulo"],
            "sede_nombre": sede_result.data[0]["nombre"],
        }

    # Verificar disponibilidad
    ej_result = (
        client.table("ejemplares")
        .select("id, estado")
        .eq("libro_id", libro_id)
        .eq("sede_id", sede_id)
        .eq("estado", "disponible")
        .limit(1)
        .execute()
    )

    if not ej_result.data:
        return {
            "error": "No hay ejemplares disponibles de ese libro en esa sede.",
            "libro_titulo": libro_result.data[0]["titulo"],
            "sede_nombre": sede_result.data[0]["nombre"],
        }

    libro = libro_result.data[0]
    sede = sede_result.data[0]
    pending_id = str(uuid.uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=PENDING_ACTION_EXPIRE_MINUTES)

    # Crear el pending_action en Supabase
    client.table("pending_actions").insert({
        "id": pending_id,
        "user_id": user_id,
        "tipo": "reserva",
        "payload": {
            "libro_id": libro_id,
            "sede_id": sede_id,
            "libro_titulo": libro["titulo"],
            "sede_nombre": sede["nombre"],
        },
        "expires_at": expires_at.isoformat(),
        "status": "pending",
    }).execute()

    logger.info(
        "pending_action creado: id=%s libro=%r sede=%r",
        pending_id, libro["titulo"], sede["nombre"]
    )

    return {
        "pending_id": pending_id,
        "libro_id": libro_id,
        "sede_id": sede_id,
        "libro_titulo": libro["titulo"],
        "sede_nombre": sede["nombre"],
        "expires_at": expires_at.isoformat(),
    }
