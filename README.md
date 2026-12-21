# BibliotecasBot — Backend

API REST (FastAPI) del asistente conversacional **Biblio** para la Red de Bibliotecas Públicas de Bogotá (6 sedes). Entiende preguntas en lenguaje natural, consulta el catálogo, la disponibilidad y el reglamento, y permite **reservar libros** con confirmación humana.

> Frontend: [bibliotecas-bogota-frontend](https://github.com/Jean-Paul-12/bibliotecas-bogota-frontend)

## Qué hace

| Capacidad | Cómo |
|---|---|
| Buscar libros por autor, título o tema | Fuzzy matching (`rapidfuzz`) + búsqueda semántica (pgvector) |
| Disponibilidad por sede y sede más cercana | Tablas `ejemplares`/`sedes` + fórmula de Haversine en Python |
| Dudas del reglamento | RAG sobre `reglamento.md` (solo esa fuente) |
| **Reservar un libro** | Propuesta → confirmación del usuario → ciclo de vida (ver [Reservas](#reservas-y-mi-estantería)) |
| Consultas literarias | LLM + Tavily (opcional), acotado por guardrail |
| Memoria de conversación | Estado JSONB: «el segundo», «¿y si lo devuelvo tarde?» se resuelven en Python |
| Habeas Data (Ley 1581/2012) | Consentimiento obligatorio con versión, fecha e IP; `DELETE /me` |

**Principio de diseño:** el LLM solo *clasifica* y *redacta*. Todo hecho (libros, sedes, plazos, reservas) sale de Supabase o de Python determinista, nunca de la memoria del modelo.

## Stack

Python 3.11+ · FastAPI · Pydantic v2 · Supabase (Postgres + pgvector) · OpenAI (chat + embeddings) · Tavily (opcional) · slowapi (rate limit) · pytest · ruff.

---

## Puesta en marcha local

### 1. Requisitos
- Python 3.11 o superior
- Un proyecto de [Supabase](https://supabase.com)
- Una clave de [OpenAI](https://platform.openai.com)
- (Opcional) clave de [Tavily](https://tavily.com) para consultas literarias con web

### 2. Instalar dependencias

```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Variables de entorno

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

Edita `.env` (ver [tabla de variables](#variables-de-entorno)). Mínimo: `OPENAI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`.

### 4. Base de datos (Supabase)

En **SQL Editor** ejecuta, **en este orden**:

1. [`supabase/migrations/0001_init.sql`](supabase/migrations/0001_init.sql): tablas, pgvector, `match_documents`, RLS.
2. [`supabase/migrations/0002_reservation_lifecycle.sql`](supabase/migrations/0002_reservation_lifecycle.sql): estados de reserva (`reservada`, `en_prestamo`, `devuelta`, …).
3. [`supabase/migrations/0003_badges_seen.sql`](supabase/migrations/0003_badges_seen.sql): columna `user_badges.vista` (notificación de insignias nuevas).
4. [`supabase/migrations/0004_reservation_pickup_date.sql`](supabase/migrations/0004_reservation_pickup_date.sql): día de recogida elegido (`fecha_recogida_programada`).

### 5. Cargar datos (una sola vez)

```bash
python scripts/seed.py
```

Carga `sedes`, `libros` y `ejemplares` desde `app/data/*.csv` y genera los embeddings (sinopsis + secciones del reglamento) en la tabla `documents`. Es **idempotente** (usa upsert). Consume tokens de OpenAI.

> Alternativa sin embeddings: `scripts/build_catalog_sql.py` genera `_seed_catalog.sql` con el upsert de sedes/libros/ejemplares para pegarlo en el SQL Editor. Los embeddings se generan igualmente con `seed.py`.

### 6. Levantar el servidor

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

| URL | Qué es |
|---|---|
| http://localhost:8000/health | Health check → `{"status":"ok",...}` |
| http://localhost:8000/docs | Swagger UI (OpenAPI) |

Para detenerlo: `Ctrl+C`. Con `--reload` se reinicia solo al guardar cambios.

---

## Variables de entorno

| Variable | Obligatoria | Default | Descripción |
|---|---|---|---|
| `OPENAI_API_KEY` | Sí | — | Clave de OpenAI. Solo backend. |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | Modelo de chat (clasificador y redactor). |
| `OPENAI_EMBEDDING_MODEL` | No | `text-embedding-3-small` | Embeddings (1536 dims, coincide con `vector(1536)`). |
| `OPENAI_TEMPERATURE` / `OPENAI_TEMPERATURE_LITERARIO` | No | `0.6` | Temperatura del redactor. |
| `SUPABASE_URL` | Sí | — | URL del proyecto Supabase. |
| `SUPABASE_SECRET_KEY` (o `SUPABASE_SERVICE_ROLE_KEY`) | Sí | — | Clave secreta del servidor. **Nunca** al frontend. |
| `CORS_ORIGINS` | No | `http://localhost:5173` | Orígenes permitidos, separados por coma o JSON. |
| `TAVILY_API_KEY` / `TAVILY_MAX_RESULTS` | No | — / `5` | Búsqueda web literaria. Sin clave, se omite. |
| `RATE_LIMIT` | No | `60/minute` | Límite por IP. |
| `DATA_RETENTION_DAYS` | No | `1095` | Retención de datos personales. |
| `CONSENT_VERSION` | No | `1.0.0` | Versión de la política de privacidad vigente. |
| `ENVIRONMENT` | No | `development` | `production` activa HSTS. |

El archivo `.env` está en `.gitignore`; nunca se sube al repositorio.

---

## Autenticación

Registro/ingreso **solo por correo** (sin contraseña):

1. `POST /auth/check-email` → ¿existe la cuenta?
2. `POST /auth/login` (existe) o `POST /auth/register` (nuevo; exige `acepta_habeas_data: true`).
3. El frontend guarda la sesión y envía en cada petición los headers **`X-User-Email`** y **`X-User-Id`**; el backend valida que coincidan con la base de datos (`app/core/dependencies.py`).

> ⚠️ **Limitación conocida (alcance de la prueba técnica):** quien conozca el correo de otra persona podría suplantarla. En producción se reemplazaría por JWT emitido tras verificar el correo (magic link / OTP) o por Supabase Auth.

---

## Endpoints (`/api/v1`)

| Método | Ruta | Auth | Descripción |
|---|---|:-:|---|
| POST | `/auth/check-email` | — | ¿El correo ya está registrado? |
| POST | `/auth/login` | — | Iniciar sesión con correo |
| POST | `/auth/register` | — | Registro con consentimiento Habeas Data |
| POST | `/chat` | ✓ | Enviar un mensaje al agente → `AgentResponse` |
| GET | `/conversations` | ✓ | Historial de conversaciones |
| PATCH / DELETE | `/conversations/{id}` | ✓ | Renombrar / eliminar |
| GET | `/conversations/{id}/messages` | ✓ | Mensajes (verifica propiedad) |
| POST | `/reservations/{pending_id}/confirm` | ✓ | Confirmar la propuesta de reserva |
| POST | `/reservations/{pending_id}/cancel` | ✓ | Descartar la propuesta |
| POST | `/reservations/{reservation_id}/estado` | ✓ | Simular `recoger` / `devolver` / `cancelar` |
| POST | `/reservations/{reservation_id}/reagendar` | ✓ | Cambiar el día de recogida si aún no se retiró |
| GET | `/me/shelf` | ✓ | Mi Estantería (reservas y su estado) |
| GET | `/me/passport` | ✓ | Pasaporte Lector (insignias; `nueva` = aún sin felicitar) |
| POST | `/me/passport/vistas` | ✓ | Marca las insignias nuevas como vistas |
| POST | `/me/quiz/completado` | ✓ | Otorga la insignia del test «¿Qué leo hoy?» |
| DELETE | `/me` | ✓ | Eliminar mis datos (derecho de supresión) |
| GET | `/sedes` | — | Sedes con coordenadas (mapa) |
| GET | `/reglamento/sections` | — | Secciones del reglamento |
| GET | `/health` (raíz) | — | Health check (Render) |

---

## Reservas y Mi Estantería

El agente **propone**, el usuario **confirma** (Human-in-the-Loop). Flujo determinista en [`app/agent/reserva_flow.py`](app/agent/reserva_flow.py) (sin LLM):

```
"reserva el primero"
   └─► libro (ordinal / título / libro en foco)
        └─► sede: nombrada > única con stock > más cercana (si hay GPS) > pregunta cuál
             └─► pending_action (vence en 10 min)  ──► tarjeta Confirmar / Cancelar
                  └─► confirmar ► reserva "reservada" + ejemplar apartado
```

**Ciclo de vida de una reserva** (plazos tomados del `reglamento.md`):

| Estado | Significado | Transiciones |
|---|---|---|
| `reservada` | Confirmada para el día de recogida elegido (hoy o una fecha). | `recoger` → `en_prestamo` · `cancelar` → `cancelada` · reagendar · si no se recoge ese día → `vencida` |
| `en_prestamo` | En posesión del usuario. Hasta **15 días**, o antes si otra reserva obliga a devolver anticipado. | `devolver` → `devuelta` |
| `devuelta` | Préstamo cerrado. | — |
| `cancelada` / `vencida` | No se llegó a recoger. | — |

- Recoger y devolver se **simulan** desde Mi Estantería (`POST /reservations/{id}/estado`).
- El ejemplar se marca `prestado` al simular la recogida y vuelve a `disponible` al devolver, cancelar o vencer.
- En la misma sede, si el día pedido ya está reservado, no se confirma y se avisa la fecha. Si el día está libre pero los 15 días chocan con otra reserva, solo se confirma si la persona acepta devolver el día anterior.
- Otra sede sí se puede reservar: el choque se mira por libro y sede.
- Reglas: máximo **3 libros activos** y sin reservas duplicadas del mismo libro.
- Al confirmar la primera reserva se otorga la insignia `primera_reserva`.
- Si ningún ejemplar está disponible, el agente lo explica y no reserva (la lista de espera no está implementada).

---

## Guardrails (4 capas)

| Capa | Archivo | Qué hace |
|---|---|---|
| Entrada | `guardrails/input.py` | Longitud, inyección de prompt, PII (tarjetas, correos) |
| Salida | `guardrails/output.py` | Fuga de system prompt, PII, sedes inventadas, grounding |
| Acciones | `guardrails/actions.py` | Allowlist de tools, máx. 3 por turno, escritura solo con aprobación |
| Gobernanza | `guardrails/governance.py` | Tabla `audit_events`, consentimiento, supresión |

Seguridad adicional: consultas parametrizadas (sin SQL concatenado), CORS con allowlist, rate limiting, headers de seguridad (CSP, `X-Frame-Options`, HSTS en producción) y la clave `service_role` nunca sale del backend.

---

## Probar el agente

Con backend y frontend arriba, en una **misma conversación**:

| # | Mensaje | Esperado |
|---|---|---|
| 1 | «Muéstrame libros de García Márquez» | Fichas del catálogo, solo de ese autor |
| 2 | «¿Está disponible el segundo?» | Disponibilidad del 2.º libro + mapa |
| 3 | «¿Cuántos días puedo tenerlo prestado?» | 15 días, con cita del reglamento |
| 4 | «¿Y si lo devuelvo tarde?» | Multa de $1.000 por día (mantiene el tema) |
| 5 | «¿Qué sede me queda más cerca?» | Sede más cercana con ejemplar disponible |
| 6 | «Reserva el primero» | Tarjeta Confirmar/Cancelar (luego, estado en Mi Estantería) |

---

## Tests

```bash
pytest tests/ -v          # 64 tests, sin llamadas reales a OpenAI ni a Supabase
ruff check .              # lint
```

| Archivo | Cubre |
|---|---|
| `test_conversation.py` | Conversación de 5 turnos y memoria |
| `test_guardrails.py` | Las 4 capas de guardrails |
| `test_tools.py` | Haversine, ordinales, búsquedas |
| `test_reserva_flow.py` | Elección de sede, límites, duplicados |
| `test_author_query.py`, `test_reglamento_catalog.py`, `test_tavily.py` | Búsqueda por autor, reglamento, Tavily |

---

## Estructura

```
app/
  main.py                # FastAPI, CORS, rate limit, headers de seguridad
  core/                  # config, logging, database (Supabase), dependencies (sesión)
  api/v1/                # auth, chat, conversations, reservations, sedes, reglamento, me
  domain/                # Modelos Pydantic (contratos de la API)
  repositories/          # Acceso a Supabase (usuarios, reservas)
  services/              # reglamento_catalog, tavily_client
  agent/
    orchestrator.py      # Un turno completo: guardrail → clasificar → tools → redactar
    reserva_flow.py      # Flujo determinista de reserva
    schemas.py, memory.py, conversation_memory.py
    prompts/             # classifier_v1.md, composer_v1.md, composer_literario_v1.md
    tools/               # buscar_libros, disponibilidad, consultar_reglamento, ...
    guardrails/          # input, output, actions, governance, literature_web
    rag/                 # embeddings, retriever, ingest
  data/                  # libros.csv, sedes.csv, ejemplares.csv, reglamento.md
scripts/                 # seed.py, build_catalog_sql.py
supabase/migrations/     # 0001 a 0004 (incluye fecha de recogida)
docs/                    # AGENT, ARCHITECTURE, GOVERNANCE, INTEGRATIONS
tests/
```

Documentación: [`docs/AGENT.md`](docs/AGENT.md) · [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/GOVERNANCE.md`](docs/GOVERNANCE.md) · [`docs/INTEGRATIONS.md`](docs/INTEGRATIONS.md)
---

## Despliegue en Render

1. Crear un **Web Service** desde este repositorio (Render lee `render.yaml`).
2. Definir los secretos (`sync: false`): `OPENAI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `CORS_ORIGINS` (URL del frontend en Vercel) y, si aplica, `TAVILY_API_KEY`.
3. Comando de inicio: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` · Health check: `/health`.
4. Verificar que las migraciones y el seed ya se ejecutaron en el Supabase de producción.

También hay un `Dockerfile` por si prefieres desplegar con contenedor.

## Problemas frecuentes

| Síntoma | Causa / solución |
|---|---|
| `SettingsError` al arrancar | Falta una variable obligatoria en `.env` (`OPENAI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`). |
| Error de CORS en el navegador | Añade el origen del frontend a `CORS_ORIGINS` y reinicia. |
| `[Errno 10048]` / puerto 8000 ocupado | Hay otro uvicorn corriendo. Ciérralo o usa `--port 8001` (y ajusta `VITE_API_URL`). |
| `column ... does not exist` en reservas | Falta aplicar `0002_reservation_lifecycle.sql`. |
| Búsquedas por tema sin resultados | No se ejecutó `scripts/seed.py` (faltan embeddings en `documents`). |
| Error SSL al instalar con pip/npm (red corporativa) | `pip-system-certs` ya está en `requirements.txt`; para npm usa `--strict-ssl=false`. |
