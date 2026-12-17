"""Modelos Pydantic para sedes de la red de bibliotecas."""

from pydantic import BaseModel, Field


class SedePublic(BaseModel):
    """Datos públicos de una sede de biblioteca.

    Attributes:
        id: Identificador de la sede.
        nombre: Nombre de la sede.
        direccion: Dirección física.
        horario: Horario de atención.
        lat: Latitud para el mapa.
        lng: Longitud para el mapa.
    """

    id: int = Field(description="ID de la sede.")
    nombre: str = Field(description="Nombre de la sede.")
    direccion: str = Field(description="Dirección física.")
    horario: str = Field(description="Horario de atención.")
    lat: float = Field(description="Latitud.")
    lng: float = Field(description="Longitud.")


class BadgeItem(BaseModel):
    """Insignia del pasaporte lector.

    Attributes:
        badge_id: Identificador de la insignia.
        nombre: Nombre de la insignia.
        descripcion: Descripción de cómo se obtiene.
        icono: Nombre del icono SVG.
        obtenida_at: Fecha en que se obtuvo (None si no se ha obtenido).
        nueva: True si se obtuvo y el usuario aún no vio la felicitación.
    """

    badge_id: str
    nombre: str
    descripcion: str
    icono: str
    obtenida_at: str | None = None
    nueva: bool = False


class PassportResponse(BaseModel):
    """Pasaporte lector completo del usuario.

    Attributes:
        badges: Insignias obtenidas y disponibles.
        sedes_visitadas: IDs de sedes donde se han recogido libros.
        total_reservas: Total de reservas confirmadas.
    """

    badges: list[BadgeItem]
    sedes_visitadas: list[int]
    total_reservas: int
