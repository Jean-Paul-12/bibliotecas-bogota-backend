"""Tests de normalización de búsqueda por autor."""

import pytest
from unittest.mock import AsyncMock, patch

import app.agent.tools.buscar_libros as bl_module
from app.agent.tools.buscar_libros import filter_libros_por_autor
from app.agent.author_query import (
    extract_autor_from_message,
    normalize_catalog_search,
    tema_parece_autor,
)
from app.agent.schemas import IntentClassification


class TestAuthorQuery:
    def test_extract_muéstrame_libros_de_garcia(self):
        assert extract_autor_from_message("Muéstrame libros de García Márquez") == (
            "Gabriel García Márquez"
        )

    def test_tema_parece_autor(self):
        assert tema_parece_autor("García Márquez")
        assert not tema_parece_autor("novela corta sobre el mar")

    def test_normalize_tema_to_autor(self):
        clf = IntentClassification(
            intent="buscar_libro",
            tema="García Márquez",
        )
        _t, autor, tema = normalize_catalog_search(clf, "Muéstrame libros de García Márquez")
        assert autor == "Gabriel García Márquez"
        assert tema is None

    @pytest.mark.asyncio
    async def test_buscar_con_solo_tema_autor(self):
        catalog = [
            {"id": 1, "titulo": "Cien años de soledad", "autor": "Gabriel García Márquez", "paginas": 471},
            {"id": 3, "titulo": "Crónica de una muerte anunciada", "autor": "Gabriel García Márquez", "paginas": 122},
            {"id": 5, "titulo": "María", "autor": "Jorge Isaacs", "paginas": 352},
        ]
        with patch.object(bl_module, "get_supabase_client") as mock_client:
            mock_client.return_value.table.return_value.select.return_value.execute.return_value.data = catalog
            results = await bl_module.buscar_libros(tema="García Márquez")
        ids = {r["id"] for r in results}
        assert 5 not in ids
        assert ids <= {1, 3}

    def test_filter_libros_por_autor_quita_isaacs(self):
        catalog = [
            {"id": 1, "titulo": "Cien años de soledad", "autor": "Gabriel García Márquez"},
            {"id": 5, "titulo": "María", "autor": "Jorge Isaacs"},
        ]
        out = filter_libros_por_autor(catalog, "García Márquez")
        assert [b["id"] for b in out] == [1]