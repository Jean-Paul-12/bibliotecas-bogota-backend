"""Genera SQL de upsert para sedes, libros y ejemplares desde los CSV."""

import csv
from pathlib import Path


def esc(s: str) -> str:
    return s.replace("'", "''")


def main() -> None:
    data_dir = Path(__file__).parent.parent / "app" / "data"
    parts: list[str] = []

    with open(data_dir / "sedes.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    vals = [
        f"({int(r['id'])}, '{esc(r['nombre'])}', '{esc(r['direccion'])}', "
        f"'{esc(r['horario'])}', {r['latitud']}, {r['longitud']})"
        for r in rows
    ]
    parts.append(
        "INSERT INTO sedes (id,nombre,direccion,horario,latitud,longitud) VALUES\n"
        + ",\n".join(vals)
        + "\nON CONFLICT (id) DO UPDATE SET nombre=EXCLUDED.nombre, "
        "direccion=EXCLUDED.direccion, horario=EXCLUDED.horario, "
        "latitud=EXCLUDED.latitud, longitud=EXCLUDED.longitud;"
    )

    with open(data_dir / "libros.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    vals = [
        f"({int(r['id'])}, '{esc(r['titulo'])}', '{esc(r['autor'])}', "
        f"'{esc(r['genero'])}', {int(r['anio'])}, {int(r['paginas'])}, "
        f"'{esc(r['sinopsis'])}')"
        for r in rows
    ]
    parts.append(
        "INSERT INTO libros (id,titulo,autor,genero,anio,paginas,sinopsis) VALUES\n"
        + ",\n".join(vals)
        + "\nON CONFLICT (id) DO UPDATE SET titulo=EXCLUDED.titulo, "
        "autor=EXCLUDED.autor, genero=EXCLUDED.genero, anio=EXCLUDED.anio, "
        "paginas=EXCLUDED.paginas, sinopsis=EXCLUDED.sinopsis;"
    )

    with open(data_dir / "ejemplares.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    vals = []
    for r in rows:
        fd = (
            f"'{r['fecha_devolucion'].strip()}'::date"
            if r.get("fecha_devolucion") and r["fecha_devolucion"].strip()
            else "NULL"
        )
        vals.append(
            f"({int(r['id'])}, {int(r['libro_id'])}, {int(r['sede_id'])}, "
            f"'{r['estado']}', {fd})"
        )
    parts.append(
        "INSERT INTO ejemplares (id,libro_id,sede_id,estado,fecha_devolucion) VALUES\n"
        + ",\n".join(vals)
        + "\nON CONFLICT (id) DO UPDATE SET libro_id=EXCLUDED.libro_id, "
        "sede_id=EXCLUDED.sede_id, estado=EXCLUDED.estado, "
        "fecha_devolucion=EXCLUDED.fecha_devolucion;"
    )

    out = Path(__file__).parent / "_seed_catalog.sql"
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()