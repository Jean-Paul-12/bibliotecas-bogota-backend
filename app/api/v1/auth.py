"""Autenticación por correo: verificación, registro e inicio de sesión."""

from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.domain.auth import (
    CheckEmailRequest,
    CheckEmailResponse,
    LoginRequest,
    RegisterRequest,
    SessionResponse,
)
from app.repositories.user_repository import (
    count_conversations,
    create_user,
    find_user_by_email,
    get_user_last_book,
)

router = APIRouter()
settings = get_settings()


def _normalize_email(email: str) -> str:
    return email.lower().strip()


@router.post(
    "/check-email",
    response_model=CheckEmailResponse,
    summary="Comprobar si el correo está registrado",
)
async def check_email(body: CheckEmailRequest) -> CheckEmailResponse:
    """Indica si el correo ya tiene cuenta (login) o es nuevo (registro)."""
    email = _normalize_email(str(body.email))
    exists = await find_user_by_email(email) is not None
    return CheckEmailResponse(exists=exists, email=email)


@router.post(
    "/login",
    response_model=SessionResponse,
    summary="Iniciar sesión con correo",
)
async def login(body: LoginRequest) -> SessionResponse:
    """Inicia sesión si el correo ya está registrado."""
    email = _normalize_email(str(body.email))
    user = await find_user_by_email(email)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No encontramos una cuenta con ese correo. Regístrate primero.",
        )

    user_id = str(user["id"])
    return SessionResponse(
        is_new=False,
        user_id=user_id,
        email=email,
        nombre=user["nombre"],
        ultimo_libro=await get_user_last_book(user_id),
        conversation_count=await count_conversations(user_id),
    )


@router.post(
    "/register",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar usuario nuevo",
)
async def register(request: Request, body: RegisterRequest) -> SessionResponse:
    """Crea una cuenta nueva; el correo no puede estar duplicado."""
    email = _normalize_email(str(body.email))
    if await find_user_by_email(email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este correo ya está registrado. Usa inicio de sesión.",
        )

    ip_address = request.client.host if request.client else None
    new_user = await create_user(
        email=email,
        nombre=body.nombre,
        apellido=body.apellido,
        consent_version=settings.consent_version,
        ip_address=ip_address,
    )
    user_id = str(new_user["id"])

    return SessionResponse(
        is_new=True,
        user_id=user_id,
        email=email,
        nombre=new_user["nombre"],
        ultimo_libro=None,
        conversation_count=0,
    )