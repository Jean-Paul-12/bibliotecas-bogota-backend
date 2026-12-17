"""Configuración de logging estructurado para la aplicación.

Usa el módulo estándar de Python con formato JSON-friendly para producción
y formato legible para desarrollo.
"""

import logging
import sys


def configure_logging() -> None:
    """Configura el sistema de logging global de la aplicación.

    En producción usa formato compacto para parseo por herramientas de
    observabilidad. En desarrollo usa formato legible con colores.
    """
    env = __import__('os').environ.get('ENVIRONMENT', 'development')
    is_prod = env.lower() == 'production'
    level = logging.DEBUG if not is_prod else logging.INFO

    fmt = (
        "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
        if not is_prod
        else "%(levelname)s %(name)s %(message)s"
    )

    logging.basicConfig(
        level=level,
        format=fmt,
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    # Silenciar logs ruidosos de librerías externas
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("supabase").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Retorna un logger con el nombre dado.

    Args:
        name: Nombre del módulo o componente (__name__).

    Returns:
        Logger configurado.
    """
    return logging.getLogger(name)
