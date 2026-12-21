"""Flujo determinista de reserva (el LLM no decide nada aquí).

Dado un libro, decide en qué sede reservar y crea la propuesta
(``pending_action``) que el usuario confirma con un botón en la UI.

Resolución de la sede, en orden:
1. La sede que el usuario nombró (en la clasificación o en el texto).
2. La única sede con ejemplar disponible.
3. La más cercana con ejemplar disponible, si compartió su ubicación.
4. Si hay varias opciones, se le pregunta en cuál sede quiere recogerlo.

El texto de la respuesta también se arma aquí, con datos reales de la BD,
para evitar frases como "no puedo reservar desde aquí".
"""

import re
import unicodedata
from typing import Any, Dict, List, Optional

from app.agent.guardrails.actions import check_tool_allowed
from app.agent.tools.registry import TOOLS
from app.agent.tools.sede_mas_cercana import haversine_km
from app.repositories.reservation_repository import PRESTAMO_DIAS, RECOGIDA_DIAS


def _norm(text: str) -> str:
    """Minúsculas y sin tildes, para comparar nombres de sede."""
    base = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _sede_corta(nombre: str) -> str:
    """'Sede Chapinero' -> 'chapinero' (normalizado)."""
    return re.sub(r"^sede\s+", "", _norm(nombre)).strip()


def _match_sede(sedes: List[Dict[str, Any]], *textos: Optional[str]) -> Optional[Dict[str, Any]]:
    """Busca la sede cuyo nombre corto aparece (palabra completa) en alguno de los textos."""
    for texto in textos:
        if not texto:
            continue
        t = f" {_norm(texto)} "
        for s in sedes:
            corto = _sede_corta(s["nombre"])
            if corto and re.search(rf"(?<!\w){re.escape(corto)}(?!\w)", t):
                return s
    return None


def _lista_sedes(sedes: List[Dict[str, Any]]) -> str:
    return ", ".join(f"**{s['nombre']}**" for s in sedes)


async def preparar_reserva(
    libro_id: Optional[int],
    titulo_hint: Optional[str],
    sede_hint: Optional[str],
    mensaje: str,
    user_id: str,
    user_name: str,
    location: Optional[Dict[str, float]],
    tool_calls_count: int = 0,
) -> Dict[str, Any]:
    """Resuelve libro + sede y crea la propuesta de reserva si es posible.

    Args:
        libro_id: Libro ya resuelto (ordinal o libro en foco), si lo hay.
        titulo_hint: Título nombrado por el usuario (tiene prioridad sobre el foco).
        sede_hint: Sede nombrada en la clasificación.
        mensaje: Mensaje original (para detectar la sede si el usuario solo la nombra).
        user_id: UUID del usuario autenticado.
        user_name: Nombre para personalizar el texto.
        location: Coordenadas del usuario (opcional).
        tool_calls_count: Tools ya usadas en este turno (límite de guardrails).

    Returns:
        ``tool_data`` con ``reserva_mensaje`` (texto final) y, según el caso,
        ``reserva_propuesta`` (hay confirmación pendiente) o
        ``reserva_necesita_sede`` (se pregunta la sede). Siempre incluye
        ``libro`` cuando se pudo identificar.
    """
    n = user_name or "lector"
    calls = tool_calls_count

    # 1) ¿Qué libro? título explícito > ordinal/foco
    if titulo_hint:
        if check_tool_allowed("buscar_libros", calls).is_allowed:
            encontrados = await TOOLS["buscar_libros"](
                titulo=titulo_hint, autor=None, tema=None, max_paginas=None
            )
            calls += 1
            if encontrados:
                libro_id = encontrados[0]["id"]
    if not libro_id:
        return {
            "reserva_mensaje": (
                f"¡Con gusto, {n}! 📚 ¿Cuál libro quieres reservar? Búscalo primero "
                "(por ejemplo «libros de García Márquez») y luego dime «reserva el primero»."
            )
        }

    # 2) Disponibilidad real por sede
    if not check_tool_allowed("disponibilidad", calls).is_allowed:
        return {"reserva_mensaje": f"{n}, intenta de nuevo en un momento."}
    data: Dict[str, Any] = await TOOLS["disponibilidad"](libro_id=libro_id)
    calls += 1
    libro = data.get("libro")
    if not libro:
        return {"reserva_mensaje": f"{n}, no encontré ese libro en el catálogo."}
    titulo = libro["titulo"]

    sedes_mapa: List[Dict[str, Any]] = data.get("sedes_mapa") or []
    disponibles = [s for s in sedes_mapa if s.get("tiene_disponible")]

    if not disponibles:
        data["reserva_mensaje"] = (
            f"{n}, ahora mismo no hay ejemplares disponibles de **{titulo}** en ninguna "
            "sede 😕. Abajo ves cuándo vuelve cada ejemplar; cuando haya uno libre, "
            "dime «reserva» y lo dejo listo."
        )
        return data

    # 3) ¿Qué sede?
    elegida = _match_sede(disponibles, sede_hint, mensaje)
    sede_pedida_sin_stock = None
    if not elegida:
        pedida = _match_sede(sedes_mapa, sede_hint, mensaje)
        if pedida:  # nombró una sede, pero ahí no hay ejemplar libre
            sede_pedida_sin_stock = pedida
    if not elegida and not sede_pedida_sin_stock:
        if len(disponibles) == 1:
            elegida = disponibles[0]
        elif location:
            elegida = min(
                disponibles,
                key=lambda s: haversine_km(location["lat"], location["lng"], s["lat"], s["lng"]),
            )

    if not elegida:
        prefijo = (
            f"{n}, en **{sede_pedida_sin_stock['nombre']}** no hay ejemplar libre de **{titulo}**. "
            if sede_pedida_sin_stock
            else f"¡Perfecto, {n}! **{titulo}** está disponible en varias sedes. "
        )
        data["reserva_necesita_sede"] = True
        data["reserva_mensaje"] = (
            f"{prefijo}Puedes recogerlo en: {_lista_sedes(disponibles)}.\n\n"
            "¿En cuál prefieres recogerlo? Dime el nombre o comparte tu ubicación en el mapa "
            "y te sugiero la más cercana 📍"
        )
        return data

    # 4) Crear la propuesta (HITL: aún no se guarda nada)
    if not check_tool_allowed("proponer_reserva", calls).is_allowed:
        return {"reserva_mensaje": f"{n}, intenta de nuevo en un momento."}
    propuesta = await TOOLS["proponer_reserva"](
        libro_id=libro_id, sede_id=elegida["id"], user_id=user_id
    )

    error = propuesta.get("error")
    if error == "ya_reservado":
        data["reserva_mensaje"] = (
            f"{n}, ya tienes una reserva activa de **{titulo}**. "
            "Revísala en **Mi Estantería** 📖"
        )
        return data
    if error == "limite_libros":
        data["reserva_mensaje"] = (
            f"{n}, según el reglamento puedes tener hasta 3 libros al mismo tiempo y ya "
            "llegaste al límite. Devuelve uno (puedes simularlo en **Mi Estantería**) y "
            "con gusto reservamos este."
        )
        return data
    if error:
        data["reserva_mensaje"] = f"{n}, no pude preparar la reserva: {error}"
        return data

    # Solo la sede elegida en el mapa; sin tabla de disponibilidad en este caso
    data["sedes_mapa"] = [elegida]
    data["ejemplares"] = []
    data["reserva_propuesta"] = {
        **propuesta,
        "dias_recogida": RECOGIDA_DIAS,
        "dias_prestamo": PRESTAMO_DIAS,
    }
    data["reserva_mensaje"] = (
        f"¡Listo, {n}! 🎉 Dejé preparada tu reserva de **{titulo}** en **{elegida['nombre']}**.\n\n"
        f"Confírmala con el botón de abajo (la propuesta vence en 10 minutos). "
        "Elige si lo recoges **hoy** o una **fecha específica**, y confírmalo. "
        f"Después tendrás **{PRESTAMO_DIAS} días** de préstamo, contados desde el día de recogida."
    )
    return data
