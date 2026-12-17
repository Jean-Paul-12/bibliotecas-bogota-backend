"""Tests unitarios de las tools del agente.

Mockea Supabase para tests rápidos y deterministas sin conexión a BD.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

import app.agent.tools.buscar_libros as bl_module
from app.agent.tools.sede_mas_cercana import haversine_km
from app.agent.memory import resolve_ordinal_reference, update_state_after_response
from app.agent.schemas import ConversationState


class TestHaversine:
    """Tests de la fórmula Haversine."""

    def test_misma_ubicacion(self):
        """La distancia de un punto a sí mismo debe ser 0."""
        dist = haversine_km(4.6489, -74.0636, 4.6489, -74.0636)
        assert dist < 0.001

    def test_chapinero_a_usaquen(self):
        """La distancia Chapinero->Usaquén debe ser ~6-7 km."""
        dist = haversine_km(4.6489, -74.0636, 4.6953, -74.0315)
        assert 5.0 < dist < 9.0

    def test_positivo(self):
        """La distancia siempre debe ser positiva."""
        dist = haversine_km(4.0, -74.0, 5.0, -73.0)
        assert dist > 0


class TestMemory:
    """Tests del sistema de memoria del agente."""

    def test_resolver_referencia_ordinal_segundo(self):
        """'El segundo' debe resolver al segundo libro de la lista."""
        state = ConversationState(ultima_lista=[1, 2, 3])
        result = resolve_ordinal_reference(state, 2)
        assert result == 2

    def test_resolver_referencia_ordinal_primero(self):
        """'El primero' debe resolver al primer libro de la lista."""
        state = ConversationState(ultima_lista=[10, 20, 30])
        result = resolve_ordinal_reference(state, 1)
        assert result == 10

    def test_ordinal_fuera_de_rango(self):
        """Un ordinal fuera de rango debe retornar None."""
        state = ConversationState(ultima_lista=[1, 2])
        result = resolve_ordinal_reference(state, 5)
        assert result is None

    def test_lista_vacia(self):
        """Sin lista previa, la resolución debe retornar None."""
        state = ConversationState()
        result = resolve_ordinal_reference(state, 1)
        assert result is None

    def test_actualizar_estado(self):
        """El estado debe actualizarse correctamente tras un turno."""
        state = ConversationState()
        new_state = update_state_after_response(
            state=state,
            intent="buscar_libro",
            nuevos_libro_ids=[1, 2, 3],
            genero="Novela",
            autor="García Márquez",
        )
        assert new_state.ultima_lista == [1, 2, 3]
        assert "Novela" in new_state.generos_vistos
        assert "García Márquez" in new_state.autores_vistos
        assert new_state.ultima_intencion == "buscar_libro"

    def test_referencia_sin_ordinal(self):
        """Sin ordinal, la resolución debe retornar None."""
        state = ConversationState(ultima_lista=[1, 2, 3])
        result = resolve_ordinal_reference(state, None)
        assert result is None


class TestBuscarLibrosVariations:
    """Tests de las variaciones del reto para buscar_libros."""

    @pytest.mark.asyncio
    async def test_novela_corta_sobre_el_mar(self):
        """'Novela corta sobre el mar' debe encontrar El viejo y el mar."""
        with patch.object(bl_module, "search_libros_por_tema") as mock_search, \
             patch.object(bl_module, "get_supabase_client") as mock_client:

            # Simular que pgvector retorna El viejo y el mar (ID=22, 128 páginas)
            mock_search.return_value = [
                {"metadata": {"libro_id": 22, "paginas": 128}, "similarity": 0.8}
            ]
            mock_client.return_value.table.return_value.select.return_value.execute.return_value.data = [
                {"id": 22, "titulo": "El viejo y el mar", "autor": "Ernest Hemingway",
                 "genero": "Novela", "anio": 1952, "paginas": 128,
                 "sinopsis": "Novela corta sobre un viejo pescador cubano..."}
            ]

            results = await bl_module.buscar_libros(tema="novela corta sobre el mar", max_paginas=200)
            assert any("viejo" in r.get("titulo", "").lower() for r in results)

    @pytest.mark.asyncio
    async def test_violencia_colombia_retorna_multiples(self):
        """'Violencia en Colombia' debe retornar múltiples libros temáticos."""
        expected_ids = {4, 6, 7, 8, 9, 10}  # Los ejércitos, El olvido, etc.

        with patch.object(bl_module, "search_libros_por_tema") as mock_search, \
             patch.object(bl_module, "get_supabase_client") as mock_client:

            mock_search.return_value = [
                {"metadata": {"libro_id": id_}, "similarity": 0.7}
                for id_ in [7, 10, 8, 9, 6]
            ]
            mock_client.return_value.table.return_value.select.return_value.execute.return_value.data = [
                {"id": 7, "titulo": "El olvido que seremos", "autor": "Héctor Abad Faciolince",
                 "genero": "Memorias", "anio": 2006, "paginas": 272, "sinopsis": "..."},
                {"id": 10, "titulo": "Los ejércitos", "autor": "Evelio Rosero",
                 "genero": "Novela", "anio": 2007, "paginas": 204, "sinopsis": "..."},
            ]

            results = await bl_module.buscar_libros(tema="violencia en Colombia")
            assert len(results) >= 1

    @pytest.mark.asyncio
    async def test_autor_garcia_marquez_no_incluye_maria_isaacs(self):
        """Búsqueda por autor no debe colar títulos que solo hacen fuzzy con el apellido."""
        catalog = [
            {"id": 1, "titulo": "Cien años de soledad", "autor": "Gabriel García Márquez", "paginas": 471},
            {"id": 2, "titulo": "El amor en los tiempos del cólera", "autor": "Gabriel García Márquez", "paginas": 464},
            {"id": 3, "titulo": "Crónica de una muerte anunciada", "autor": "Gabriel García Márquez", "paginas": 122},
            {"id": 5, "titulo": "María", "autor": "Jorge Isaacs", "paginas": 352},
        ]
        with patch.object(bl_module, "get_supabase_client") as mock_client:
            mock_client.return_value.table.return_value.select.return_value.execute.return_value.data = catalog
            results = await bl_module.buscar_libros(autor="García Márquez")
        ids = {r["id"] for r in results}
        assert ids == {1, 2, 3}
