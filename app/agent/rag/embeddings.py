"""Generación de embeddings usando la API de OpenAI.

Usa el modelo text-embedding-3-small que produce vectores de 1536
dimensiones. Es el mismo modelo usado para indexar los documentos,
garantizando compatibilidad en las búsquedas de similaridad.
"""

from typing import List

from openai import AsyncOpenAI

from app.core.logging import get_logger

logger = get_logger(__name__)


def _get_client() -> AsyncOpenAI:
    """Crea el cliente OpenAI con la clave de la configuración."""
    from app.core.config import get_settings
    return AsyncOpenAI(api_key=get_settings().openai_api_key)


async def get_embedding(text: str) -> List[float]:
    """Genera el embedding de un texto usando OpenAI.

    El texto se trunca a 8191 tokens (límite del modelo) si es necesario.
    Se normaliza a NFC antes de enviar para consistencia.

    Args:
        text: Texto a vectorizar.

    Returns:
        Vector de embeddings de 1536 dimensiones.

    Raises:
        openai.OpenAIError: Si la API de OpenAI falla.
    """
    import unicodedata

    normalized = unicodedata.normalize("NFC", text.strip())
    # Truncar a ~8000 chars para evitar exceder el límite de tokens
    if len(normalized) > 8000:
        normalized = normalized[:8000]
        logger.debug("Texto truncado a 8000 chars para embedding")

    from app.core.config import get_settings
    s = get_settings()
    response = await _get_client().embeddings.create(
        model=s.openai_embedding_model,
        input=normalized,
        encoding_format="float",
    )
    return response.data[0].embedding


async def get_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """Genera embeddings para múltiples textos en una sola llamada a la API.

    Args:
        texts: Lista de textos a vectorizar.

    Returns:
        Lista de vectores de embeddings.

    Raises:
        openai.OpenAIError: Si la API falla.
    """
    import unicodedata
    from app.core.config import get_settings
    s = get_settings()

    normalized = [unicodedata.normalize("NFC", t.strip()[:8000]) for t in texts]
    response = await _get_client().embeddings.create(
        model=s.openai_embedding_model,
        input=normalized,
        encoding_format="float",
    )
    # Ordenar por índice para mantener el orden de entrada
    return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]
