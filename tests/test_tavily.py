"""Tests de búsqueda web literaria (Tavily)."""

import pytest
from unittest.mock import AsyncMock, patch

from app.agent.guardrails.literature_web import should_use_tavily, build_tavily_query
from app.agent.schemas import IntentClassification
from app.services import tavily_client as tc


class TestLiteratureWebGuard:
    def test_consulta_literaria_con_autor(self):
        clf = IntentClassification(intent="consulta_literaria", autor="Gabriel García Márquez")
        assert should_use_tavily("¿Quién fue García Márquez?", clf, api_configured=True)

    def test_fuera_de_intent_no_web(self):
        clf = IntentClassification(intent="buscar_libro", autor="García Márquez")
        assert not should_use_tavily("libros de García Márquez", clf, api_configured=True)

    def test_off_topic_blocked(self):
        clf = IntentClassification(intent="consulta_literaria", tema="finanzas")
        assert not should_use_tavily("precio del bitcoin hoy", clf, api_configured=True)

    def test_build_query_from_entities(self):
        clf = IntentClassification(
            intent="consulta_literaria",
            autor="Gabriel García Márquez",
            tema="realismo mágico",
        )
        q = build_tavily_query(clf, "cuéntame")
        assert "García Márquez" in q
        assert "realismo" in q


@pytest.mark.asyncio
async def test_tavily_search_normalizes_response():
    fake_response = type("R", (), {})()
    fake_response.raise_for_status = lambda: None
    fake_response.json = lambda: {
        "answer": "Resumen breve.",
        "results": [
            {"title": "Artículo", "url": "https://ejemplo.com/a", "content": "Texto", "score": 0.9},
        ],
    }

    with patch.object(tc, "get_settings") as mock_settings:
        mock_settings.return_value.tavily_api_key = "tvly-test"
        mock_settings.return_value.tavily_max_results = 5
        with patch("app.services.tavily_client.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = None
            mock_client.post = AsyncMock(return_value=fake_response)
            mock_client_cls.return_value = mock_client

            out = await tc.tavily_search("Premio Nobel literatura 2024")
            assert out["ok"] is True
            assert out["answer"] == "Resumen breve."
            assert len(out["results"]) == 1
            assert out["results"][0]["url"].startswith("https://")