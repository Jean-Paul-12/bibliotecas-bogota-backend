"""Sistema de memoria de conversación del agente.

La memoria tiene dos capas:
- Corto plazo: estado de la conversación actual (última lista, libro focal)
  persistido como JSONB en Supabase.
- Largo plazo: perfil del usuario (géneros/autores favoritos, historial)
  que se usa para personalizar respuestas y recomendaciones.

La resolución de referencias ordinales ('el segundo') siempre se hace
de forma determinista en Python, no por el LLM.
"""

from typing import List, Optional

from app.agent.schemas import ConversationState
from app.core.logging import get_logger

logger = get_logger(__name__)


def resolve_ordinal_reference(
    state: ConversationState,
    ordinal: Optional[int],
) -> Optional[int]:
    """Resuelve una referencia ordinal a un libro_id concreto.

    Por ejemplo, si el usuario dice 'el segundo' y la última lista
    tiene [1, 2, 3], retorna 2 (índice 1, ordinal 2).

    Args:
        state: Estado actual de la conversación.
        ordinal: Posición ordinal mencionada (1-based). None si no hay referencia.

    Returns:
        libro_id resuelto o None si no se puede resolver.
    """
    if ordinal is None or not state.ultima_lista:
        return None

    idx = ordinal - 1  # Convertir 1-based a 0-based
    if 0 <= idx < len(state.ultima_lista):
        libro_id = state.ultima_lista[idx]
        logger.debug("Referencia ordinal %d resuelta a libro_id=%d", ordinal, libro_id)
        return libro_id

    logger.warning(
        "Ordinal %d fuera de rango (lista tiene %d elementos)",
        ordinal,
        len(state.ultima_lista),
    )
    return None


def update_state_after_response(
    state: ConversationState,
    intent: str,
    nuevos_libro_ids: Optional[List[int]] = None,
    libro_foco: Optional[int] = None,
    tema_reglamento: Optional[str] = None,
    genero: Optional[str] = None,
    autor: Optional[str] = None,
) -> ConversationState:
    """Actualiza el estado de conversación tras resolver un turno.

    Args:
        state: Estado actual.
        intent: Intención resuelta en este turno.
        nuevos_libro_ids: IDs de libros mostrados en este turno.
        libro_foco: Libro que pasa a ser el focal.
        tema_reglamento: Sección del reglamento discutida.
        genero: Género literario identificado en este turno.
        autor: Autor identificado en este turno.

    Returns:
        Estado actualizado.
    """
    new_state = state.model_copy()
    new_state.ultima_intencion = intent

    if nuevos_libro_ids:
        new_state.ultima_lista = nuevos_libro_ids

    if libro_foco is not None:
        new_state.libro_foco = libro_foco

    if tema_reglamento:
        new_state.ultimo_tema_reglamento = tema_reglamento

    if genero and genero not in new_state.generos_vistos:
        new_state.generos_vistos.append(genero)

    if autor and autor not in new_state.autores_vistos:
        new_state.autores_vistos.append(autor)

    return new_state


def build_context_summary(state: ConversationState) -> str:
    """Genera un resumen textual del estado para incluir en el prompt.

    Args:
        state: Estado actual de la conversación.

    Returns:
        String con el contexto relevante para el LLM.
    """
    parts: List[str] = []

    if state.ultima_lista:
        parts.append(f"Última lista de libros mostrada (IDs): {state.ultima_lista}")

    if state.libro_foco is not None:
        parts.append(f"Libro en foco actual: ID {state.libro_foco}")

    if state.ultimo_tema_reglamento:
        parts.append(f"Último tema de reglamento discutido: {state.ultimo_tema_reglamento}")

    if state.generos_vistos:
        parts.append(f"Géneros consultados en esta sesión: {', '.join(state.generos_vistos)}")

    if state.autores_vistos:
        parts.append(f"Autores consultados en esta sesión: {', '.join(state.autores_vistos)}")

    return "\n".join(parts) if parts else "Sin contexto previo en esta conversación."
