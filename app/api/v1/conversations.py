"""Endpoints de conversaciones: historial y mensajes.

Permite al frontend mostrar el panel lateral de conversaciones previas
y recuperar el historial de mensajes de una conversación específica.
"""

from typing import List

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import get_supabase_client
from app.core.dependencies import CurrentUserID
from app.domain.chat import ConversationSummary, MessageRecord

router = APIRouter()


@router.get(
    "",
    response_model=List[ConversationSummary],
    summary="Listar conversaciones del usuario",
    description="Retorna el historial de conversaciones del usuario autenticado, ordenado por fecha descendente.",
)
async def list_conversations(user_id: CurrentUserID) -> List[ConversationSummary]:
    """Listar todas las conversaciones del usuario.

    Args:
        user_id: UUID del usuario (del JWT).

    Returns:
        Lista de conversaciones con resumen.
    """
    client = get_supabase_client()
    result = (
        client.table("conversations")
        .select("id, titulo, created_at")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    )

    conversations = []
    for conv in (result.data or []):
        # Contar mensajes
        msg_count_result = (
            client.table("messages")
            .select("id", count="exact")
            .eq("conversation_id", conv["id"])
            .execute()
        )
        conversations.append(ConversationSummary(
            id=conv["id"],
            titulo=conv.get("titulo", "Sin título"),
            created_at=conv["created_at"],
            message_count=msg_count_result.count or 0,
        ))

    return conversations


class RenameConversationRequest(BaseModel):
    """Cuerpo para renombrar una conversación."""

    titulo: str = Field(..., min_length=1, max_length=80)


def _assert_owner(client, conversation_id: str, user_id: str) -> None:
    """Verifica que la conversación exista y pertenezca al usuario."""
    result = (
        client.table("conversations")
        .select("id, user_id")
        .eq("id", conversation_id)
        .limit(1)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversación no encontrada.")
    if result.data[0]["user_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes permiso.")


@router.patch(
    "/{conversation_id}",
    summary="Renombrar una conversación",
    responses={
        404: {"description": "Conversación no encontrada."},
        403: {"description": "No tienes permiso."},
    },
)
async def rename_conversation(
    conversation_id: str,
    body: RenameConversationRequest,
    user_id: CurrentUserID,
) -> dict:
    """Cambia el título de una conversación del usuario."""
    client = get_supabase_client()
    _assert_owner(client, conversation_id, user_id)
    titulo = body.titulo.strip()
    if not titulo:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El nombre no puede estar vacío.")
    client.table("conversations").update({"titulo": titulo}).eq("id", conversation_id).execute()
    return {"id": conversation_id, "titulo": titulo}


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una conversación",
    responses={
        404: {"description": "Conversación no encontrada."},
        403: {"description": "No tienes permiso."},
    },
)
async def delete_conversation(conversation_id: str, user_id: CurrentUserID) -> None:
    """Elimina la conversación y sus mensajes (ON DELETE CASCADE)."""
    client = get_supabase_client()
    _assert_owner(client, conversation_id, user_id)
    client.table("conversations").delete().eq("id", conversation_id).execute()


@router.get(
    "/{conversation_id}/messages",
    response_model=List[MessageRecord],
    summary="Obtener mensajes de una conversación",
    description="Retorna todos los mensajes de una conversación. Solo el dueño puede acceder.",
    responses={
        404: {"description": "Conversación no encontrada."},
        403: {"description": "No tienes permiso para ver esta conversación."},
    },
)
async def get_messages(
    conversation_id: str,
    user_id: CurrentUserID,
) -> List[MessageRecord]:
    """Obtener mensajes de una conversación específica.

    Args:
        conversation_id: UUID de la conversación.
        user_id: UUID del usuario (del JWT).

    Returns:
        Lista de mensajes ordenados por fecha.

    Raises:
        HTTPException: 404 si la conversación no existe, 403 si no es el dueño.
    """
    client = get_supabase_client()

    # Verificar que la conversación pertenece al usuario
    conv_result = (
        client.table("conversations")
        .select("id, user_id")
        .eq("id", conversation_id)
        .limit(1)
        .execute()
    )

    if not conv_result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversación no encontrada.")

    if conv_result.data[0]["user_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes permiso.")

    messages_result = (
        client.table("messages")
        .select("id, role, content, payload, created_at")
        .eq("conversation_id", conversation_id)
        .order("created_at")
        .execute()
    )

    return [MessageRecord(**msg) for msg in (messages_result.data or [])]
