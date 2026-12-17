"""Tests de las reglas del Pasaporte Lector (insignias)."""

from app.services.badges import (
    ALL_BADGES,
    calcular_insignias_consulta,
    evaluar_insignias_consulta,
    otorgar_insignia,
)


def _libro(id_: int, autor: str, genero: str) -> dict:
    return {"id": id_, "autor": autor, "genero": genero}


class _Result:
    def __init__(self, data):
        self.data = data


class FakeSupabase:
    """Cliente Supabase mínimo en memoria para user_badges / user_profile / libros."""

    def __init__(self, libros, consultados=None, badges=None):
        self.tables = {
            "libros": list(libros),
            "user_profile": (
                [{"user_id": "u1", "libros_consultados": consultados}] if consultados is not None else []
            ),
            "user_badges": list(badges or []),
        }

    def table(self, name):
        return _Query(self.tables, name)


class _Query:
    def __init__(self, tables, name):
        self.tables, self.name = tables, name
        self.filters, self.insert_row, self.in_ids = [], None, None

    def select(self, *_a, **_k):
        return self

    def eq(self, col, val):
        self.filters.append((col, val))
        return self

    def in_(self, col, vals):
        self.in_ids = (col, set(vals))
        return self

    def insert(self, row):
        self.insert_row = row
        return self

    def execute(self):
        rows = self.tables[self.name]
        if self.insert_row is not None:
            rows.append(self.insert_row)
            return _Result([self.insert_row])
        out = [r for r in rows if all(r.get(c) == v for c, v in self.filters)]
        if self.in_ids:
            col, ids = self.in_ids
            out = [r for r in out if r.get(col) in ids]
        return _Result(out)


def test_todas_las_insignias_definidas():
    ids = {b.badge_id for b in ALL_BADGES}
    assert ids == {"primera_reserva", "explorador_generos", "lector_latinoamericano", "test_completado"}


def test_tres_generos_distintos_otorga_explorador():
    libros = [_libro(1, "A", "Novela"), _libro(2, "B", "Cuentos"), _libro(3, "C", "Ensayo")]
    assert "explorador_generos" in calcular_insignias_consulta(libros)


def test_dos_generos_no_otorga_explorador():
    libros = [_libro(1, "A", "Novela"), _libro(2, "B", "novela"), _libro(3, "C", "Cuentos")]
    assert "explorador_generos" not in calcular_insignias_consulta(libros)


def test_tres_libros_latam_otorga_lector_latinoamericano():
    libros = [
        _libro(1, "Gabriel García Márquez", "Novela"),
        _libro(11, "Juan Rulfo", "Novela"),
        _libro(12, "Jorge Luis Borges", "Cuentos"),
    ]
    assert "lector_latinoamericano" in calcular_insignias_consulta(libros)


def test_autores_no_latam_no_cuentan():
    libros = [
        _libro(17, "Ray Bradbury", "Ciencia ficción"),
        _libro(18, "Aldous Huxley", "Ciencia ficción"),
        _libro(19, "George Orwell", "Ciencia ficción"),
        _libro(1, "Gabriel García Márquez", "Novela"),
    ]
    assert "lector_latinoamericano" not in calcular_insignias_consulta(libros)


def test_otorgar_es_idempotente_y_marca_nueva():
    client = FakeSupabase([])
    assert otorgar_insignia(client, "u1", "test_completado") is True
    assert otorgar_insignia(client, "u1", "test_completado") is False
    filas = client.tables["user_badges"]
    assert len(filas) == 1 and filas[0]["vista"] is False


def test_evaluar_otorga_desde_el_perfil():
    libros = [
        _libro(1, "Gabriel García Márquez", "Novela"),
        _libro(11, "Juan Rulfo", "Novela"),
        _libro(12, "Jorge Luis Borges", "Cuentos"),
        _libro(23, "Yuval Noah Harari", "Ensayo"),
    ]
    client = FakeSupabase(libros, consultados=[1, 11, 12, 23])
    nuevas = evaluar_insignias_consulta(client, "u1")
    assert set(nuevas) == {"explorador_generos", "lector_latinoamericano"}
    # Segunda evaluación: no vuelve a otorgar
    assert evaluar_insignias_consulta(client, "u1") == []


def test_evaluar_sin_perfil_no_falla():
    client = FakeSupabase([], consultados=None)
    assert evaluar_insignias_consulta(client, "u1") == []
