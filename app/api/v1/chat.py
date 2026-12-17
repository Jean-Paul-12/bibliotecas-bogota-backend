"""Endpoint principal de chat: procesa un turno de conversación.

Recibe el mensaje del usuario y devuelve la respuesta completa del agente,
incluyendo intención, datos estructurados y texto en lenguaje natural.
"""

from fastapi import APIRouter, HTTPException, status
from openai import APIStatusError

from app.agent.orchestrator import run_turn
from app.core.config import get_settings
from app.core.dependencies import CurrentUserFull
from app.core.logging import get_logger
from app.domain.chat import AgentResponse, ChatRequest

logger = get_logger(__name__)
settings = get_settings()

router = APIRouter()


@router.post(
    "",
    response_model=AgentResponse,
    status_code=status.HTTP_200_OK,
    summary="Enviar mensaje al agente",
    description=(
        "Procesa un turno de conversación. El agente clasifica la intención, "
        "consulta las tools deterministas (catálogo, disponibilidad, reglamento) "
        "y devuelve una respuesta JSON estructurada."
    ),
    responses={
        200: {"description": "Respuesta del agente procesada exitosamente."},
        401: {"description": "Sesión inválida o faltante."},
        422: {"description": "Mensaje vacío o demasiado largo."},
    },
)
async def send_message(
    body: ChatRequest,
    user_ctx: CurrentUserFull,
) -> AgentResponse:
    """Procesar un mensaje del usuario.

    Args:
        body: Mensaje, conversation_id y ubicación opcional.
        user_ctx: Tupla (user_id, nombre) del usuario autenticado.

    Returns:
        AgentResponse con la respuesta completa del agente.
    """
    user_id, user_name = user_ctx
    location = None
    if body.location:
        location = {"lat": body.location.lat, "lng": body.location.lng}

    try:
        return await run_turn(
            user_message=body.message,
            user_id=user_id,
            user_name=user_name,
            conversation_id=body.conversation_id,
            location=location,
        )
    except APIStatusError as exc:
        logger.exception(
            "OpenAI falló en /chat (modelo=%s, status=%s): %s",
            settings.openai_model,
            exc.status_code,
            exc.message,
        )
        if exc.status_code == 401:
            motivo = "La OPENAI_API_KEY es inválida o no está configurada."
        elif exc.status_code == 429:
            motivo = "Se agotó la cuota o el límite de peticiones de la API de OpenAI."
        elif exc.status_code in (400, 403, 404):
            motivo = (
                f"El modelo «{settings.openai_model}» no existe, no está disponible "
                "para tu cuenta o rechazó los parámetros. Revisa OPENAI_MODEL."
            )
        else:
            motivo = "OpenAI no respondió correctamente. Intenta de nuevo en unos minutos."
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"{motivo} (OpenAI status {exc.status_code})",
        ) from exc
