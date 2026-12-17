"""Tool: listar_sedes_mapa — Todas las sedes con coordenadas para el mapa del chat."""

from typing import Any, Dict, List, Optional

from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)


async def listar_sedes_mapa(nombre_parcial: Optional[str] = None) -> List[Dict[str, Any]]:
    """Devuelve las sedes de la red con lat/lng para renderizar en el mapa.

    Args:
        nombre_parcial: Si se indica, filtra sedes cuyo nombre contenga este texto.

    Returns:
        Lista de sedes con id, nombre, dirección, horario y coordenadas.
    """
    client = get_supabase_client()
    result = client.table("sedes").select(
        "id, nombre, direccion, horario, latitud, longitud"
    ).execute()

    sedes: List[Dict[str, Any]] = []
    filtro = (nombre_parcial or "").lower().strip()

    for row in result.data or []:
        nombre = row.get("nombre", "")
        if filtro and filtro not in nombre.lower():
            continue
        lat = float(row.get("latitud") or 0)
        lng = float(row.get("longitud") or 0)
        if lat == 0 and lng == 0:
            continue
        sedes.append({
            "id": row["id"],
            "nombre": nombre,
            "direccion": row.get("direccion", ""),
            "horario": row.get("horario", ""),
            "lat": lat,
            "lng": lng,
            "tiene_disponible": True,
        })

    logger.info("listar_sedes_mapa: %d sedes (filtro=%r)", len(sedes), nombre_parcial)
    return sedes