"""Cliente Supabase compartido para toda la aplicación.

Usa la service-role key que otorga acceso completo al esquema.
Esta clave NUNCA debe exponerse al frontend o al cliente.
"""

from functools import lru_cache

from supabase import Client, create_client


@lru_cache
def get_supabase_client() -> Client:
    """Retorna el cliente Supabase singleton.

    Inicializa el cliente con la service-role key que tiene privilegios
    de administración. Se cachea para reutilizar la conexión.

    Returns:
        Cliente Supabase autenticado con service-role.
    """
    from app.core.config import get_settings
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_service_role_key)
