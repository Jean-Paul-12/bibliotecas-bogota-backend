"""Tool: disponibilidad — Consulta el estado de los ejemplares de un libro.

Realiza un join de la tabla ejemplares con sedes para devolver
la disponibilidad en cada sede de la red.
"""

from typing import Any, Dict, List

from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)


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

    for ej in (ejemplares_result.data or []):
        sede_data = ej.get("sedes", {}) or {}
        sede_id = int(sede_data.get("id") or 0)
        disponible = ej.get("estado") == "disponible"
        item = {
            "sede": sede_data.get("nombre", "Sede desconocida"),
            "sede_id": sede_id,
            "estado": ej.get("estado", "desconocido"),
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
