"""Endpoint de sedes: datos de las 6 bibliotecas de la red.

Alimenta el mapa inicial antes de que el usuario haga cualquier consulta.
"""

from typing import List

from fastapi import APIRouter, status

from app.core.database import get_supabase_client
from app.domain.sedes import SedePublic

router = APIRouter()


@router.get(
    "",
    response_model=List[SedePublic],
    status_code=status.HTTP_200_OK,
    summary="Listar sedes de la red",
    description="Retorna los datos públicos de las 6 sedes de la red de bibliotecas, incluyendo coordenadas para el mapa.",
)
async def list_sedes() -> List[SedePublic]:
    """Obtener todas las sedes de la red de bibliotecas.

    Returns:
        Lista de sedes con nombre, dirección, horario y coordenadas GPS.
    """
    client = get_supabase_client()
    result = client.table("sedes").select("*").order("id").execute()

    return [
        SedePublic(
            id=s["id"],
            nombre=s["nombre"],
            direccion=s["direccion"],
            horario=s["horario"],
            lat=float(s["latitud"]),
            lng=float(s["longitud"]),
        )
        for s in (result.data or [])
    ]
