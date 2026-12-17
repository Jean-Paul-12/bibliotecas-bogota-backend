"""Memoria conversacional de largo plazo: solo hechos útiles para el agente.

Evita llenar la base con saludos o turnos fuera de alcance; genera líneas
compactas con intención y entidades clave para `user_profile.resumen_conversaciones`.
"""

from typing import Any, Dict, List, Optional

# Intenciones que aportan contexto entre sesiones
_MEMORY_INTENTS = frozenset({
    "buscar_libro",
    "disponibilidad",
    "reglamento",
    "consulta_literaria",
    "reserva",
    "recomendacion",
    "sede_cercana",
})

_MAX_RESUMEN_CHARS = 2400
_MAX_LINES = 40


def build_memory_line(
    intent: str,
    user_message: str,
    *,
    titulo: Optional[str] = None,
    autor: Optional[str] = None,
    tema: Optional[str] = None,
    libro_titulo: Optional[str] = None,
    reglamento_tema: Optional[str] = None,
) -> Optional[str]:
    """Construye una línea de memoria si el turno aporta contexto útil.

    Args:
        intent: Intención clasificada del turno.
        user_message: Mensaje del usuario (recortado).
        titulo: Título de libro mencionado.
        autor: Autor mencionado.
        tema: Tema literario.
        libro_titulo: Título del libro focal tras tools.
        reglamento_tema: Sección del reglamento consultada.

    Returns:
        Línea para anexar al resumen, o None si no debe persistirse.
    """
    if intent not in _MEMORY_INTENTS:
        return None

    msg = " ".join(user_message.split())[:120]
    parts: List[str] = []

    if intent == "buscar_libro":
        q = titulo or autor or tema or msg
        parts.append(f"Buscó: {q}")
    elif intent == "disponibilidad":
        label = libro_titulo or titulo or "un libro"
        parts.append(f"Consultó disponibilidad de «{label}»")
    elif intent == "sede_cercana":
        label = libro_titulo or titulo or "un libro"
        parts.append(f"Preguntó sede cercana para «{label}»")
    elif intent == "reglamento":
        tema_r = reglamento_tema or msg
        parts.append(f"Duda de reglamento: {tema_r}")
    elif intent == "reserva":
        label = libro_titulo or titulo or "un libro"
        parts.append(f"Interés en reservar «{label}»")
    elif intent == "recomendacion":
        parts.append(f"Pidió recomendaciones ({tema or 'general'})")
    elif intent == "consulta_literaria":
        q = autor or titulo or tema or msg
        parts.append(f"Consulta literaria: {q}")

    if not parts:
        return None
    return " · ".join(parts)


def libro_titulo_from_tool_data(tool_data: Dict[str, Any]) -> Optional[str]:
    """Extrae el título del libro desde los resultados de una tool."""
    libro = tool_data.get("libro")
    if isinstance(libro, dict) and libro.get("titulo"):
        return str(libro["titulo"])
    libros = tool_data.get("libros")
    if isinstance(libros, list) and libros and isinstance(libros[0], dict):
        return libros[0].get("titulo")
    return None


def merge_resumen(existing: Optional[str], new_line: str) -> str:
    """Añade una línea al resumen evitando duplicados y recortando tamaño."""
    if not new_line.strip():
        return (existing or "").strip()

    lines: List[str] = []
    if existing:
        lines = [ln.strip() for ln in existing.split("\n") if ln.strip()]

    if new_line not in lines:
        lines.append(new_line)

    if len(lines) > _MAX_LINES:
        lines = lines[-_MAX_LINES:]

    merged = "\n".join(lines)
    if len(merged) > _MAX_RESUMEN_CHARS:
        merged = merged[-_MAX_RESUMEN_CHARS:]
        if "\n" in merged:
            merged = merged.split("\n", 1)[-1]
    return merged.strip()


def slim_message_payload(agent_response: Any) -> Dict[str, Any]:
    """Payload reducido para mensajes en BD (sin volcar todo el AgentResponse)."""
    data: Dict[str, Any] = {
        "intent": agent_response.intent,
        "libro_id": agent_response.libro_id,
        "entidades": agent_response.entidades.model_dump(mode="json"),
        "respuesta": agent_response.respuesta,
        "fuentes": [f.model_dump(mode="json") for f in agent_response.fuentes],
        "reglamento_tema": agent_response.reglamento_tema,
    }
    if agent_response.intent == "reglamento" and agent_response.reglamento_secciones:
        data["reglamento_secciones"] = [
            s.model_dump(mode="json") for s in agent_response.reglamento_secciones
        ]
    if agent_response.libros:
        data["libros"] = [lib.model_dump(mode="json") for lib in agent_response.libros]
    if agent_response.resultados:
        data["resultados"] = [r.model_dump(mode="json") for r in agent_response.resultados]
    if agent_response.sedes_mapa:
        data["sedes_mapa"] = [s.model_dump(mode="json") for s in agent_response.sedes_mapa]
    return data