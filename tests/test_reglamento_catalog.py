"""Tests de detección de sección del reglamento."""

from app.services.reglamento_catalog import (
    detect_reglamento_tema,
    forced_reglamento_slug,
    is_late_return_question,
    is_loss_damage_question,
)


class TestDetectReglamentoTema:
    def test_prestamo_dias(self):
        assert detect_reglamento_tema("¿Cuántos días puedo tenerlo prestado?") == "prestamo"

    def test_retrasos_devuelvo_tarde(self):
        assert detect_reglamento_tema("¿Y si lo devuelvo tarde?") == "retrasos_multas"

    def test_no_confunde_con_contexto_prestamo(self):
        enriched = "Préstamo: ¿Y si lo devuelvo tarde?"
        # La detección debe usar solo el mensaje del usuario en producción;
        # este caso documenta el empate: prioridad a retrasos_multas
        assert detect_reglamento_tema(enriched) == "retrasos_multas"


class TestIsLateReturnQuestion:
    def test_chip_devuelvo_tarde(self):
        assert is_late_return_question("¿Y si lo devuelvo tarde?")

    def test_que_pasa_si(self):
        assert is_late_return_question("¿Qué pasa si lo devuelvo tarde?")

    def test_no_es_renovacion(self):
        assert not is_late_return_question("¿Puedo renovar el préstamo?")


class TestLossDamageQuestion:
    def test_pierdo_libro(self):
        assert is_loss_damage_question("¿Qué pasa si pierdo un libro?")
        assert detect_reglamento_tema("¿Qué pasa si pierdo un libro?") == "dano_perdida"
        assert forced_reglamento_slug("¿Qué pasa si pierdo un libro?") == "dano_perdida"

    def test_dano_explicito(self):
        assert is_loss_damage_question("Dañé un libro ¿qué hago?")