"""Script de seed: carga los datos del catálogo en Supabase y genera embeddings RAG.

Ejecutar desde el directorio backend/ con:
    python scripts/seed.py

Requisitos previos:
1. Crear el proyecto Supabase y aplicar la migración 0001_init.sql
2. Configurar el .env con SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY y OPENAI_API_KEY

El script es idempotente: usa upsert, se puede ejecutar múltiples veces sin duplicar.

Orden de ejecución:
1. Cargar sedes (sedes.csv)
2. Cargar libros (libros.csv)
3. Cargar ejemplares (ejemplares.csv)
4. Generar embeddings de sinopsis de libros -> tabla documents
5. Generar embeddings de secciones del reglamento -> tabla documents
"""

import asyncio
import csv
import sys
from pathlib import Path

# Agregar el directorio backend/ al path para importar la app
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent.rag.embeddings import get_embeddings_batch
from app.agent.rag.ingest import load_libros_documents, load_reglamento_documents
from app.core.config import get_settings
from app.core.database import get_supabase_client
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger("seed")

DATA_DIR = Path(__file__).parent.parent / "app" / "data"
settings = get_settings()


def load_sedes(client) -> None:
    """Carga las sedes del CSV en la tabla sedes.

    Args:
        client: Cliente Supabase.
    """
    logger.info("Cargando sedes...")
    with open(DATA_DIR / "sedes.csv", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        sedes = [
            {
                "id": int(row["id"]),
                "nombre": row["nombre"],
                "direccion": row["direccion"],
                "horario": row["horario"],
                "latitud": float(row["latitud"]),
                "longitud": float(row["longitud"]),
            }
            for row in reader
        ]
    client.table("sedes").upsert(sedes, on_conflict="id").execute()
    logger.info("✓ %d sedes cargadas", len(sedes))


def load_libros(client) -> None:
    """Carga los libros del CSV en la tabla libros.

    Args:
        client: Cliente Supabase.
    """
    logger.info("Cargando libros...")
    with open(DATA_DIR / "libros.csv", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        libros = [
            {
                "id": int(row["id"]),
                "titulo": row["titulo"],
                "autor": row["autor"],
                "genero": row["genero"],
                "anio": int(row["anio"]),
                "paginas": int(row["paginas"]),
                "sinopsis": row["sinopsis"],
            }
            for row in reader
        ]
    client.table("libros").upsert(libros, on_conflict="id").execute()
    logger.info("✓ %d libros cargados", len(libros))


def load_ejemplares(client) -> None:
    """Carga los ejemplares del CSV en la tabla ejemplares.

    Args:
        client: Cliente Supabase.
    """
    logger.info("Cargando ejemplares...")
    with open(DATA_DIR / "ejemplares.csv", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        ejemplares = []
        for row in reader:
            ej = {
                "id": int(row["id"]),
                "libro_id": int(row["libro_id"]),
                "sede_id": int(row["sede_id"]),
                "estado": row["estado"],
            }
            if row.get("fecha_devolucion") and row["fecha_devolucion"].strip():
                ej["fecha_devolucion"] = row["fecha_devolucion"].strip()
            ejemplares.append(ej)

    client.table("ejemplares").upsert(ejemplares, on_conflict="id").execute()
    logger.info("✓ %d ejemplares cargados", len(ejemplares))


async def load_embeddings(client) -> None:
    """Genera y carga los embeddings de libros y reglamento en la tabla documents.

    Procesa en lotes de 20 para no exceder los rate limits de la API de OpenAI.

    Args:
        client: Cliente Supabase.
    """
    logger.info("Generando embeddings...")

    all_docs = load_libros_documents() + load_reglamento_documents()
    logger.info("Total de documentos a indexar: %d", len(all_docs))

    batch_size = 20
    total_indexed = 0

    for i in range(0, len(all_docs), batch_size):
        batch = all_docs[i:i + batch_size]
        texts = [doc["content"] for doc in batch]

        logger.info(
            "  Procesando lote %d/%d...",
            i // batch_size + 1,
            (len(all_docs) + batch_size - 1) // batch_size,
        )

        embeddings = await get_embeddings_batch(texts)

        records = []
        for doc, embedding in zip(batch, embeddings):
            records.append({
                "content": doc["content"],
                "doc_type": doc["doc_type"],
                "metadata": doc["metadata"],
                "embedding": embedding,
            })

        client.table("documents").upsert(records).execute()
        total_indexed += len(records)

    logger.info("✓ %d documentos indexados con embeddings", total_indexed)


async def main() -> None:
    """Función principal del script de seed."""
    logger.info("=" * 60)
    logger.info("Iniciando seed de BibliotecasBot")
    logger.info("Supabase: %s", settings.supabase_url)
    logger.info("=" * 60)

    client = get_supabase_client()

    load_sedes(client)
    load_libros(client)
    load_ejemplares(client)
    await load_embeddings(client)

    logger.info("=" * 60)
    logger.info("✓ Seed completado exitosamente")
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
