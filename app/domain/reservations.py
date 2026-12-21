"""Modelos Pydantic para reservas y acciones pendientes.

Las reservas siempre requieren confirmación humana (Human-in-the-Loop).
El agente propone, el usuario confirma con un botón en la UI.

Ciclo de vida de una reserva (Mi Estantería)::

    reservada --recoger--> en_prestamo --devolver--> devuelta
        |  \\--(3 días sin recoger)--> vencida
        \\--cancelar--> cancelada
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field

ReservaStatus = Literal["reservada", "en_prestamo", "devuelta", "cancelada", "vencida"]
"""Estados posibles de una reserva ya confirmada."""

ReservaAccion = Literal["recoger", "devolver", "cancelar"]
"""Transiciones que el usuario puede simular desde Mi Estantería."""


class ReservationConfirmRequest(BaseModel):
    """Payload para confirmar una reserva pendiente.

    Attributes:
        fecha_recogida: Día en que la persona recogerá el libro (YYYY-MM-DD).
        conversation_id: Conversación donde dejar el mensaje de confirmación.
    """

    fecha_recogida: str = Field(description="Fecha de recogida (YYYY-MM-DD).")
    conversation_id: Optional[str] = Field(
        default=None, description="Conversación activa, para guardar la confirmación."
    )
    acepta_devolucion_anticipada: bool = Field(
        default=False,
        description="True si la persona acepta devolver antes de 15 días por otra reserva.",
    )


class ReservaReagendarRequest(BaseModel):
    """Nueva fecha de recogida de una reserva que aún no se ha retirado."""

    fecha_recogida: str = Field(description="Nueva fecha de recogida (YYYY-MM-DD).")
    acepta_devolucion_anticipada: bool = Field(
        default=False,
        description="True si acepta devolver antes de 15 días por otra reserva.",
    )


class ReservationResponse(BaseModel):
    """Respuesta tras confirmar o cancelar una reserva pendiente.

    Attributes:
        reservation_id: UUID de la reserva creada (solo en confirmación).
        status: Estado resultante de la operación.
        libro_titulo: Título del libro reservado.
        sede_nombre: Sede donde se reservó.
        sede_direccion: Dirección de la sede (para el recordatorio de calendario).
        fecha_limite_recogida: Fecha límite para recoger el libro (ISO).
        mensaje: Mensaje informativo para el usuario.
    """

    reservation_id: Optional[str] = Field(
        default=None, description="UUID de la reserva creada."
    )
    status: Literal["confirmada", "cancelada", "expirada", "conflicto", "requiere_aceptacion"] = Field(
        description="Estado resultante."
    )
    libro_titulo: str = Field(description="Título del libro.")
    sede_nombre: str = Field(description="Sede de recogida.")
    sede_direccion: Optional[str] = Field(
        default=None, description="Dirección de la sede de recogida."
    )
    fecha_limite_recogida: Optional[str] = Field(
        default=None, description="Fecha límite de recogida (ISO)."
    )
    fecha_recogida: Optional[str] = Field(
        default=None, description="Día elegido para recoger (YYYY-MM-DD)."
    )
    fecha_devolucion_prevista: Optional[str] = Field(
        default=None, description="Último día para devolver (YYYY-MM-DD)."
    )
    mensaje: str = Field(description="Mensaje informativo.")


class ReservaAccionRequest(BaseModel):
    """Transición de estado de una reserva simulada desde Mi Estantería.

    Attributes:
        accion: 'recoger' (pasa a en_prestamo), 'devolver' (pasa a devuelta)
            o 'cancelar' (solo si aún está reservada).
    """

    accion: ReservaAccion = Field(description="Transición a aplicar.")


class ShelfItem(BaseModel):
    """Ítem en la estantería personal del usuario.

    Attributes:
        reservation_id: UUID de la reserva.
        libro_id: ID del libro.
        titulo: Título del libro.
        autor: Autor del libro.
        sede_nombre: Sede de recogida.
        sede_direccion: Dirección de la sede (para calendario).
        status: Estado de la reserva.
        fecha_reserva: Cuándo se confirmó la reserva.
        fecha_limite: Fecha límite para recoger el libro.
        fecha_recogida: Cuándo se recogió (si ya está en préstamo).
        fecha_limite_devolucion: Fecha límite para devolver (15 días tras recoger).
        fecha_devuelta: Cuándo se devolvió.
    """

    reservation_id: str
    libro_id: int
    titulo: str
    autor: str
    sede_nombre: str
    sede_direccion: Optional[str] = None
    status: str
    fecha_reserva: Optional[str] = None
    fecha_limite: Optional[str] = None
    fecha_recogida_programada: Optional[str] = None
    fecha_recogida: Optional[str] = None
    fecha_limite_devolucion: Optional[str] = None
    fecha_devuelta: Optional[str] = None
