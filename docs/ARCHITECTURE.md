# Arquitectura

## Visión general

```
┌─────────────┐   HTTPS + headers   ┌──────────────┐
│  React UI   │ ──────────────────► │   FastAPI    │
│  (Vite)     │ ◄────────────────── │   backend    │
└─────────────┘    AgentResponse    └──────┬───────┘
                                           │
                     ┌─────────────────────┼─────────────────────┐
                     ▼                     ▼                     ▼
               ┌──────────┐          ┌──────────┐          ┌──────────┐
               │ Supabase │          │  OpenAI  │          │  Tavily  │
               │ Postgres │          │  chat +  │          │  search  │
               │ pgvector │          │embeddings│          │ (opcional)│
               └──────────┘          └──────────┘          └──────────┘
```

El navegador **no** llama a OpenAI, Tavily ni a Supabase directamente. Todo pasa por el backend, que es el único que conoce las claves.

## Repositorios

| Repositorio | Contenido | Despliegue |
|-------------|-----------|------------|
| [bibliotecas-bogota-backend](https://github.com/Jean-Paul-12/bibliotecas-bogota-backend) | API, agente, RAG, migraciones SQL (`supabase/`), docs | Render |
| [bibliotecas-bogota-frontend](https://github.com/Jean-Paul-12/bibliotecas-bogota-frontend) | SPA React (chat de Biblio) | Vercel |

## Backend (capas)

1. **API** (`app/api/v1/`): validación HTTP, sesión, rate limit.
2. **Dominio** (`app/domain/`): modelos Pydantic, contrato con el frontend.
3. **Repositorios** (`app/repositories/`): acceso parametrizado a Supabase (usuarios, reservas).
4. **Agente** (`app/agent/`): orquestación, tools, guardrails, prompts, flujo de reserva.
5. **Servicios** (`app/services/`): clientes externos y catálogo del reglamento.

## Datos operativos vs. conocimiento

| Necesidad del usuario | Fuente |
|-----------------------|--------|
| ¿Qué libros hay? / disponibilidad | Tablas `libros`, `ejemplares` (tools) |
| Reglamento de préstamo | RAG sobre `reglamento.md` |
| Sedes y mapa | Tabla `sedes` (6 sedes oficiales) |
| Reservas y Mi Estantería | Tablas `pending_actions` y `reservations` |
| Biografía / actualidad literaria | Tavily + LLM (`consulta_literaria`) |

## Modelo de datos (resumen)

`sedes` · `libros` · `ejemplares` (estado `disponible` / `prestado`) · `users` (con consentimiento Habeas Data) · `user_profile` · `conversations` (`state` JSONB) · `messages` · `documents` (`embedding vector(1536)`) · `pending_actions` (propuestas, 10 min) · `reservations` (ciclo de vida) · `user_badges` · `audit_events`.

Migraciones en `supabase/migrations/`: `0001_init.sql` (esquema base) y `0002_reservation_lifecycle.sql` (estados de reserva).

## Seguridad

- Claves en `.env` / secretos de Render; ver `.env.example`.
- Guardrails: entrada, allowlist de tools, salida y auditoría.
- Reservas: human-in-the-loop (`proponer_reserva` solo propone).
- Sesión por correo (`X-User-Email` + `X-User-Id`) validada contra la base de datos. Es una simplificación para la prueba; ver el README del backend.
- RLS activado en todas las tablas; el backend usa la clave de servicio.

## Despliegue

- Backend: `render.yaml` (o `Dockerfile`).
- Frontend: Vercel (`VITE_API_URL`).
- Variables de integración: ver [INTEGRATIONS.md](INTEGRATIONS.md).
