"""Modelos Pydantic para autenticación y gestión de usuarios.

Autenticación sin contraseña: el correo es el identificador único.
La sesión se valida en el backend con cabeceras (correo + user_id), sin JWT propio.
"""

import re
from typing import List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class CheckEmailRequest(BaseModel):
    """Solicitud para saber si un correo ya está registrado."""

    email: EmailStr = Field(description="Correo electrónico a verificar.")


class CheckEmailResponse(BaseModel):
    """Indica si el correo existe en el sistema."""

    exists: bool = Field(description="True si ya hay un usuario con ese correo.")
    email: str = Field(description="Correo normalizado.")


class LoginRequest(BaseModel):
    """Inicio de sesión solo con correo (usuario ya registrado)."""

    email: EmailStr = Field(description="Correo del usuario registrado.")


class RegisterRequest(BaseModel):
    """Registro de un usuario nuevo."""

    email: EmailStr = Field(description="Correo electrónico (único).")
    nombre: str = Field(min_length=2, max_length=80, description="Nombre de pila.")
    apellido: str = Field(min_length=2, max_length=80, description="Apellido.")
    acepta_habeas_data: Literal[True] = Field(
        description=(
            "Autorización explícita de tratamiento de datos personales "
            "conforme a la Ley 1581 de 2012."
        )
    )

    @field_validator("nombre", "apellido")
    @classmethod
    def sanitize_name(cls, v: str) -> str:
        """Elimina caracteres no permitidos en nombres."""
        if not re.fullmatch(r"[A-Za-záéíóúÁÉÍÓÚüÜñÑ' \-]+", v.strip()):
            raise ValueError("El nombre solo puede contener letras y espacios.")
        return v.strip()


class SessionResponse(BaseModel):
    """Respuesta de login o registro (sin token JWT)."""

    is_new: bool = Field(description="True si el usuario acaba de registrarse.")
    user_id: str = Field(description="UUID del usuario.")
    email: str = Field(description="Correo del usuario.")
    nombre: str = Field(description="Nombre del usuario.")
    ultimo_libro: Optional[str] = Field(
        default=None, description="Último libro consultado (usuarios que regresan)."
    )
    conversation_count: int = Field(
        default=0, description="Número de conversaciones previas."
    )


class UserProfile(BaseModel):
    """Perfil de preferencias literarias del usuario."""

    user_id: str
    generos_favoritos: List[str] = Field(default_factory=list)
    autores_favoritos: List[str] = Field(default_factory=list)
    libros_consultados: List[int] = Field(default_factory=list)
    resumen_conversaciones: Optional[str] = None