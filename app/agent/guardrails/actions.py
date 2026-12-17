"""Guardrails de acción: controlan qué tools puede ejecutar el agente.

Implementa una allowlist estricta de tools. Las tools de escritura
(proponer_reserva) requieren aprobación humana explícita antes de
persistir cualquier dato.

Reglas:
- El agente NO puede ejecutar SQL arbitrario.
- El agente NO puede eliminar registros.
- Las acciones de escritura crean un pending_action que vence en 10 min.
- El usuario confirma/cancela desde la UI con su JWT.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional, Set

from app.core.logging import get_logger

logger = get_logger(__name__)


class PermissionLevel(str, Enum):
    """Niveles de permiso para tools del agente.

    READ: La tool solo lee datos, sin efectos secundarios.
    WRITE_WITH_APPROVAL: La tool propone una escritura que requiere
        confirmación humana antes de ejecutarse.
    """

    READ = "read"
    WRITE_WITH_APPROVAL = "write_with_approval"


# ── Allowlist de tools ────────────────────────────────────────────────────────

TOOL_REGISTRY: Dict[str, PermissionLevel] = {
    "buscar_libros": PermissionLevel.READ,
    "disponibilidad": PermissionLevel.READ,
    "consultar_reglamento": PermissionLevel.READ,
    "sede_mas_cercana": PermissionLevel.READ,
    "recomendar_libros": PermissionLevel.READ,
    "proponer_reserva": PermissionLevel.WRITE_WITH_APPROVAL,
    "quiz_recomendaciones": PermissionLevel.READ,
    "buscar_web_literatura": PermissionLevel.READ,
}

ALLOWED_TOOLS: Set[str] = set(TOOL_REGISTRY.keys())

# Máximo de llamadas a tools por turno (evita bucles costosos)
MAX_TOOL_CALLS_PER_TURN = 3


@dataclass
class ActionGuardResult:
    """Resultado de la validación de una acción.

    Attributes:
        is_allowed: True si la acción puede ejecutarse.
        requires_approval: True si necesita confirmación humana.
        reason: Razón del bloqueo (None si is_allowed es True).
    """

    is_allowed: bool
    requires_approval: bool = False
    reason: Optional[str] = None


def check_tool_allowed(
    tool_name: str,
    tool_calls_this_turn: int = 0,
) -> ActionGuardResult:
    """Verifica si una tool puede ser ejecutada.

    Args:
        tool_name: Nombre de la tool a ejecutar.
        tool_calls_this_turn: Número de tools ya ejecutadas en este turno.

    Returns:
        ActionGuardResult con el resultado.
    """
    # Verificar allowlist
    if tool_name not in ALLOWED_TOOLS:
        logger.warning("Tool no permitida: %r", tool_name)
        return ActionGuardResult(
            is_allowed=False,
            reason=f"La tool '{tool_name}' no está en la lista de herramientas permitidas.",
        )

    # Verificar límite de llamadas
    if tool_calls_this_turn >= MAX_TOOL_CALLS_PER_TURN:
        logger.warning("Límite de tool calls por turno alcanzado: %d", tool_calls_this_turn)
        return ActionGuardResult(
            is_allowed=False,
            reason="Se alcanzó el límite de herramientas por turno.",
        )

    permission = TOOL_REGISTRY[tool_name]

    if permission == PermissionLevel.WRITE_WITH_APPROVAL:
        logger.info("Tool %r requiere aprobación humana", tool_name)
        return ActionGuardResult(
            is_allowed=True,
            requires_approval=True,
        )

    return ActionGuardResult(is_allowed=True)


def validate_tool_arguments(
    tool_name: str,
    arguments: Dict[str, Any],
) -> ActionGuardResult:
    """Valida que los argumentos de una tool sean seguros.

    Protege contra argumentos que podrían causar comportamientos
    no deseados (ej: IDs negativos, cadenas con SQL).

    Args:
        tool_name: Nombre de la tool.
        arguments: Argumentos a validar.

    Returns:
        ActionGuardResult con el resultado.
    """
    # Verificar que los IDs sean positivos
    for key, value in arguments.items():
        if "id" in key.lower() and isinstance(value, int) and value <= 0:
            return ActionGuardResult(
                is_allowed=False,
                reason=f"Argumento inválido: '{key}' debe ser un ID positivo.",
            )

        # Detectar posibles SQL injection en strings
        if isinstance(value, str):
            sql_patterns = ["select ", "insert ", "update ", "delete ", "drop ", "--", ";"]
            value_lower = value.lower()
            for pattern in sql_patterns:
                if pattern in value_lower:
                    logger.warning("SQL en argumento de tool %r: %r=%r", tool_name, key, value[:50])
                    return ActionGuardResult(
                        is_allowed=False,
                        reason="Argumento contiene instrucciones no permitidas.",
                    )

    return ActionGuardResult(is_allowed=True)
