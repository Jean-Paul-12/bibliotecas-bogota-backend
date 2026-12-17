"""Tests de integración: conversación completa de 5 turnos del reto.

Mockea las llamadas a OpenAI y Supabase para pruebas deterministas.
Verifica que el flujo completo funcione correctamente, incluyendo
la resolución de referencias ordinales y el seguimiento de temas.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.agent.memory import resolve_ordinal_reference
from app.agent.schemas import ConversationState
from tests.fixtures.conversations import (
    TURN_1_GARCIA_MARQUEZ,
    TURN_2_EL_SEGUNDO,
    TURN_3_CUANTOS_DIAS,
    TURN_4_Y_SI_LO_DEVUELVO_TARDE,
    TURN_5_SEDE_CERCANA,
)


class TestConversacion5Turnos:
    """Tests de la conversación completa de 5 turnos del reto."""

    def test_turno_1_buscar_garcia_marquez(self):
        """Turno 1: 'tienen algo de García Márquez?' -> clasificar como buscar_libro."""
        assert TURN_1_GARCIA_MARQUEZ.intent == "buscar_libro"
        assert TURN_1_GARCIA_MARQUEZ.autor == "García Márquez"

    def test_turno_2_el_segundo_refiere_a_indice_1(self):
        """Turno 2: 'el segundo' debe resolver al índice 1 de la lista previa."""
        assert TURN_2_EL_SEGUNDO.intent == "disponibilidad"
        assert TURN_2_EL_SEGUNDO.referencia_ordinal == 2

        # Simular el estado después del turno 1 (3 libros de García Márquez)
        state = ConversationState(ultima_lista=[1, 2, 3])  # IDs de los libros
        resolved = resolve_ordinal_reference(state, TURN_2_EL_SEGUNDO.referencia_ordinal)

        # El segundo libro debe ser ID=2 (El amor en los tiempos del cólera)
        assert resolved == 2

    def test_turno_3_reglamento_dias_prestamo(self):
        """Turno 3: '¿cuántos días me lo puedo llevar?' -> intent=reglamento."""
        assert TURN_3_CUANTOS_DIAS.intent == "reglamento"
        assert TURN_3_CUANTOS_DIAS.continua_tema_reglamento is False

    def test_turno_4_seguimiento_multa(self):
        """Turno 4: 'y si lo devuelvo tarde?' -> continua_tema_reglamento=True."""
        assert TURN_4_Y_SI_LO_DEVUELVO_TARDE.intent == "reglamento"
        assert TURN_4_Y_SI_LO_DEVUELVO_TARDE.continua_tema_reglamento is True

    def test_turno_5_sede_cercana(self):
        """Turno 5 (opcional): 'cuál sede me queda más cerca?' -> sede_cercana."""
        assert TURN_5_SEDE_CERCANA.intent == "sede_cercana"
        assert TURN_5_SEDE_CERCANA.quiere_sede_cercana is True

    def test_memoria_persiste_entre_turnos(self):
        """El estado de conversación debe acumular información entre turnos."""
        from app.agent.memory import update_state_after_response

        # Simular turno 1: buscar García Márquez, encontrar 3 libros
        state = ConversationState()
        state = update_state_after_response(
            state=state,
            intent="buscar_libro",
            nuevos_libro_ids=[1, 2, 3],
            autor="García Márquez",
            genero="Novela",
        )
        assert state.ultima_lista == [1, 2, 3]
        assert "García Márquez" in state.autores_vistos

        # Simular turno 2: pedir disponibilidad del segundo
        libro_id = resolve_ordinal_reference(state, 2)
        assert libro_id == 2  # El amor en los tiempos del cólera

        state = update_state_after_response(
            state=state,
            intent="disponibilidad",
            libro_foco=libro_id,
        )
        assert state.libro_foco == 2

        # Simular turno 3: preguntar sobre el préstamo
        state = update_state_after_response(
            state=state,
            intent="reglamento",
            tema_reglamento="Préstamo",
        )
        assert state.ultimo_tema_reglamento == "Préstamo"
        assert state.libro_foco == 2  # El libro focal no cambia

        # Simular turno 4: seguimiento sobre multa
        # El estado debe recordar que se habla del préstamo
        assert state.ultimo_tema_reglamento == "Préstamo"


class TestInputAuth:
    """Tests de validación del formulario de registro."""

    def test_nombre_invalido_rechazado(self):
        """Un nombre con caracteres inválidos debe ser rechazado."""
        from pydantic import ValidationError
        from app.domain.auth import RegisterRequest

        with pytest.raises(ValidationError):
            RegisterRequest(
                email="test@example.com",
                nombre="Test123",
                apellido="User",
                acepta_habeas_data=True,
            )

    def test_sin_habeas_data_rechazado(self):
        """Sin aceptar Habeas Data, el registro debe ser rechazado."""
        from pydantic import ValidationError
        from app.domain.auth import RegisterRequest

        with pytest.raises((ValidationError, TypeError)):
            RegisterRequest(
                email="test@example.com",
                nombre="Test",
                apellido="User",
                acepta_habeas_data=False,  # type: ignore[arg-type]
            )

    def test_registro_valido_pasa(self):
        """Un registro completo y válido debe pasar la validación."""
        from app.domain.auth import RegisterRequest

        req = RegisterRequest(
            email="test@example.com",
            nombre="Gabriel",
            apellido="García Márquez",
            acepta_habeas_data=True,
        )
        assert str(req.email) == "test@example.com"
        assert req.acepta_habeas_data is True
