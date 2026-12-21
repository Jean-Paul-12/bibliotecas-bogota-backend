"""Reglas de fechas y choques de reserva."""

from datetime import date

from app.services.reserva_fechas import (
    devolucion_prevista,
    fecha_bogota,
    hay_choque,
    mensaje_confirmacion,
    plan_prestamo,
    se_cruzan,
    validar_fecha_recogida,
    ventana_ocupada,
)


def test_devolucion_es_a_los_15_dias():
    assert devolucion_prevista(date(2026, 12, 25)) == date(2027, 1, 9)


def test_no_acepta_fecha_pasada():
    assert validar_fecha_recogida(date(2026, 12, 1), hoy=date(2026, 12, 20))


def test_acepta_hoy_y_una_fecha_cercana():
    hoy = date(2026, 12, 20)
    assert validar_fecha_recogida(hoy, hoy=hoy) is None
    assert validar_fecha_recogida(date(2026, 12, 28), hoy=hoy) is None


def test_ventanas_del_mismo_dia_se_cruzan():
    assert se_cruzan(date(2026, 12, 25), date(2027, 1, 9), date(2026, 12, 25), date(2027, 1, 9))


def test_reserva_de_un_solo_ejemplar_bloquea_la_misma_fecha():
    reservas = [{
        "id": "r1",
        "status": "reservada",
        "fecha_recogida_programada": "2026-12-25",
    }]
    assert hay_choque(date(2026, 12, 25), reservas, ejemplares_totales=1, ejemplares_prestados_ajenos=0)


def test_otra_fecha_lejana_no_choca_si_el_prestamo_ya_termino():
    reservas = [{
        "id": "r1",
        "status": "reservada",
        "fecha_recogida_programada": "2026-12-21",
    }]
    # 21 dic + 15 días = 5 ene. El 6 de enero ya está libre.
    assert not hay_choque(date(2027, 1, 6), reservas, ejemplares_totales=1, ejemplares_prestados_ajenos=0)


def test_reagendar_no_choca_consigo_misma():
    reservas = [{
        "id": "mia",
        "status": "reservada",
        "fecha_recogida_programada": "2026-12-25",
    }]
    assert not hay_choque(
        date(2026, 12, 26),
        reservas,
        ejemplares_totales=1,
        ejemplares_prestados_ajenos=0,
        excluir_id="mia",
    )


def test_ventana_de_prestamo_usa_la_fecha_limite():
    ventana = ventana_ocupada({
        "status": "en_prestamo",
        "fecha_recogida": "2026-12-20T15:00:00+00:00",
        "fecha_limite_devolucion": "2027-01-04T15:00:00+00:00",
    })
    assert ventana == (date(2026, 12, 20), date(2027, 1, 4))


def test_fin_de_dia_en_utc_sigue_siendo_el_dia_de_bogota():
    # 23:59 del 23 de diciembre en Bogotá es 04:59 UTC del 24.
    assert fecha_bogota("2026-12-24T04:59:00+00:00") == date(2026, 12, 23)
    ventana = ventana_ocupada({
        "status": "reservada",
        "fecha_limite_recogida": "2026-12-24T04:59:00+00:00",
    })
    assert ventana == (date(2026, 12, 23), date(2027, 1, 7))


def test_confirmacion_incluye_reglamento_y_fecha_de_devolucion():
    texto = mensaje_confirmacion("Cien años de soledad", "Sede Suba", date(2026, 12, 25))
    assert "15 días" in texto
    assert "9 de enero de 2027" in texto
    assert "multa" in texto


def test_reserva_posterior_acorta_el_prestamo_hasta_el_dia_anterior():
    reservas = [{
        "id": "r1",
        "status": "reservada",
        "fecha_recogida_programada": "2026-12-24",
    }]
    plan = plan_prestamo(date(2026, 12, 20), reservas, ejemplares_totales=1)
    assert plan.posible
    assert plan.anticipada
    assert plan.devolucion == date(2026, 12, 23)


def test_el_mismo_dia_de_otra_reserva_no_se_puede_tomar():
    reservas = [{
        "id": "r1",
        "status": "reservada",
        "fecha_recogida_programada": "2026-12-24",
    }]
    plan = plan_prestamo(date(2026, 12, 24), reservas, ejemplares_totales=1)
    assert not plan.posible
    assert plan.ocupada_desde == date(2026, 12, 24)


def test_ventana_reservada_respeta_devolucion_anticipada():
    ventana = ventana_ocupada({
        "status": "reservada",
        "fecha_recogida_programada": "2026-12-20",
        "fecha_limite_devolucion": "2026-12-24T04:59:00+00:00",
    })
    assert ventana == (date(2026, 12, 20), date(2026, 12, 23))
