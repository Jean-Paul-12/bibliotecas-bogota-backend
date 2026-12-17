# Arquitectura

## Visión general

```
┌─────────────┐     HTTPS/JWT      ┌──────────────┐
│  React UI   │ ─────────────────► │   FastAPI    │
│  (Vite)     │ ◄───────────────── │   backend    │
└─────────────┘   AgentResponse    └──────┬───────┘
                                          │
                    ┌─────────────────────┼─────────────────────┐
                    ▼                     ▼                     ▼
              ┌──────────┐         ┌──────────┐         ┌──────────┐
              │ Supabase │         │  OpenAI  │         │  Tavily  │
              │ Postgres │         │  chat +  │         │  search  │
              │ pgvector │         │embeddings│         │ (litera) │
              └──────────┘         └──────────┘         └──────────┘
```

El navegador **no** llama a OpenAI ni Tavily directamente. Todo pasa por el backend autenticado.

## Repositorio

| Carpeta | Rol |
|---------|-----|
| `backend/` | API, agente, RAG, integraciones |
| `frontend/` | SPA Lexis (chat Biblio) |
| `supabase/` | Migraciones SQL |
| `docs/` | Documentación humana |
| `.cursor/skills/` | Skills para Cursor (agentes de desarrollo) |

## Backend (capas)

1. **API** (`app/api/v1/`) — validación HTTP, JWT, rate limit
2. **Dominio** (`app/domain/`) — Pydantic compartido con respuestas del chat
3. **Repositorios** — acceso parametrizado a Supabase
4. **Agente** (`app/agent/`) — orquestación, tools, guardrails, prompts
5. **Servicios** — clientes externos (`tavily_client`, catálogo reglamento)

## Datos operativos vs conocimiento

| Necesidad del usuario | Fuente |
|-----------------------|--------|
| ¿Qué libros hay? / disponibilidad | Tablas `libros`, `ejemplares`, tools |
| Reglamento de préstamo | RAG + `reglamento.md` |
| Sedes y mapa | Tabla `sedes` (6 sedes oficiales) |
| Biografía / actualidad literaria | Tavily + LLM (`consulta_literaria`) |
| Recomendación cultural sin catálogo | LLM, citando solo catálogo si `libros` viene en tools |

## Seguridad

- Claves en `.env` / secretos de Render; ver `.env.example`
- Guardrails: entrada, allowlist de tools, salida, auditoría
- Reservas: human-in-the-loop (`proponer_reserva`)

## Despliegue

- Backend: `render.yaml`
- Frontend: Vercel (`frontend/`, `VITE_API_URL`)

Variables nuevas de integración: ver [INTEGRATIONS.md](INTEGRATIONS.md).