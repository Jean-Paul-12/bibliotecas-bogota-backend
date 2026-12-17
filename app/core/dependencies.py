"""Dependencias reutilizables de FastAPI (inyección de dependencias)."""

from typing import Annotated, Tuple

from fastapi import Depends, Header, HTTPException, status

from app.repositories.user_repository import find_user_by_email


async def get_current_user_id(
    x_user_email: Annotated[str | None, Header(alias="X-User-Email")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> str:
    """Valida la sesión del usuario por correo (y opcionalmente UUID).

    El frontend envía el correo y el user_id tras login/registro.
    El backend comprueba que coincidan con la base de datos.

    Args:
        x_user_email: Correo del usuario.
        x_user_id: UUID opcional para validación cruzada.

    Returns:
        UUID del usuario autenticado.

    Raises:
        HTTPException: 401 si falta correo o no hay usuario válido.
    """
    if not x_user_email or not x_user_email.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo de sesión requerido (X-User-Email).",
        )

    email = x_user_email.lower().strip()
    user = await find_user_by_email(email)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No hay una cuenta con ese correo.",
        )

    user_id = str(user["id"])
    if x_user_id and x_user_id.strip() and x_user_id.strip() != user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no coincide con el correo.",
        )

    return user_id


CurrentUserID = Annotated[str, Depends(get_current_user_id)]


async def get_current_user_full(
    x_user_email: Annotated[str | None, Header(alias="X-User-Email")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> Tuple[str, str]:
    """Igual que get_current_user_id pero también devuelve el nombre del usuario.

    Returns:
        Tupla (user_id, nombre) del usuario autenticado.
    """
    if not x_user_email or not x_user_email.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo de sesión requerido (X-User-Email).",
        )

    email = x_user_email.lower().strip()
    user = await find_user_by_email(email)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No hay una cuenta con ese correo.",
        )

    user_id = str(user["id"])
    if x_user_id and x_user_id.strip() and x_user_id.strip() != user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no coincide con el correo.",
        )

    nombre = user.get("nombre", "").strip() or "lector"
    return user_id, nombre


CurrentUserFull = Annotated[Tuple[str, str], Depends(get_current_user_full)]