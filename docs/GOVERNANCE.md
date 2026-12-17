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
| Derecho de acceso | El usuario puede ver sus datos en `GET /me/shelf` (reservas y su estado) y `GET /me/passport`. |
| Derecho de supresión | Endpoint `DELETE /me` elimina todos los datos en cascada (usuario, conversaciones, reservas, insignias). |
| Retención limitada | Variable `DATA_RETENTION_DAYS` (default: 1095 días = 3 años). |
| Minimización | Solo se recopilan: correo, nombre, apellido e historial de uso (conversaciones y reservas). No se pide celular ni contraseña. |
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

**Razón:** Con un catálogo pequeño, 6 sedes y un conjunto acotado de intenciones, el overhead de múltiples agentes supera los beneficios. Un solo agente con tools deterministas es más predecible, barato y auditabble.

### ADR-002: pgvector en Supabase para RAG

**Decisión:** Supabase con extensión pgvector.

**Razón:** Centralizar la persistencia (usuarios, conversaciones, documentos vectoriales) en un solo servicio simplifica la operación y el backup. La función match_documents hace búsqueda semántica con un operador nativo de Postgres.

### ADR-003: Resolución determinista de ordinales

**Decisión:** Python resuelve "el segundo" usando `state.ultima_lista[1]`, no el LLM.

**Razón:** Un LLM puede alucinar el índice. Python es 100% determinista. El estado se persiste en JSONB en Supabase entre turnos.

### ADR-004: Human-in-the-Loop para reservas

**Decisión:** El agente propone reservas pero no las ejecuta. El usuario confirma con un botón.

**Razón:** Seguir el principio de mínima autonomía para acciones que tienen efectos en el mundo real. El pending_action expira en 10 minutos para evitar reservas fantasma.

**Implementación:** la propuesta se arma en `app/agent/reserva_flow.py` (sin LLM, para que el texto nunca contradiga la acción). Tras confirmar, la reserva sigue un ciclo de vida (`reservada → en_prestamo → devuelta`, o `cancelada` / `vencida`) con los plazos del reglamento: 3 días para recoger y 15 de préstamo.

### ADR-006: Sesión por correo (alcance de la prueba)

**Decisión:** Ingreso solo con correo, sin contraseña; el frontend envía `X-User-Email` y `X-User-Id`, que el backend valida contra la base de datos.

**Razón:** Reducir fricción en la demo. **Riesgo asumido:** suplantación si se conoce el correo de otra persona.

**Evolución prevista:** JWT emitido tras verificar el correo (magic link / OTP) o Supabase Auth.

### ADR-005: Tavily solo en consultas literarias

**Decisión:** La búsqueda web (Tavily REST) se invoca únicamente en el intent `consulta_literaria`, con guardrail `literature_web.py` y tool `buscar_web_literatura`.

**Razón:** Separar hechos operativos (catálogo, sedes, reglamento en Supabase) de conocimiento cultural o actualizable (premios, noticias, biografías). Evita mezclar resultados web en disponibilidad o reglamento.

**Detalle:** [INTEGRATIONS.md](INTEGRATIONS.md#tavily)
