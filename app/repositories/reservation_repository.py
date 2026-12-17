"""Repositorio de reservas: confirmación humana y ciclo de vida del préstamo.

Flujo (simulado, pero con los mismos plazos del ``reglamento.md``):

1. El agente crea un ``pending_action`` (``proponer_reserva``).
2. El usuario lo confirma desde la UI -> ``confirm_reservation`` crea la reserva
   en estado ``reservada`` y aparta un ejemplar (``prestado``).
3. Desde Mi Estantería el usuario simula ``recoger`` (``en_prestamo``,
   15 días) y ``devolver`` (``devuelta``, el ejemplar vuelve a ``disponible``).

Una reserva sin recoger en 3 días pasa a ``vencida`` y libera el ejemplar.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status

from app.core.database import get_supabase_client
from app.core.logging import get_logger
from app.domain.reservations import ShelfItem

logger = get_logger(__name__)

RECOGIDA_DIAS = 3  # Reglamento: se guarda 3 días en la sede
PRESTAMO_DIAS = 15  # Reglamento: cada préstamo dura 15 días calendario

_TRANSICIONES: Dict[str, Dict[str, str]] = {
    # accion -> {estado_actual: estado_nuevo}
    "recoger": {"reservada": "en_prestamo"},
    "devolver": {"en_prestamo": "devuelta"},
    "cancelar": {"reservada": "cancelada"},
}


def _now() -> datetime:
    """Fecha/hora actual en UTC."""
    return datetime.now(timezone.utc)


def _liberar_ejemplar(client: Any, ejemplar_id: Optional[int]) -> None:
    """Marca un ejemplar como disponible de nuevo."""
    if not ejemplar_id:
        return
    client.table("ejemplares").update(
        {"estado": "disponible", "fecha_devolucion": None}
    ).eq("id", ejemplar_id).execute()


def _otorgar_insignia(client: Any, user_id: str, badge_id: str) -> None:
    """Otorga una insignia del Pasaporte Lector (idempotente)."""
    try:
        client.table("user_badges").upsert(
            {"user_id": user_id, "badge_id": badge_id},
            on_conflict="user_id,badge_id",
        ).execute()
    except Exception as exc:  # pragma: no cover - la insignia es secundaria
        logger.error("No se pudo otorgar la insignia %s: %s", badge_id, exc)


async def confirm_reservation(
    pending_id: str,
    user_id: str,
) -> Dict[str, Any]:
    """Confirma una reserva pendiente y la persiste en ``reservations``.

    Verifica que el ``pending_action`` exista, pertenezca al usuario y no haya
    expirado; luego aparta un ejemplar disponible de la sede elegida.

    Args:
        pending_id: UUID del pending_action.
        user_id: UUID del usuario (del JWT).

    Returns:
        Dict con el resultado: status, reservation_id, libro_titulo, etc.
    """
    client = get_supabase_client()

    result = (
        client.table("pending_actions")
        .select("*")
        .eq("id", pending_id)
        .eq("user_id", user_id)
        .eq("status", "pending")
        .limit(1)
        .execute()
    )

    if not result.data:
        return {"status": "expirada", "mensaje": "La acción no existe o no te pertenece."}

    action = result.data[0]

    expires_at = datetime.fromisoformat(action["expires_at"].replace("Z", "+00:00"))
    if _now() > expires_at:
        client.table("pending_actions").update({"status": "expirada"}).eq("id", pending_id).execute()
        return {"status": "expirada", "mensaje": "La propuesta expiró (10 min). Pídeme la reserva de nuevo."}

    payload = action.get("payload", {})
    libro_titulo = payload.get("libro_titulo", "")
    sede_nombre = payload.get("sede_nombre", "")
    libro_id = payload.get("libro_id")
    sede_id = payload.get("sede_id")

    # Apartar un ejemplar disponible (revalidar: pudo cambiar tras la propuesta)
    ejemplar = (
        client.table("ejemplares")
        .select("id")
        .eq("libro_id", libro_id)
        .eq("sede_id", sede_id)
        .eq("estado", "disponible")
        .limit(1)
        .execute()
    ).data
    if not ejemplar:
        client.table("pending_actions").update({"status": "cancelada"}).eq("id", pending_id).execute()
        return {
            "status": "cancelada",
            "libro_titulo": libro_titulo,
            "sede_nombre": sede_nombre,
            "mensaje": "Ya no hay un ejemplar disponible en esa sede. Pídeme buscar otra sede.",
        }
    ejemplar_id = ejemplar[0]["id"]

    fecha_limite = _now() + timedelta(days=RECOGIDA_DIAS)
    # El ejemplar queda apartado; volvería a estar libre tras recoger + préstamo
    client.table("ejemplares").update({
        "estado": "prestado",
        "fecha_devolucion": (fecha_limite + timedelta(days=PRESTAMO_DIAS)).date().isoformat(),
    }).eq("id", ejemplar_id).eq("estado", "disponible").execute()

    reservation_id = str(uuid.uuid4())
    client.table("reservations").insert({
        "id": reservation_id,
        "user_id": user_id,
        "libro_id": libro_id,
        "sede_id": sede_id,
        "ejemplar_id": ejemplar_id,
        "libro_titulo": libro_titulo,
        "sede_nombre": sede_nombre,
        "status": "reservada",
        "fecha_limite_recogida": fecha_limite.isoformat(),
        "created_at": _now().isoformat(),
    }).execute()

    client.table("pending_actions").update({"status": "confirmada"}).eq("id", pending_id).execute()
    _otorgar_insignia(client, user_id, "primera_reserva")

    sede_row = (
        client.table("sedes").select("direccion").eq("id", sede_id).limit(1).execute()
    ).data
    sede_direccion = sede_row[0]["direccion"] if sede_row else None

    logger.info(
        "Reserva confirmada: id=%s libro=%r sede=%r user=%s",
        reservation_id, libro_titulo, sede_nombre, user_id,
    )

    return {
        "status": "confirmada",
        "reservation_id": reservation_id,
        "libro_titulo": libro_titulo,
        "sede_nombre": sede_nombre,
        "sede_direccion": sede_direccion,
        "fecha_limite_recogida": fecha_limite.isoformat(),
        "mensaje": (
            f"Tu reserva de «{libro_titulo}» en {sede_nombre} quedó confirmada. "
            f"Tienes {RECOGIDA_DIAS} días para recogerlo."
        ),
    }


async def cancel_reservation(pending_id: str, user_id: str) -> Dict[str, Any]:
    """Cancela una reserva pendiente de confirmación (no crea nada).

    Args:
        pending_id: UUID del pending_action.
        user_id: UUID del usuario.

    Returns:
        Dict con el resultado.
    """
    client = get_supabase_client()
    result = (
        client.table("pending_actions")
        .select("payload")
        .eq("id", pending_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not result.data:
        return {"status": "cancelada", "mensaje": "La acción no fue encontrada."}

    client.table("pending_actions").update({"status": "cancelada"}).eq("id", pending_id).execute()

    payload = result.data[0].get("payload", {})
    return {
        "status": "cancelada",
        "libro_titulo": payload.get("libro_titulo", ""),
        "sede_nombre": payload.get("sede_nombre", ""),
        "mensaje": "Reserva cancelada correctamente.",
    }


def _expirar_reservas_vencidas(client: Any, user_id: str) -> None:
    """Pasa a ``vencida`` las reservas sin recoger tras el plazo y libera su ejemplar."""
    vencidas = (
        client.table("reservations")
        .select("id, ejemplar_id")
        .eq("user_id", user_id)
        .eq("status", "reservada")
        .lt("fecha_limite_recogida", _now().isoformat())
        .execute()
    ).data or []
    for row in vencidas:
        client.table("reservations").update(
            {"status": "vencida", "updated_at": _now().isoformat()}
        ).eq("id", row["id"]).execute()
        _liberar_ejemplar(client, row.get("ejemplar_id"))


async def get_user_shelf(user_id: str) -> List[Dict[str, Any]]:
    """Obtiene todas las reservas del usuario para Mi Estantería.

    Incluye el autor y la dirección de la sede (enriquecidos) y todos los
    estados del ciclo de vida (reservada, en_prestamo, devuelta, ...).

    Args:
        user_id: UUID del usuario.

    Returns:
        Lista de reservas, de la más reciente a la más antigua.
    """
    client = get_supabase_client()
    _expirar_reservas_vencidas(client, user_id)

    rows = (
        client.table("reservations")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    ).data or []
    return _enriquecer(client, rows)


def _enriquecer(client: Any, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Agrega ``autor`` y ``sede_direccion`` a las filas de reservas."""
    if not rows:
        return rows
    libro_ids = list({r["libro_id"] for r in rows if r.get("libro_id")})
    sede_ids = list({r["sede_id"] for r in rows if r.get("sede_id")})
    autores = {
        l["id"]: l["autor"]
        for l in (client.table("libros").select("id, autor").in_("id", libro_ids).execute().data or [])
    } if libro_ids else {}
    direcciones = {
        s["id"]: s["direccion"]
        for s in (client.table("sedes").select("id, direccion").in_("id", sede_ids).execute().data or [])
    } if sede_ids else {}

    for r in rows:
        r["autor"] = autores.get(r.get("libro_id"), "")
        r["sede_direccion"] = direcciones.get(r.get("sede_id"))
    return rows


def shelf_item_from_row(r: Dict[str, Any]) -> ShelfItem:
    """Convierte una fila de ``reservations`` (enriquecida) en ``ShelfItem``."""
    return ShelfItem(
        reservation_id=r["id"],
        libro_id=r.get("libro_id") or 0,
        titulo=r.get("libro_titulo", ""),
        autor=r.get("autor", ""),
        sede_nombre=r.get("sede_nombre", ""),
        sede_direccion=r.get("sede_direccion"),
        status=r.get("status", "reservada"),
        fecha_reserva=r.get("created_at"),
        fecha_limite=r.get("fecha_limite_recogida"),
        fecha_recogida=r.get("fecha_recogida"),
        fecha_limite_devolucion=r.get("fecha_limite_devolucion"),
        fecha_devuelta=r.get("fecha_devuelta"),
    )


async def update_reservation_status(
    reservation_id: str,
    user_id: str,
    accion: str,
) -> Dict[str, Any]:
    """Aplica una transición simulada (recoger, devolver, cancelar).

    Args:
        reservation_id: UUID de la reserva.
        user_id: UUID del usuario dueño (del JWT).
        accion: 'recoger', 'devolver' o 'cancelar'.

    Returns:
        La fila actualizada de ``reservations`` (con ``autor`` y ``sede_direccion``).

    Raises:
        HTTPException: 404 si no existe / no es del usuario; 409 si la
            transición no es válida desde el estado actual.
    """
    client = get_supabase_client()
    _expirar_reservas_vencidas(client, user_id)

    rows = (
        client.table("reservations")
        .select("*")
        .eq("id", reservation_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    ).data
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reserva no encontrada.")

    reserva = rows[0]
    nuevo_estado = _TRANSICIONES.get(accion, {}).get(reserva["status"])
    if not nuevo_estado:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"No puedes «{accion}» una reserva en estado «{reserva['status']}».",
        )

    ahora = _now()
    cambios: Dict[str, Any] = {"status": nuevo_estado, "updated_at": ahora.isoformat()}

    if nuevo_estado == "en_prestamo":
        limite = ahora + timedelta(days=PRESTAMO_DIAS)
        cambios["fecha_recogida"] = ahora.isoformat()
        cambios["fecha_limite_devolucion"] = limite.isoformat()
        if reserva.get("ejemplar_id"):
            client.table("ejemplares").update(
                {"fecha_devolucion": limite.date().isoformat()}
            ).eq("id", reserva["ejemplar_id"]).execute()
    elif nuevo_estado == "devuelta":
        cambios["fecha_devuelta"] = ahora.isoformat()
        _liberar_ejemplar(client, reserva.get("ejemplar_id"))
    elif nuevo_estado == "cancelada":
        _liberar_ejemplar(client, reserva.get("ejemplar_id"))

    client.table("reservations").update(cambios).eq("id", reservation_id).execute()
    logger.info("Reserva %s: %s -> %s", reservation_id, reserva["status"], nuevo_estado)
    return _enriquecer(client, [{**reserva, **cambios}])[0]
