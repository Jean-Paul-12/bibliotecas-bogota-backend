"""Parámetros compatibles con modelos OpenAI (gpt-6, o-series, etc.)."""

from typing import Any, Dict


def _model_key(model: str) -> str:
    return (model or "").lower().strip()


def model_uses_max_completion_tokens(model: str) -> bool:
    """True si el modelo exige ``max_completion_tokens`` en lugar de ``max_tokens``."""
    m = _model_key(model)
    return m.startswith("gpt-6") or m.startswith("o1") or m.startswith("o3")


def model_supports_temperature(model: str) -> bool:
    """Modelos que aceptan ``temperature`` distinta al default.

    Los modelos de razonamiento (o-series, gpt-5/gpt-6 y variantes como ``luna``)
    solo admiten el valor por defecto; enviar ``temperature`` provoca un 400.
    """
    m = _model_key(model)
    if m.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6")) or "luna" in m:
        return False
    return True


def build_chat_completion_params(
    model: str,
    *,
    temperature: float | None = None,
    max_output_tokens: int | None = None,
) -> Dict[str, Any]:
    """Arma kwargs extra para ``chat.completions`` / ``parse`` según el modelo."""
    params: Dict[str, Any] = {}
    if temperature is not None and model_supports_temperature(model):
        params["temperature"] = temperature
    if max_output_tokens is not None:
        if model_uses_max_completion_tokens(model) or "luna" in _model_key(model):
            params["max_completion_tokens"] = max_output_tokens
        else:
            params["max_tokens"] = max_output_tokens
    return params