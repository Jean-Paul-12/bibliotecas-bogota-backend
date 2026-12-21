"""Fechas de reserva y choques entre usuarios.

Una reserva ocupa el ejemplar de esa sede desde el día de recogida hasta
el día de devolución. El préstamo normal es de 15 días. Si otra persona
ya tiene el libro más adelante, se puede reservar solo si quien pide
acepta devolverlo antes de esa otra reserva. El mismo día de recogida
no se comparte.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, Optional
from zoneinfo import ZoneInfo

BOGOTA = ZoneInfo("America/Bogota")
PRESTAMO_DIAS = 15
MAX_DIAS_ADELANTE = 30

_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def hoy_bogota() -> date:
    """Fecha de hoy en Bogotá."""
    return datetime.now(BOGOTA).date()


def fecha_larga(valor: date) -> str:
    """Fecha en español, por ejemplo «9 de enero de 2027»."""
    return f"{valor.day} de {_MESES[valor.month - 1]} de {valor.year}"


def devolucion_prevista(recogida: date) -> date:
    """Último día para devolver: 15 días calendario después de la recogida."""
    return recogida + timedelta(days=PRESTAMO_DIAS)


def validar_fecha_recogida(recogida: date, hoy: Optional[date] = None) -> Optional[str]:
    """Devuelve un mensaje de error si la fecha no se puede reservar."""
    hoy = hoy or hoy_bogota()
    if recogida < hoy:
        return "La fecha de recogida no puede ser anterior a hoy."
    if recogida > hoy + timedelta(days=MAX_DIAS_ADELANTE):
        return f"Solo puedes reservar con hasta {MAX_DIAS_ADELANTE} días de anticipación."
    return None


def fecha_bogota(valor: Any) -> Optional[date]:
    """Día calendario en Bogotá.

    Una fecha sola (``YYYY-MM-DD``) se toma tal cual. Un instante se convierte
    a hora de Bogotá: el fin del día 23:59 queda en UTC al día siguiente, y
    cortar los primeros 10 caracteres adelantaría la fecha.
    """
    if not valor:
        return None
    if isinstance(valor, datetime):
        instante = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
        return instante.astimezone(BOGOTA).date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    if len(texto) == 10:
        try:
            return date.fromisoformat(texto)
        except ValueError:
            return None
    try:
        instante = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return None
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    return instante.astimezone(BOGOTA).date()


def _como_fecha(valor: Any) -> Optional[date]:
    return fecha_bogota(valor)


def ventana_ocupada(reserva: Dict[str, Any]) -> Optional[tuple[date, date]]:
    """Intervalo [inicio, fin] en que una reserva activa ocupa el ejemplar."""
    estado = reserva.get("status")
    if estado == "reservada":
        inicio = _como_fecha(reserva.get("fecha_recogida_programada")) or _como_fecha(
            reserva.get("fecha_limite_recogida")
        )
        if not inicio:
            return None
        fin = _como_fecha(reserva.get("fecha_limite_devolucion")) or devolucion_prevista(inicio)
        return inicio, fin
    if estado == "en_prestamo":
        inicio = _como_fecha(reserva.get("fecha_recogida")) or _como_fecha(
            reserva.get("fecha_recogida_programada")
        )
        fin = _como_fecha(reserva.get("fecha_limite_devolucion"))
        if not inicio or not fin:
            return None
        return inicio, fin
    return None


def se_cruzan(a_inicio: date, a_fin: date, b_inicio: date, b_fin: date) -> bool:
    """True si dos intervalos de fechas se solapan."""
    return a_inicio <= b_fin and b_inicio <= a_fin


def _ventanas(
    reservas: Iterable[Dict[str, Any]],
    prestamos_ajenos: Iterable[tuple[date, date]],
    excluir_id: Optional[str] = None,
) -> list[tuple[date, date]]:
    """Ventanas en que cada copia de la sede ya está comprometida."""
    ventanas = list(prestamos_ajenos)
    for reserva in reservas:
        if excluir_id and reserva.get("id") == excluir_id:
            continue
        ventana = ventana_ocupada(reserva)
        if ventana:
            ventanas.append(ventana)
    return ventanas


@dataclass(frozen=True)
class PlanPrestamo:
    """Resultado de mirar si una fecha de recogida se puede reservar."""

    posible: bool
    devolucion: Optional[date]
    anticipada: bool
    ocupada_desde: Optional[date]


def plan_prestamo(
    recogida: date,
    reservas: Iterable[Dict[str, Any]],
    ejemplares_totales: int,
    prestamos_ajenos: Iterable[tuple[date, date]] = (),
    excluir_id: Optional[str] = None,
) -> PlanPrestamo:
    """Calcula hasta qué día se puede prestar el libro si se recoge en ``recogida``.

    Si el día de recogida ya está ocupado, no hay reserva posible. Si el día
    está libre pero los 15 días se cruzan con una reserva posterior, el
    préstamo se acorta hasta el día anterior a esa reserva.
    """
    if ejemplares_totales <= 0:
        return PlanPrestamo(False, None, False, recogida)

    ventanas = _ventanas(reservas, prestamos_ajenos, excluir_id)
    horizonte = devolucion_prevista(recogida)
    ultimo: Optional[date] = None
    dia = recogida
    while dia <= horizonte:
        ocupados = sum(1 for inicio, fin in ventanas if inicio <= dia <= fin)
        if ocupados >= ejemplares_totales:
            break
        ultimo = dia
        dia += timedelta(days=1)

    if ultimo is None:
        cubren = [inicio for inicio, fin in ventanas if inicio <= recogida <= fin]
        ocupada = min(cubren) if cubren else recogida
        return PlanPrestamo(False, None, False, ocupada)

    return PlanPrestamo(True, ultimo, ultimo < horizonte, None)


def hay_choque(
    recogida: date,
    reservas: Iterable[Dict[str, Any]],
    ejemplares_totales: int,
    ejemplares_prestados_ajenos: int,
    excluir_id: Optional[str] = None,
) -> bool:
    """True si el día de recogida ya no tiene un ejemplar libre en esa sede."""
    prestamos = [(date.min, date.max)] * max(ejemplares_prestados_ajenos, 0)
    return not plan_prestamo(
        recogida, reservas, ejemplares_totales, prestamos, excluir_id
    ).posible


def mensaje_choque(titulo: str, sede: str, recogida: date, ocupada_desde: Optional[date] = None) -> str:
    """Aviso cuando el libro ya está reservado para el día pedido."""
    fecha_reserva = ocupada_desde or recogida
    return (
        f"«{titulo}» en {sede} ya se encuentra reservado para el "
        f"{fecha_larga(fecha_reserva)}. No puedo reservarlo para el "
        f"{fecha_larga(recogida)} mientras esa reserva siga activa. "
        "Puedes elegir otra sede, u otra fecha, o esperar a que la otra "
        "persona cancele o reagende."
    )


def mensaje_devolucion_anticipada(
    titulo: str,
    sede: str,
    recogida: date,
    devolucion: date,
) -> str:
    """Aviso cuando hay que devolver antes de los 15 días."""
    siguiente = devolucion + timedelta(days=1)
    return (
        f"«{titulo}» en {sede} ya está reservado a partir del {fecha_larga(siguiente)}. "
        f"Si lo recoges el {fecha_larga(recogida)}, no tendrás los 15 días completos: "
        f"debes devolverlo a más tardar el {fecha_larga(devolucion)}, antes de esa otra reserva. "
        "¿Aceptas reservarlo con esa fecha de devolución?"
    )


def mensaje_confirmacion(
    titulo: str,
    sede: str,
    recogida: date,
    devolucion: Optional[date] = None,
) -> str:
    """Confirmación, recordatorio del reglamento y fecha máxima de devolución."""
    devolucion = devolucion or devolucion_prevista(recogida)
    anticipada = devolucion < devolucion_prevista(recogida)
    cierre = (
        f"Según la fecha de la reserva, debes regresarlo a más tardar el "
        f"{fecha_larga(devolucion)}"
    )
    if anticipada:
        cierre += ", porque hay otra reserva después y aceptaste devolverlo antes de los 15 días."
    else:
        cierre += ", cuando se cumplen los 15 días máximos de préstamo."
    return (
        f"Tu reserva de «{titulo}» quedó confirmada. "
        f"Recógela en {sede} el {fecha_larga(recogida)}.\n\n"
        "Te recuerdo el reglamento por última vez:\n"
        "- Puedes tener hasta 3 libros al mismo tiempo.\n"
        "- Cada préstamo dura 15 días calendario.\n"
        "- Si no recoges el libro el día de la reserva, la reserva vence.\n"
        "- Cada día de retraso genera una multa de $1.000 por libro.\n"
        "- Puedes devolverlo en cualquier sede de la red.\n\n"
        f"{cierre}"
    )
