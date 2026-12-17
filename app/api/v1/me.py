"""Endpoints del perfil del usuario autenticado.

Incluye Mi Estantería, Pasaporte Lector y el derecho de supresión (Habeas Data).
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import CurrentUserID
from app.domain.reservations import ShelfItem
from app.domain.sedes import PassportResponse, BadgeItem
from app.repositories.reservation_repository import get_user_shelf, shelf_item_from_row
from app.services.badges import ALL_BADGES, otorgar_insignia
from app.repositories.user_repository import delete_user_data
from app.core.database import get_supabase_client
from app.core.logging import get_logger

router = APIRouter()
logger = get_logger(__name__)


@router.get(
    "/shelf",
    response_model=List[ShelfItem],
    summary="Mi Estantería: reservas activas",
    description=(
        "Retorna las reservas del usuario con su estado: reservada, en_prestamo, "
        "devuelta, cancelada o vencida."
    ),
)
async def get_shelf(user_id: CurrentUserID) -> List[ShelfItem]:
    """Obtener la estantería personal del usuario.

    Args:
        user_id: UUID del usuario (del JWT).

    Returns:
        Lista de reservas con su estado en el ciclo de vida.
    """
    reservations = await get_user_shelf(user_id)
    return [shelf_item_from_row(r) for r in reservations]


@router.get(
    "/passport",
    response_model=PassportResponse,
    summary="Pasaporte Lector",
    description="Retorna las insignias obtenidas y disponibles del pasaporte lector.",
)
async def get_passport(user_id: CurrentUserID) -> PassportResponse:
    """Obtener el pasaporte lector del usuario.

    Args:
        user_id: UUID del usuario.

    Returns:
        PassportResponse con insignias y sedes visitadas.
    """
    client = get_supabase_client()

    # Obtener insignias obtenidas
    badges_result = (
        client.table("user_badges")
        .select("*")
        .eq("user_id", user_id)
        .execute()
    )
    obtained_rows = {b["badge_id"]: b for b in (badges_result.data or [])}

    # Enriquecer las definiciones con la fecha de obtención y si es nueva
    badges_response: List[BadgeItem] = []
    for badge in ALL_BADGES:
        b = badge.model_copy()
        row = obtained_rows.get(badge.badge_id)
        if row:
            b.obtenida_at = row["created_at"]
            b.nueva = not row.get("vista", True)
        badges_response.append(b)

    # Sedes visitadas (sedes donde se han recogido libros)
    sedes_result = (
        client.table("reservations")
        .select("sede_id")
        .eq("user_id", user_id)
        .in_("status", ["en_prestamo", "devuelta"])
        .execute()
    )
    sedes_visitadas = list({r["sede_id"] for r in (sedes_result.data or []) if r.get("sede_id")})

    # Total de reservas (sin contar las canceladas)
    total_result = (
        client.table("reservations")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .neq("status", "cancelada")
        .execute()
    )

    return PassportResponse(
        badges=badges_response,
        sedes_visitadas=sedes_visitadas,
        total_reservas=total_result.count or 0,
    )


@router.post(
    "/passport/vistas",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Marcar las insignias nuevas como vistas",
    description="Se llama al cerrar la felicitación; apaga la notificación del icono.",
)
async def mark_badges_seen(user_id: CurrentUserID) -> None:
    """Marca como vistas todas las insignias pendientes de felicitación.

    Args:
        user_id: UUID del usuario autenticado.
    """
    client = get_supabase_client()
    (
        client.table("user_badges")
        .update({"vista": True})
        .eq("user_id", user_id)
        .eq("vista", False)
        .execute()
    )


@router.post(
    "/quiz/completado",
    summary="Registrar que el usuario completó el test «¿Qué leo hoy?»",
    description="Otorga la insignia `test_completado` (idempotente).",
)
async def quiz_completed(user_id: CurrentUserID) -> dict:
    """Otorga la insignia del test lector.

    Args:
        user_id: UUID del usuario autenticado.

    Returns:
        ``{"nueva": True}`` si la insignia se otorgó ahora.
    """
    client = get_supabase_client()
    return {"nueva": otorgar_insignia(client, user_id, "test_completado")}


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar mis datos (Habeas Data - derecho de supresión)",
    description=(
        "Elimina todos los datos personales del usuario conforme al artículo 8 "
        "de la Ley 1581 de 2012 (derecho de supresión). "
        "Esta operación es irreversible."
    ),
)
async def delete_me(user_id: CurrentUserID) -> None:
    """Eliminar todos los datos del usuario autenticado.

    Args:
        user_id: UUID del usuario (del JWT).

    Raises:
        HTTPException: 500 si la eliminación falla.
    """
    success = await delete_user_data(user_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo completar la eliminación de datos. Contacta al responsable.",
        )
