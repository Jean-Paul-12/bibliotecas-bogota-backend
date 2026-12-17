# BibliotecasBot — Backend

API REST con FastAPI para el asistente conversacional de la Red de Bibliotecas Públicas de Bogotá.

## Estructura

```
app/
  main.py              # FastAPI app, CORS, rate limit, security headers
  core/                # config, security (JWT), logging, database (Supabase)
  api/v1/              # auth, chat, conversations, reservations, sedes, me
  domain/              # Modelos Pydantic (auth, chat, reservations, sedes)
  repositories/        # Acceso parametrizado a Supabase
  services/            # tavily_client, reglamento_catalog, …
  agent/
    orchestrator.py    # Flujo completo de un turno
    schemas.py         # IntentClassification (Structured Output)
    memory.py          # Estado de conversación + resolución de ordinales
    prompts/           # classifier_v1.md, composer_v1.md
    tools/             # tools deterministas + registry (incl. buscar_web_literatura)
    guardrails/        # 4 capas: input, output, actions, governance
    rag/               # embeddings, retriever, ingest
  data/                # libros.csv, sedes.csv, ejemplares.csv, reglamento.md
scripts/
  seed.py              # Carga CSV + genera embeddings (ejecutar una vez)
tests/
  test_guardrails.py   # Tests de las 4 capas de guardrails
  test_tools.py        # Tests de tools (haversine, memoria, buscar_libros)
  test_conversation.py # Conversación completa de 5 turnos del reto
  test_tavily.py       # Guardrail web literaria + cliente Tavily
```

Documentación: [`docs/AGENT.md`](docs/AGENT.md) · [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/GOVERNANCE.md`](docs/GOVERNANCE.md)

Base de datos: ejecutar en orden las migraciones de [`supabase/migrations/`](supabase/migrations/) (`0001_init.sql`, `0002_reservation_lifecycle.sql`) en el SQL Editor de Supabase.

## Iniciar en desarrollo

```bash
cp .env.example .env
# Editar .env
pip install -r requirements.txt
python scripts/seed.py    # Solo la primera vez
uvicorn app.main:app --reload --port 8000
```

## Tests

```bash
pytest tests/ -v
```

## Linting

```bash
ruff check .
mypy app/
```

## Endpoints principales

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/v1/auth/identify` | Identificar/registrar usuario |
| POST | `/api/v1/chat` | Enviar mensaje al agente |
| GET | `/api/v1/conversations` | Listar conversaciones |
| POST | `/api/v1/reservations/{id}/confirm` | Confirmar reserva (HITL) |
| POST | `/api/v1/reservations/{id}/cancel` | Cancelar reserva |
| GET | `/api/v1/sedes` | Listar sedes para el mapa |
| GET | `/api/v1/me/shelf` | Mi Estantería |
| GET | `/api/v1/me/passport` | Pasaporte Lector |
| DELETE | `/api/v1/me` | Eliminar mis datos (Habeas Data) |
| GET | `/health` | Health check para Render |
