"""Ingestión de documentos para el índice RAG.

Lee los archivos CSV y el reglamento de backend/app/data/,
genera embeddings y los almacena en la tabla documents de Supabase.
Este módulo es usado por scripts/seed.py y no por el agente en runtime.
"""

import csv
import re
from pathlib import Path
from typing import Any, Dict, List

from app.core.logging import get_logger

logger = get_logger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def load_libros_documents() -> List[Dict[str, Any]]:
    """Carga los libros del CSV y los convierte en documentos para indexar.

    Cada libro genera un documento cuyo contenido es:
    'Título: X. Autor: Y. Género: Z. Sinopsis: ...'
    Esto permite búsquedas semánticas por tema, autor o descripción.

    Returns:
        Lista de documentos listos para indexar.
    """
    docs: List[Dict[str, Any]] = []
    csv_path = DATA_DIR / "libros.csv"

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            libro_id = int(row["id"])
            content = (
                f"Título: {row['titulo']}. "
                f"Autor: {row['autor']}. "
                f"Género: {row['genero']}. "
                f"Año: {row['anio']}. "
                f"Páginas: {row['paginas']}. "
                f"Sinopsis: {row['sinopsis']}"
            )
            docs.append({
                "content": content,
                "doc_type": "libro",
                "metadata": {
                    "libro_id": libro_id,
                    "titulo": row["titulo"],
                    "autor": row["autor"],
                    "genero": row["genero"],
                    "anio": int(row["anio"]),
                    "paginas": int(row["paginas"]),
                    "sinopsis": row["sinopsis"],
                },
            })

    logger.info("Cargados %d libros para indexar", len(docs))
    return docs


def load_reglamento_documents() -> List[Dict[str, Any]]:
    """Carga el reglamento de préstamo y lo divide en secciones.

    Cada sección `##` del markdown se convierte en un documento
    independiente para permitir recuperación a nivel de sección.

    Returns:
        Lista de secciones del reglamento listas para indexar.
    """
    docs: List[Dict[str, Any]] = []
    reg_path = DATA_DIR / "reglamento.md"

    with open(reg_path, encoding="utf-8") as f:
        content = f.read()

    # Dividir por secciones de nivel 2 (##)
    sections = re.split(r"\n(?=##\s)", content)

    for section in sections:
        section = section.strip()
        if not section:
            continue

        # Extraer título de la sección
        lines = section.split("\n")
        title_match = re.match(r"#+\s+(.+)", lines[0])
        section_title = title_match.group(1) if title_match else "Sección sin título"

        # Ignorar el encabezado principal y comentarios
        if section_title.startswith("Reglamento") or section_title.startswith(">"):
            continue

        docs.append({
            "content": section,
            "doc_type": "reglamento",
            "metadata": {
                "seccion": section_title,
                "source": "reglamento.md",
            },
        })

    logger.info("Cargadas %d secciones del reglamento", len(docs))
    return docs
