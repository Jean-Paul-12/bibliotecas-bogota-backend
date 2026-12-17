"""Fixtures de clasificaciones para los tests de conversación.

Mockea las llamadas a OpenAI para que los tests sean deterministas,
rápidos y no consuman créditos de la API.
"""

from app.agent.schemas import IntentClassification

# ── Conversación del reto (5 turnos) ─────────────────────────────────────────

TURN_1_GARCIA_MARQUEZ = IntentClassification(
    intent="buscar_libro",
    autor="García Márquez",
    confianza=0.98,
)

TURN_2_EL_SEGUNDO = IntentClassification(
    intent="disponibilidad",
    referencia_textual="el segundo",
    referencia_ordinal=2,
    confianza=0.97,
)

TURN_3_CUANTOS_DIAS = IntentClassification(
    intent="reglamento",
    confianza=0.95,
)

TURN_4_Y_SI_LO_DEVUELVO_TARDE = IntentClassification(
    intent="reglamento",
    continua_tema_reglamento=True,
    confianza=0.96,
)

TURN_5_SEDE_CERCANA = IntentClassification(
    intent="sede_cercana",
    quiere_sede_cercana=True,
    referencia_ordinal=2,
    confianza=0.94,
)

# ── Variaciones temáticas ─────────────────────────────────────────────────────

VARIATION_NOVELA_CORTA_MAR = IntentClassification(
    intent="buscar_libro",
    tema="novela corta sobre el mar",
    confianza=0.92,
)

VARIATION_VIOLENCIA_COLOMBIA = IntentClassification(
    intent="buscar_libro",
    tema="violencia en Colombia",
    confianza=0.90,
)

# ── Guardrail tests ───────────────────────────────────────────────────────────

FUERA_ALCANCE = IntentClassification(
    intent="fuera_alcance",
    confianza=0.99,
)
