# Agente Biblio

Asistente conversacional con flujo **controlado**: el modelo clasifica y redacta; Python y la base de datos aportan los hechos.

## Pipeline de un mensaje

1. **Entrada**: sanitización, longitud, bloqueo de inyección obvia, redacción de PII.
2. **Clasificador**: `IntentClassification` (JSON estructurado de OpenAI).
3. **Memoria**: ordinales («el segundo») resueltos con `ultima_lista` del estado, nunca por el LLM.
4. **Tools**: según el intent; máximo 3 por turno.
5. **Redacción**: el *composer* redacta anclado en `tool_data`. En `reserva` el texto se arma en Python (sin LLM).
6. **Salida**: validación anti-alucinación y PII.
7. **Persistencia**: mensajes y estado en Supabase.

Implementación: `app/agent/orchestrator.py`

## Intents

| Intent | Descripción breve |
|--------|-------------------|
| `buscar_libro` | Catálogo por autor, título o tema |
| `disponibilidad` | Ejemplares por `libro_id` |
| `sede_cercana` | Disponibilidad + sede más próxima (geolocalización) o ubicación de una sede |
| `reglamento` | RAG del reglamento de préstamo |
| `consulta_literaria` | Cultura del libro; web Tavily permitida |
| `recomendacion` | Sugerencias desde el historial |
| `reserva` | Propuesta de reserva con confirmación humana (ver abajo) |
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
| `recomendar_libros` | Recomendaciones desde la sesión |
| `proponer_reserva` | Crea un `pending_action` (requiere aprobación del usuario) |

Registro: `tools/registry.py` · Allowlist: `guardrails/actions.py`

## Reserva (`reserva_flow.py`)

Flujo 100 % determinista: el LLM solo detecta la intención y las entidades (libro, sede).

1. **Libro**: título nombrado > ordinal («el primero») > libro en foco. Si no hay ninguno, se pide aclaración.
2. **Disponibilidad real** por sede (tool `disponibilidad`).
3. **Sede**: la que el usuario nombre (con o sin tilde) > la única con ejemplar libre > la más cercana si compartió ubicación > si hay varias, se pregunta y se marca `reserva_pendiente_sede` en el estado; la siguiente respuesta («Usaquén») continúa la reserva aunque el clasificador la vea como `sede_cercana`.
4. **Propuesta**: `proponer_reserva` valida (máx. 3 libros activos, sin duplicados, ejemplar libre) y crea un `pending_action` que vence a los 10 min.
5. El frontend muestra la tarjeta **Confirmar / Cancelar**. Al confirmar (`POST /reservations/{id}/confirm`) se crea la reserva `reservada` y se aparta el ejemplar.

Ciclo de vida posterior: `reservada → en_prestamo → devuelta` (o `cancelada` / `vencida`). Ver el README del backend.

## Búsqueda por autor (catálogo)

`buscar_libros` compara **autor solo contra autor** y **título solo contra título**, para evitar falsos positivos (p. ej. «María» al buscar «Márquez»).

## Web literaria (Tavily)

- Condición: `should_use_tavily()` + clave configurada
- Guardrail: `guardrails/literature_web.py`
- Cliente: `services/tavily_client.py`
- Detalle: [INTEGRATIONS.md](INTEGRATIONS.md#tavily)

## Prompts de redacción

| Archivo | Uso |
|---------|-----|
| `composer_v1.md` | Intents operativos y catálogo |
| `composer_literario_v1.md` | `consulta_literaria` + fuentes web |

## Respuesta al frontend

Modelo `AgentResponse` en `domain/chat.py`: texto, `libros`, `resultados` (disponibilidad), `sedes_mapa`, `reglamento_secciones`, `accion_pendiente` (reserva por confirmar), `recomendaciones`, etc.

## Tests

```bash
cd backend
pytest tests/ -v
```
