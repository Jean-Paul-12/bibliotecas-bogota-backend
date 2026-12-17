# Integraciones externas

## OpenAI

| Uso | Variable |
|-----|----------|
| Chat (clasificador + redactor) | `OPENAI_API_KEY`, `OPENAI_MODEL` |
| Embeddings RAG | `OPENAI_EMBEDDING_MODEL` |

Compatibilidad de parámetros por modelo: `app/agent/openai_compat.py`.

El frontend nunca recibe la clave.

## Supabase

| Variable | Rol |
|----------|-----|
| `SUPABASE_URL` | URL del proyecto |
| `SUPABASE_SECRET_KEY` / `SUPABASE_SERVICE_ROLE_KEY` | Solo backend |

- Migraciones: `supabase/migrations/` (ejecutar `0001` y luego `0002`).
- Seed: `scripts/seed.py` (carga CSV y genera embeddings).
- Requiere la extensión `vector` (pgvector), que la migración `0001` habilita.

## Tavily

Búsqueda web **solo** para consultas literarias (`consulta_literaria`). Es opcional.

| Variable | Descripción |
|----------|-------------|
| `TAVILY_API_KEY` | Clave API (panel de Tavily) |
| `TAVILY_MAX_RESULTS` | Resultados por consulta (default 5) |

**Endpoint usado:** `POST https://api.tavily.com/search`

**Flujo:**

```
usuario → chat → orquestador → buscar_web_literatura → tavily_client
                              → tool_data["web"] → composer_literario
```

**Restricciones de producto:**

- No se usa Tavily en `buscar_libro`, reglamento, sedes, disponibilidad ni reservas.
- Filtro de temas ajenos en `guardrails/literature_web.py`.
- Sin clave: se omite la web y el redactor usa catálogo + conocimiento del modelo.

**Producción (Render):** definir `TAVILY_API_KEY` como secreto en el dashboard.

## Mapas (frontend)

`react-leaflet` con tiles **Esri World Street Map** (y capa satélite opcional), sin API key. Enlaces a Google Maps para direcciones y rutas.

## Calendario (frontend)

Recordatorios de recogida y devolución: enlace de Google Calendar y archivo `.ics` generados en el navegador (no se envía ningún dato a terceros).

## CORS

`CORS_ORIGINS` debe incluir el origen del frontend (ej. `http://localhost:5173` en local y la URL de Vercel en producción).
