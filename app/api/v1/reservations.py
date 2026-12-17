"""Endpoints de reservas: confirmar o cancelar acciones pendientes (HITL).

La confirmación humana es el mecanismo de seguridad que impide que el agente
reserve libros sin el consentimiento explícito del usuario.
"""

from fastapi import APIRouter, Depends, status

from app.core.dependencies import CurrentUserID
from app.domain.reservations import ReservaAccionRequest, ReservationResponse, ShelfItem
from app.repositories.reservation_repository import (
    cancel_reservation,
    confirm_reservation,
    shelf_item_from_row,
    update_reservation_status,
)

router = APIRouter()


@router.post(
    "/{pending_id}/confirm",
    response_model=ReservationResponse,
    status_code=status.HTTP_200_OK,
    summary="Confirmar reserva pendiente",
    description=(
        "Confirma un pending_action de tipo 'reserva'. "
        "El pending_action vence a los 10 minutos. "
        "Solo el usuario dueño (JWT) puede confirmar."
    ),
)
async def confirm(
    pending_id: str,
    user_id: CurrentUserID,
) -> ReservationResponse:
    """Confirmar una reserva pendiente.

    Args:
        pending_id: UUID del pending_action.
        user_id: UUID del usuario (del JWT).

    Returns:
        ReservationResponse con el resultado.
    """
    result = await confirm_reservation(pending_id, user_id)
    return ReservationResponse(
        reservation_id=result.get("reservation_id"),
        status=result["status"],
        libro_titulo=result.get("libro_titulo", ""),
        sede_nombre=result.get("sede_nombre", ""),
        sede_direccion=result.get("sede_direccion"),
        fecha_limite_recogida=result.get("fecha_limite_recogida"),
        mensaje=result["mensaje"],
    )


@router.post(
    "/{pending_id}/cancel",
    response_model=ReservationResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancelar reserva pendiente",
    description="Cancela un pending_action. El usuario no reserva el libro.",
)
async def cancel(
    pending_id: str,
    user_id: CurrentUserID,
) -> ReservationResponse:
    """Cancelar una reserva pendiente.

    Args:
        pending_id: UUID del pending_action.
        user_id: UUID del usuario (del JWT).

    Returns:
        ReservationResponse con status='cancelada'.
    """
    result = await cancel_reservation(pending_id, user_id)
    return ReservationResponse(
        status=result["status"],
        libro_titulo=result.get("libro_titulo", ""),
        sede_nombre=result.get("sede_nombre", ""),
        mensaje=result["mensaje"],
    )


@router.post(
    "/{reservation_id}/estado",
    response_model=ShelfItem,
    status_code=status.HTTP_200_OK,
    summary="Simular recogida, devolución o cancelación",
    description=(
        "Mueve una reserva por su ciclo de vida: 'recoger' (reservada -> en_prestamo, "
        "15 días), 'devolver' (en_prestamo -> devuelta) o 'cancelar' (reservada -> "
        "cancelada). Solo el dueño (JWT) puede hacerlo."
    ),
)
async def change_status(
    reservation_id: str,
    body: ReservaAccionRequest,
    user_id: CurrentUserID,
) -> ShelfItem:
    """Aplicar una transición de estado a una reserva del usuario.

    Args:
        reservation_id: UUID de la reserva.
        body: Acción a aplicar.
        user_id: UUID del usuario (del JWT).

    Returns:
        La reserva actualizada como ``ShelfItem``.
    """
    updated = await update_reservation_status(reservation_id, user_id, body.accion)
    return shelf_item_from_row(updated)
