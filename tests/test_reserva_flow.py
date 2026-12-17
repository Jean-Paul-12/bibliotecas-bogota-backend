"""Tests del flujo de reserva: libro -> sede -> propuesta (sin LLM)."""

from unittest.mock import AsyncMock, patch

import pytest

import app.agent.reserva_flow as rf

LIBRO = {"id": 7, "titulo": "El amor en los tiempos del cólera"}
SEDE_USAQUEN = {"id": 1, "nombre": "Sede Usaquén", "direccion": "Cra 7", "horario": "", "lat": 4.69, "lng": -74.03, "tiene_disponible": True}
SEDE_SUBA = {"id": 2, "nombre": "Sede Suba", "direccion": "Av Suba", "horario": "", "lat": 4.74, "lng": -74.08, "tiene_disponible": True}
SEDE_KENNEDY = {"id": 3, "nombre": "Sede Kennedy", "direccion": "Av 1", "horario": "", "lat": 4.62, "lng": -74.15, "tiene_disponible": False}

PROPUESTA = {
    "pending_id": "p-1",
    "libro_id": 7,
    "sede_id": 1,
    "libro_titulo": LIBRO["titulo"],
    "sede_nombre": "Sede Usaquén",
    "expires_at": "2026-12-16T23:59:00+00:00",
}


def _tools(sedes, propuesta=None):
    async def disponibilidad(libro_id):
        return {"libro": LIBRO, "ejemplares": [{"sede": s["nombre"], "sede_id": s["id"], "estado": "disponible"} for s in sedes], "sedes_mapa": [dict(s) for s in sedes]}

    return {
        "disponibilidad": disponibilidad,
        "proponer_reserva": AsyncMock(return_value=propuesta or PROPUESTA),
        "buscar_libros": AsyncMock(return_value=[LIBRO]),
    }


async def _run(tools, **kw):
    args = dict(libro_id=7, titulo_hint=None, sede_hint=None, mensaje="reserva el primero",
                user_id="u-1", user_name="Jean Paul", location=None)
    args.update(kw)
    with patch.object(rf, "TOOLS", tools):
        return await rf.preparar_reserva(**args)


@pytest.mark.asyncio
async def test_una_sola_sede_disponible_propone_reserva():
    out = await _run(_tools([SEDE_USAQUEN, SEDE_KENNEDY]))
    assert out["reserva_propuesta"]["pending_id"] == "p-1"
    assert out["sedes_mapa"][0]["nombre"] == "Sede Usaquén"
    assert "no puedo" not in out["reserva_mensaje"].lower()
    assert "Confírmala" in out["reserva_mensaje"]


@pytest.mark.asyncio
async def test_varias_sedes_sin_pista_pregunta_sede():
    tools = _tools([SEDE_USAQUEN, SEDE_SUBA])
    out = await _run(tools)
    assert out["reserva_necesita_sede"] is True
    assert "reserva_propuesta" not in out
    tools["proponer_reserva"].assert_not_called()


@pytest.mark.asyncio
async def test_sede_nombrada_en_el_texto_sin_tildes():
    tools = _tools([SEDE_USAQUEN, SEDE_SUBA], {**PROPUESTA, "sede_id": 2, "sede_nombre": "Sede Suba"})
    out = await _run(tools, mensaje="en suba por favor")
    tools["proponer_reserva"].assert_awaited_once_with(libro_id=7, sede_id=2, user_id="u-1")
    assert out["reserva_propuesta"]["sede_nombre"] == "Sede Suba"


@pytest.mark.asyncio
async def test_ubicacion_elige_la_sede_mas_cercana():
    tools = _tools([SEDE_USAQUEN, SEDE_SUBA])
    await _run(tools, location={"lat": 4.741, "lng": -74.081})  # pegado a Suba
    assert tools["proponer_reserva"].await_args.kwargs["sede_id"] == 2


@pytest.mark.asyncio
async def test_sede_pedida_sin_ejemplar_ofrece_alternativas():
    out = await _run(_tools([SEDE_USAQUEN, SEDE_SUBA, SEDE_KENNEDY]), sede_hint="Kennedy")
    assert out["reserva_necesita_sede"] is True
    assert "Kennedy" in out["reserva_mensaje"]


@pytest.mark.asyncio
async def test_sin_ejemplares_no_propone():
    out = await _run(_tools([SEDE_KENNEDY]))
    assert "reserva_propuesta" not in out
    assert "no hay ejemplares" in out["reserva_mensaje"]


@pytest.mark.asyncio
async def test_sin_libro_pide_aclaracion():
    out = await _run(_tools([SEDE_USAQUEN]), libro_id=None)
    assert "¿Cuál libro" in out["reserva_mensaje"]


@pytest.mark.asyncio
async def test_titulo_explicito_tiene_prioridad_sobre_el_foco():
    tools = _tools([SEDE_USAQUEN])
    tools["buscar_libros"].return_value = [{"id": 7, "titulo": LIBRO["titulo"]}]
    await _run(tools, libro_id=99, titulo_hint="amor en los tiempos")
    assert tools["proponer_reserva"].await_args.kwargs["libro_id"] == 7


@pytest.mark.asyncio
async def test_ya_reservado_y_limite_de_libros():
    ya = _tools([SEDE_USAQUEN], {"error": "ya_reservado"})
    assert "ya tienes una reserva" in (await _run(ya))["reserva_mensaje"]
    lim = _tools([SEDE_USAQUEN], {"error": "limite_libros"})
    assert "3 libros" in (await _run(lim))["reserva_mensaje"]
