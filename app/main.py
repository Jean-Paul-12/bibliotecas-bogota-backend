"""Punto de entrada principal de la aplicación FastAPI.

Configura:
- CORS con allowlist de orígenes desde .env
- Headers de seguridad HTTP (CSP, HSTS, X-Content-Type-Options)
- Rate limiting por IP con slowapi
- Documentación OpenAPI con metadata del proyecto
- Montaje de todos los routers de la API v1
"""

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)
settings = get_settings()

# ── Rate limiter ───────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address, default_limits=[settings.rate_limit])

# ── Aplicación FastAPI ─────────────────────────────────────────────────────────
app = FastAPI(
    title="BibliotecasBot API",
    description=(
        "Asistente conversacional de la Red de Bibliotecas Públicas de Bogotá. "
        "Permite buscar libros, consultar disponibilidad en sedes, conocer el reglamento "
        "de préstamo y hacer reservas con confirmación humana."
    ),
    version="1.0.0",
    contact={
        "name": "Red de Bibliotecas Públicas de Bogotá",
        "url": "https://bibliotecas.bogota.gov.co",
    },
    license_info={"name": "MIT"},
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
)

# ── Rate limiting middleware ───────────────────────────────────────────────────
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Errores no capturados: respuesta JSON (el middleware CORS añade los headers)."""
    if isinstance(exc, HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    logger.exception("Error interno en %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Error interno del servidor. Intenta de nuevo en unos segundos."},
    )


# ── CORS (último middleware añadido = envuelve toda la app) ─────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-User-Email",
        "X-User-Id",
        "Accept",
        "Accept-Language",
        "Content-Language",
        "Origin",
    ],
    expose_headers=["*"],
)


# ── Headers de seguridad ───────────────────────────────────────────────────────
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Añade headers de seguridad HTTP a todas las respuestas.

    Args:
        request: Request entrante.
        call_next: Función del siguiente middleware.

    Returns:
        Response con headers de seguridad añadidos.
    """
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'none'; "
        "object-src 'none';"
    )
    return response


# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(api_router, prefix="/api/v1")


# ── Health check ───────────────────────────────────────────────────────────────
@app.get(
    "/health",
    tags=["Sistema"],
    summary="Health check",
    description="Endpoint de salud para el health check de Render.",
)
async def health() -> JSONResponse:
    """Verificar el estado de la aplicación.

    Returns:
        JSON con status 'ok' y la versión.
    """
    return JSONResponse({"status": "ok", "version": "1.0.0", "api": "v1"})


logger.info(
    "BibliotecasBot API iniciada. Entorno: %s, CORS: %s",
    settings.environment,
    settings.cors_origins,
)
