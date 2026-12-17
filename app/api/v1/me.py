"""Endpoints del perfil del usuario autenticado.

Incluye Mi Estantería, Pasaporte Lector y el derecho de supresión (Habeas Data).
"""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import CurrentUserID
from app.domain.reservations import ShelfItem
from app.domain.sedes import PassportResponse, BadgeItem
from app.repositories.reservation_repository import get_user_shelf, shelf_item_from_row
from app.repositories.user_repository import delete_user_data
from app.core.database import get_supabase_client
from app.core.logging import get_logger

router = APIRouter()
logger = get_logger(__name__)

# ── Definición de insignias disponibles ───────────────────────────────────────

ALL_BADGES = [
    BadgeItem(
        badge_id="primera_reserva",
        nombre="Primera reserva",
        descripcion="Confirmaste tu primera reserva de libro.",
        icono="bookmark",
    ),
    BadgeItem(
        badge_id="explorador_generos",
        nombre="Explorador de géneros",
        descripcion="Consultaste libros de 3 géneros distintos.",
        icono="compass",
    ),
    BadgeItem(
        badge_id="lector_latinoamericano",
        nombre="Lector latinoamericano",
        descripcion="Exploraste la literatura latinoamericana del catálogo.",
        icono="globe",
    ),
    BadgeItem(
        badge_id="test_completado",
        nombre="¿Qué leo hoy?",
        descripcion="Completaste el test lector.",
        icono="star",
    ),
]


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
    obtained_badges = {b["badge_id"]: b["created_at"] for b in (badges_result.data or [])}

    # Enriquecer las definiciones con la fecha de obtención
    badges_response: List[BadgeItem] = []
    for badge in ALL_BADGES:
        b = badge.model_copy()
        b.obtenida_at = obtained_badges.get(badge.badge_id)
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
