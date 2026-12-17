"""Tool: sede_mas_cercana — Calcula la sede con ejemplar disponible más cercana.

Usa la fórmula de Haversine para calcular la distancia en línea recta
entre la ubicación del usuario y cada sede que tenga el libro disponible.

No usa servicios externos de mapas; solo cálculo geométrico puro.
"""

import math
from typing import Any, Dict, List, Optional

from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calcula la distancia entre dos puntos GPS en kilómetros.

    Implementa la fórmula de Haversine para esferas perfectas.
    La precisión es suficiente para distancias urbanas (<50 km).

    Args:
        lat1: Latitud del punto 1 en grados decimales.
        lng1: Longitud del punto 1 en grados decimales.
        lat2: Latitud del punto 2 en grados decimales.
        lng2: Longitud del punto 2 en grados decimales.

    Returns:
        Distancia en kilómetros.
    """
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_KM * c


async def sede_mas_cercana(
    libro_id: int,
    lat: float,
    lng: float,
) -> Dict[str, Any]:
    """Encuentra la sede más cercana al usuario que tenga el libro disponible.

    Args:
        libro_id: ID del libro buscado.
        lat: Latitud del usuario.
        lng: Longitud del usuario.

    Returns:
        Dict con 'sede_cercana' (datos de la sede + distancia) y
        'todas_disponibles' (lista de sedes disponibles ordenadas por distancia).
    """
    client = get_supabase_client()

    # Obtener sedes con el libro disponible
    result = (
        client.table("ejemplares")
        .select("*, sedes(id, nombre, direccion, horario, latitud, longitud)")
        .eq("libro_id", libro_id)
        .eq("estado", "disponible")
        .execute()
    )

    if not result.data:
        logger.info("No hay ejemplares disponibles de libro_id=%d", libro_id)
        return {"sede_cercana": None, "todas_disponibles": []}

    # Calcular distancia a cada sede disponible
    sedes_con_distancia: List[Dict[str, Any]] = []
    seen_sede_ids = set()

    for ej in result.data:
        sede_data = ej.get("sedes", {}) or {}
        sede_id = sede_data.get("id")

        if not sede_id or sede_id in seen_sede_ids:
            continue
        seen_sede_ids.add(sede_id)

        sede_lat = float(sede_data.get("latitud", 0))
        sede_lng = float(sede_data.get("longitud", 0))
        distancia = haversine_km(lat, lng, sede_lat, sede_lng)

        sedes_con_distancia.append({
            "id": sede_id,
            "nombre": sede_data.get("nombre", ""),
            "direccion": sede_data.get("direccion", ""),
            "horario": sede_data.get("horario", ""),
            "lat": sede_lat,
            "lng": sede_lng,
            "distancia_km": round(distancia, 2),
            "tiene_disponible": True,
        })

    # Ordenar por distancia
    sedes_con_distancia.sort(key=lambda s: s["distancia_km"])

    sede_cercana = sedes_con_distancia[0] if sedes_con_distancia else None

    if sede_cercana:
        logger.info(
            "Sede más cercana para libro_id=%d: %s (%.2f km)",
            libro_id, sede_cercana["nombre"], sede_cercana["distancia_km"]
        )

    return {
        "sede_cercana": sede_cercana,
        "todas_disponibles": sedes_con_distancia,
    }
