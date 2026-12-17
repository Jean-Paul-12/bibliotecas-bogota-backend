# Agente Biblio

Asistente conversacional con flujo **controlado**: el modelo clasifica y redacta; Python y la base de datos aportan hechos.

## Pipeline de un mensaje

1. **Entrada** — sanitización, longitud, bloqueo de inyección obvia
2. **Clasificador** — `IntentClassification` (JSON estructurado OpenAI)
3. **Memoria** — ordinales («el segundo») resueltos con `ultima_lista` en estado
4. **Tools** — según intent; máximo 3 por turno
5. **Composer** — redacta anclado en `tool_data`
6. **Salida** — validación anti-alucinación en intents operativos
7. **Persistencia** — mensajes y estado en Supabase

Implementación: `backend/app/agent/orchestrator.py`

## Intents

| Intent | Descripción breve |
|--------|-------------------|
| `buscar_libro` | Catálogo por autor, título o tema |
| `disponibilidad` | Ejemplares por `libro_id` |
| `sede_cercana` | Disponibilidad + sede más próxima (geolocalización) |
| `reglamento` | RAG del reglamento de préstamo |
| `consulta_literaria` | Cultura del libro; web Tavily permitida |
| `recomendacion` | Sugerencias desde historial |
| `reserva` | Disponibilidad / propuesta (HITL) |
| `saludo` | Bienvenida |
| `fuera_alcance` | Tema ajeno a biblioteca y literatura |

Prompt del clasificador: `prompts/classifier_v1.md`

## Tools

| Tool | Función |
|------|---------|
| `buscar_libros` | Fuzzy (autor/título) o pgvector (tema) |
| `buscar_web_literatura` | Tavily; solo desde `consulta_literaria` |
| `disponibilidad` | Stock por sede |
| `consultar_reglamento` | Secciones RAG |
| `listar_sedes_mapa` | Sedes con coordenadas |
| `sede_mas_cercana` | Haversine |
| `recomendar_libros` | Recomendaciones desde sesión |
| `proponer_reserva` | Pending action (aprobación usuario) |

Registro: `tools/registry.py` · Allowlist: `guardrails/actions.py`

## Búsqueda por autor (catálogo)

`buscar_libros` compara **autor solo contra autor** y **título solo contra título**, para evitar falsos positivos (ej. «María» al buscar «Márquez»).

## Web literaria (Tavily)

- Condición: `should_use_tavily()` + key configurada
- Guardrail: `guardrails/literature_web.py`
- Cliente: `services/tavily_client.py`
- Detalle: [INTEGRATIONS.md#tavily](INTEGRATIONS.md#tavily)

## Prompts de redacción

| Archivo | Uso |
|---------|-----|
| `composer_v1.md` | Intents operativos y catálogo |
| `composer_literario_v1.md` | `consulta_literaria` + fuentes web |

## Respuesta al frontend

Modelo `AgentResponse` en `domain/chat.py`: texto, `libros`, `sedes_mapa`, `reglamento_secciones`, acciones pendientes, etc.

## Tests

```bash
cd backend
pytest tests/test_guardrails.py tests/test_tools.py tests/test_conversation.py tests/test_tavily.py -v
```

## Mantenimiento

Usar la skill Cursor **biblio-agent** (`.cursor/skills/biblio-agent/SKILL.md`) al cambiar comportamiento del agente.