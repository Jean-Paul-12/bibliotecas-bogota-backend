# Governance & Privacidad — BibliotecasBot

## Versión de la política de privacidad

**Versión actual:** 1.0.0 (Vigente desde diciembre de 2026)

El texto completo de la política de privacidad está en:
`frontend/src/features/onboarding/habeasData.ts`

## Cumplimiento Ley 1581 de 2012 (Colombia — Habeas Data)

| Requerimiento | Implementación |
|---|---|
| Consentimiento previo | Casilla obligatoria en el registro. Literal[True] en backend. |
| Versión de política | Campo `consent_version` en tabla `users`. |
| Fecha de consentimiento | Campo `consent_at` (timestamp) en tabla `users`. |
| IP del consentimiento | Campo `consent_ip` en tabla `users` (para prueba). |
| Derecho de acceso | El usuario puede ver sus datos en `/me/shelf` y `/me/passport`. |
| Derecho de supresión | Endpoint `DELETE /me` elimina todos los datos en cascada. |
| Retención limitada | Variable `DATA_RETENTION_DAYS` (default: 1095 días = 3 años). |
| Minimización | Solo se recopilan: email, nombre, apellido, celular, historial. |
| Sin venta a terceros | Datos compartidos solo con OpenAI (procesamiento), Supabase (almacenamiento) y Tavily (consultas web literarias acotadas). |

## Tabla de guardrails activados

La tabla `audit_events` en Supabase registra cada activación:

| event_type | Significado |
|---|---|
| `input_blocked` | Mensaje bloqueado por guardrail de entrada |
| `output_blocked` | Respuesta bloqueada por guardrail de salida |
| `tool_blocked` | Tool bloqueada por no estar en allowlist |

## ADRs (Architecture Decision Records)

### ADR-001: Agente único vs multiagente

**Decisión:** Un agente con flujo controlado (no multiagente).

**Razón:** Con 24 libros, 6 sedes y 4 intenciones, el overhead de múltiples agentes supera los beneficios. Un solo agente con tools deterministas es más predecible, barato y auditabble.

### ADR-002: pgvector en Supabase para RAG

**Decisión:** Supabase con extensión pgvector.

**Razón:** Centralizar la persistencia (usuarios, conversaciones, documentos vectoriales) en un solo servicio simplifica la operación y el backup. La función match_documents hace búsqueda semántica con un operador nativo de Postgres.

### ADR-003: Resolución determinista de ordinales

**Decisión:** Python resuelve "el segundo" usando `state.ultima_lista[1]`, no el LLM.

**Razón:** Un LLM puede alucinar el índice. Python es 100% determinista. El estado se persiste en JSONB en Supabase entre turnos.

### ADR-004: Human-in-the-Loop para reservas

**Decisión:** El agente propone reservas pero no las ejecuta. El usuario confirma con un botón.

**Razón:** Seguir el principio de mínima autonomía para acciones que tienen efectos en el mundo real. El pending_action expira en 10 minutos para evitar reservas fantasma.

### ADR-005: Tavily solo en consultas literarias

**Decisión:** La búsqueda web (Tavily REST) se invoca únicamente en el intent `consulta_literaria`, con guardrail `literature_web.py` y tool `buscar_web_literatura`.

**Razón:** Separar hechos operativos (catálogo, sedes, reglamento en Supabase) de conocimiento cultural o actualizable (premios, noticias, biografías). Evita mezclar resultados web en disponibilidad o reglamento.

**Detalle:** [INTEGRATIONS.md](INTEGRATIONS.md#tavily)
