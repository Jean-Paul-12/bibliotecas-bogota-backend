"""Tool: disponibilidad — Consulta el estado de los ejemplares de un libro.

Realiza un join de la tabla ejemplares con sedes para devolver
la disponibilidad en cada sede de la red.
"""

from typing import Any, Dict, List

from app.core.database import get_supabase_client
from app.core.logging import get_logger
from app.services.reserva_fechas import hoy_bogota, ventana_ocupada

logger = get_logger(__name__)


def _ocupacion_hoy(client, libro_id: int) -> Dict[int, int]:
    """Cuántas reservas activas de la app cubren el día de hoy, por sede."""
    hoy = hoy_bogota()
    try:
        rows = (
            client.table("reservations")
            .select(
                "sede_id, status, fecha_limite_recogida, "
                "fecha_recogida, fecha_limite_devolucion"
            )
            .eq("libro_id", libro_id)
            .in_("status", ["reservada", "en_prestamo"])
            .execute()
        ).data or []
    except Exception as exc:
        logger.error("No se pudo leer la ocupación de reservas: %s", exc)
        return {}
    conteo: Dict[int, int] = {}
    for row in rows:
        ventana = ventana_ocupada(row)
        sede_id = row.get("sede_id")
        if not ventana or not sede_id:
            continue
        if ventana[0] <= hoy <= ventana[1]:
            conteo[int(sede_id)] = conteo.get(int(sede_id), 0) + 1
    return conteo


async def disponibilidad(libro_id: int) -> Dict[str, Any]:
    """Consulta la disponibilidad de un libro en todas las sedes.

    Args:
        libro_id: ID del libro a consultar.

    Returns:
        Dict con 'libro' (datos del libro) y 'ejemplares' (lista de
        disponibilidad por sede).
    """
    client = get_supabase_client()

    # Verificar que el libro existe
    libro_result = client.table("libros").select("*").eq("id", libro_id).execute()
    if not libro_result.data:
        logger.warning("Libro no encontrado: id=%d", libro_id)
        return {"libro": None, "ejemplares": []}

    libro = libro_result.data[0]

    # Obtener ejemplares con datos de sede (join manual)
    ejemplares_result = (
        client.table("ejemplares")
        .select("*, sedes(id, nombre, direccion, horario, latitud, longitud)")
        .eq("libro_id", libro_id)
        .execute()
    )

    ejemplares = []
    sedes_mapa_by_id: Dict[int, Dict[str, Any]] = {}
    ocupacion = _ocupacion_hoy(client, libro_id)

    for ej in (ejemplares_result.data or []):
        sede_data = ej.get("sedes", {}) or {}
        sede_id = int(sede_data.get("id") or 0)
        disponible = ej.get("estado") == "disponible"
        # Una reserva de la app para hoy (o un préstamo que cubre hoy) ocupa la copia
        # aunque el ejemplar todavía figure disponible hasta que se recoja.
        sede_ocupada = ocupacion.get(sede_id, 0)
        if disponible and sede_ocupada > 0:
            libres_sede = sum(
                1
                for otro in (ejemplares_result.data or [])
                if int((otro.get("sedes") or {}).get("id") or 0) == sede_id
                and otro.get("estado") == "disponible"
            )
            if sede_ocupada >= libres_sede:
                disponible = False
        item = {
            "sede": sede_data.get("nombre", "Sede desconocida"),
            "sede_id": sede_id,
            "estado": "disponible" if disponible else "prestado",
            "fecha_devolucion": ej.get("fecha_devolucion"),
            "direccion": sede_data.get("direccion", ""),
            "horario": sede_data.get("horario", ""),
        }
        ejemplares.append(item)

        if sede_id and sede_id not in sedes_mapa_by_id:
            sedes_mapa_by_id[sede_id] = {
                "id": sede_id,
                "nombre": sede_data.get("nombre", ""),
                "direccion": sede_data.get("direccion", ""),
                "horario": sede_data.get("horario", ""),
                "lat": float(sede_data.get("latitud", 0)),
                "lng": float(sede_data.get("longitud", 0)),
                "tiene_disponible": disponible,
            }
        elif sede_id and disponible:
            sedes_mapa_by_id[sede_id]["tiene_disponible"] = True

    sedes_mapa = list(sedes_mapa_by_id.values())

    logger.info(
        "disponibilidad: libro_id=%d -> %d ejemplares", libro_id, len(ejemplares)
    )
    return {
        "libro": libro,
        "ejemplares": ejemplares,
        "sedes_mapa": sedes_mapa,
    }
