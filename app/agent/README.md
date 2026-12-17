# Módulo `app.agent`

Código del agente **Biblio**. La documentación canónica está en `docs/` de este repositorio:

- Flujo, intents y tools: [`docs/AGENT.md`](../../docs/AGENT.md)
- Arquitectura: [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md)
- Integraciones (OpenAI, Supabase, Tavily): [`docs/INTEGRATIONS.md`](../../docs/INTEGRATIONS.md)

## Mapa del módulo

| Archivo / carpeta | Rol |
|---|---|
| `orchestrator.py` | Punto de entrada de un turno: guardrail → clasificar → tools → redactar → guardrail |
| `reserva_flow.py` | Flujo determinista de reserva (libro → sede → propuesta) |
| `schemas.py` | `IntentClassification` (Structured Output) y `ConversationState` |
| `memory.py`, `conversation_memory.py` | Resolución de ordinales y memoria de la conversación |
| `author_query.py` | Normalización de búsquedas por autor/título/tema |
| `openai_compat.py` | Parámetros compatibles por modelo de OpenAI |
| `prompts/` | Prompts versionados (`classifier_v1.md`, `composer_v1.md`, `composer_literario_v1.md`) |
| `tools/` | Tools deterministas y `registry.py` |
| `guardrails/` | Entrada, salida, acciones, gobernanza y filtro de web literaria |
| `rag/` | Embeddings, recuperación (pgvector) e ingesta |
