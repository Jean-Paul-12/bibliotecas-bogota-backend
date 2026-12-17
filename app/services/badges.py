"""Pasaporte Lector: definición de insignias y reglas deterministas para otorgarlas.

Las insignias nunca las decide el LLM: se otorgan aquí a partir de datos de
Supabase (perfil, reservas, test lector).

Reglas:

- ``primera_reserva``: el usuario confirma su primera reserva.
- ``explorador_generos``: entre los libros que se le mostraron hay al menos
  3 géneros distintos.
- ``lector_latinoamericano``: entre los libros que se le mostraron hay al
  menos 3 de autores latinoamericanos del catálogo.
- ``test_completado``: completa el test lector «¿Qué leo hoy?».
"""

from typing import Any, List

from app.core.logging import get_logger
from app.domain.sedes import BadgeItem

logger = get_logger(__name__)

MIN_GENEROS = 3
MIN_LIBROS_LATAM = 3

# Autores latinoamericanos presentes en el catálogo (libros.csv).
AUTORES_LATAM = frozenset(
    {
        "Gabriel García Márquez",
        "José Eustasio Rivera",
        "Jorge Isaacs",
        "Laura Restrepo",
        "Héctor Abad Faciolince",
        "Álvaro Cepeda Samudio",
        "Jorge Franco",
        "Evelio Rosero",
        "Juan Rulfo",
        "Jorge Luis Borges",
        "Julio Cortázar",
        "Mario Vargas Llosa",
        "Isabel Allende",
        "Ernesto Sabato",
    }
)

ALL_BADGES: List[BadgeItem] = [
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


def otorgar_insignia(client: Any, user_id: str, badge_id: str) -> bool:
    """Otorga una insignia si el usuario aún no la tiene (idempotente).

    Args:
        client: Cliente Supabase.
        user_id: UUID del usuario.
        badge_id: Identificador de la insignia.

    Returns:
        True si se otorgó ahora; False si ya la tenía o hubo un error.
    """
    try:
        existente = (
            client.table("user_badges")
            .select("badge_id")
            .eq("user_id", user_id)
            .eq("badge_id", badge_id)
            .execute()
        )
        if existente.data:
            return False
        client.table("user_badges").insert(
            {"user_id": user_id, "badge_id": badge_id, "vista": False}
        ).execute()
        logger.info("Insignia %s otorgada a %s", badge_id, user_id)
        return True
    except Exception as exc:  # la insignia es secundaria: nunca rompe el flujo
        logger.error("No se pudo otorgar la insignia %s: %s", badge_id, exc)
        return False


def calcular_insignias_consulta(libros: List[dict]) -> List[str]:
    """Decide qué insignias de consulta corresponden a un conjunto de libros.

    Args:
        libros: Filas de ``libros`` (con ``genero`` y ``autor``) consultados.

    Returns:
        IDs de insignias cuya condición se cumple con esos libros.
    """
    ganadas: List[str] = []
    generos = {str(libro.get("genero", "")).strip().lower() for libro in libros}
    generos.discard("")
    if len(generos) >= MIN_GENEROS:
        ganadas.append("explorador_generos")

    latam = [libro for libro in libros if libro.get("autor") in AUTORES_LATAM]
    if len(latam) >= MIN_LIBROS_LATAM:
        ganadas.append("lector_latinoamericano")
    return ganadas


def evaluar_insignias_consulta(client: Any, user_id: str) -> List[str]:
    """Evalúa y otorga las insignias de consulta según el perfil del usuario.

    Usa ``user_profile.libros_consultados`` (libros que el agente le ha mostrado).

    Args:
        client: Cliente Supabase.
        user_id: UUID del usuario.

    Returns:
        IDs de las insignias otorgadas en esta evaluación.
    """
    try:
        perfil = (
            client.table("user_profile")
            .select("libros_consultados")
            .eq("user_id", user_id)
            .execute()
        )
        ids = (perfil.data[0].get("libros_consultados") if perfil.data else None) or []
        if not ids:
            return []
        libros = (
            client.table("libros").select("id, autor, genero").in_("id", ids).execute()
        ).data or []
        nuevas = []
        for badge_id in calcular_insignias_consulta(libros):
            if otorgar_insignia(client, user_id, badge_id):
                nuevas.append(badge_id)
        return nuevas
    except Exception as exc:
        logger.error("Error evaluando insignias de consulta: %s", exc)
        return []
