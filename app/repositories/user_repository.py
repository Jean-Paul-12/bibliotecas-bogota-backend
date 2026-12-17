"""Repositorio de usuarios: operaciones de lectura/escritura en Supabase.

Encapsula todas las queries relacionadas con la tabla users y user_profile.
El consentimiento Habeas Data se guarda con versión e IP para auditoría.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional
import uuid

from app.core.database import get_supabase_client
from app.core.logging import get_logger

logger = get_logger(__name__)


async def find_user_by_email_and_phone(
    email: str, celular: str
) -> Optional[Dict[str, Any]]:
    """Busca un usuario por email y celular.

    Ambos deben coincidir para identificar al usuario que regresa,
    evitando que alguien use solo el email de otro usuario.

    Args:
        email: Correo electrónico del usuario.
        celular: Número de celular del usuario.

    Returns:
        Datos del usuario o None si no existe.
    """
    client = get_supabase_client()
    result = (
        client.table("users")
        .select("*")
        .eq("email", email.lower().strip())
        .eq("celular", celular)
        .limit(1)
        .execute()
    )
    return result.data[0] if result.data else None


async def find_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Busca un usuario solo por email.

    Args:
        email: Correo electrónico a buscar.

    Returns:
        Datos del usuario o None.
    """
    client = get_supabase_client()
    result = (
        client.table("users")
        .select("*")
        .eq("email", email.lower().strip())
        .limit(1)
        .execute()
    )
    return result.data[0] if result.data else None


async def create_user(
    email: str,
    nombre: str,
    apellido: str,
    consent_version: str,
    ip_address: Optional[str] = None,
    celular: Optional[str] = None,
) -> Dict[str, Any]:
    """Crea un nuevo usuario con consentimiento Habeas Data registrado.

    Args:
        email: Correo electrónico (único).
        nombre: Nombre de pila.
        apellido: Apellido.
        celular: Celular opcional (legacy).
        consent_version: Versión de la política de privacidad aceptada.
        ip_address: IP de origen para auditoría del consentimiento.

    Returns:
        Usuario creado con su UUID.
    """
    client = get_supabase_client()
    user_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    result = client.table("users").insert({
        "id": user_id,
        "email": email.lower().strip(),
        "nombre": nombre.strip(),
        "apellido": apellido.strip(),
        "celular": celular or "",
        "consent_at": now,
        "consent_version": consent_version,
        "consent_ip": ip_address,
        "created_at": now,
    }).execute()

    logger.info("Usuario creado: id=%s email=%s", user_id, email)
    return result.data[0]


async def get_resumen_conversaciones(user_id: str) -> Optional[str]:
    """Obtiene el resumen compacto de conversaciones previas del usuario."""
    client = get_supabase_client()
    result = (
        client.table("user_profile")
        .select("resumen_conversaciones")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not result.data:
        return None
    return result.data[0].get("resumen_conversaciones") or None


async def append_resumen_conversaciones(user_id: str, new_line: str) -> None:
    """Anexa una línea al resumen de memoria del usuario."""
    from app.agent.conversation_memory import merge_resumen

    client = get_supabase_client()
    existing = await get_resumen_conversaciones(user_id)
    merged = merge_resumen(existing, new_line)

    profile = (
        client.table("user_profile")
        .select("user_id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    now = datetime.now(timezone.utc).isoformat()
    if profile.data:
        client.table("user_profile").update({
            "resumen_conversaciones": merged,
            "updated_at": now,
        }).eq("user_id", user_id).execute()
    else:
        client.table("user_profile").insert({
            "user_id": user_id,
            "resumen_conversaciones": merged,
            "updated_at": now,
        }).execute()


async def get_user_last_book(user_id: str) -> Optional[str]:
    """Obtiene el último libro consultado por el usuario.

    Args:
        user_id: UUID del usuario.

    Returns:
        Título del último libro consultado o None.
    """
    client = get_supabase_client()
    profile_result = (
        client.table("user_profile")
        .select("libros_consultados")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not profile_result.data:
        return None

    libros_ids = profile_result.data[0].get("libros_consultados", [])
    if not libros_ids:
        return None

    # Obtener el último libro consultado
    libro_result = (
        client.table("libros")
        .select("titulo")
        .eq("id", libros_ids[-1])
        .limit(1)
        .execute()
    )
    return libro_result.data[0]["titulo"] if libro_result.data else None


async def count_conversations(user_id: str) -> int:
    """Cuenta las conversaciones previas del usuario.

    Args:
        user_id: UUID del usuario.

    Returns:
        Número de conversaciones.
    """
    client = get_supabase_client()
    result = (
        client.table("conversations")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .execute()
    )
    return result.count or 0


async def delete_user_data(user_id: str) -> bool:
    """Elimina todos los datos personales del usuario (derecho de supresión).

    Implementa el derecho de supresión de la Ley 1581 de 2012.
    Elimina en cascada: mensajes, conversaciones, perfil y usuario.

    Args:
        user_id: UUID del usuario a eliminar.

    Returns:
        True si la eliminación fue exitosa.
    """
    client = get_supabase_client()
    try:
        # Las FK con ON DELETE CASCADE se encargan de las tablas relacionadas
        client.table("users").delete().eq("id", user_id).execute()
        logger.info("Datos eliminados para user_id=%s (Habeas Data - supresión)", user_id)
        return True
    except Exception as exc:
        logger.error("Error eliminando datos de user_id=%s: %s", user_id, exc)
        return False
