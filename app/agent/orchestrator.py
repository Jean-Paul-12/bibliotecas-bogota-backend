"""Orquestador del agente conversacional.

Implementa el flujo completo de un turno de conversación:

1. Guardrail de entrada (input.py)
2. Clasificación de intención con Structured Output (OpenAI)
3. Resolución de referencias ordinales (memoria Python, no LLM)
4. Ejecución de la tool apropiada (allowlist + validación de args)
5. Redacción de la respuesta con LLM anclado en datos de las tools
6. Guardrail de salida (output.py)
7. Actualización del estado de conversación en Supabase

El LLM solo interviene en pasos 2 y 5. Todos los datos son
deterministas (Python + DB), no dependen de la memoria del modelo.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from openai import AsyncOpenAI

from app.agent.guardrails.actions import check_tool_allowed, validate_tool_arguments
from app.agent.guardrails.governance import (
    SAFE_RESPONSE_BLOCKED,
    SAFE_RESPONSE_OUT_OF_SCOPE,
    log_audit_event,
)
from app.agent.guardrails.input import validate_input
from app.agent.guardrails.output import validate_output
from app.agent.author_query import normalize_catalog_search
from app.agent.guardrails.literature_web import build_tavily_query, should_use_tavily
from app.agent.conversation_memory import (
    build_memory_line,
    libro_titulo_from_tool_data,
    slim_message_payload,
)
from app.agent.openai_compat import build_chat_completion_params
from app.agent.memory import (
    build_context_summary,
    resolve_ordinal_reference,
    update_state_after_response,
)
from app.repositories.user_repository import (
    append_resumen_conversaciones,
    get_resumen_conversaciones,
)
from app.agent.schemas import ConversationState, IntentClassification
from app.agent.reserva_flow import preparar_reserva
from app.agent.tools.buscar_libros import filter_libros_por_autor
from app.agent.tools.listar_sedes_mapa import listar_sedes_mapa
from app.agent.tools.registry import TOOL_ARG_SCHEMAS, TOOLS
from app.core.config import get_settings
from app.core.database import get_supabase_client
from app.core.logging import get_logger
from app.domain.chat import (
    AccionPendiente,
    AgentResponse,
    DisponibilidadItem,
    EntidadesExtraidas,
    FuenteInfo,
    LibroResultado,
    ReglamentoSeccionItem,
    RecomendacionItem,
    SedeMapaItem,
)
from app.services.badges import evaluar_insignias_consulta
from app.services.reglamento_catalog import (
    build_reglamento_tool_payload,
    detect_reglamento_tema,
    forced_reglamento_slug,
    get_section_by_slug,
    load_reglamento_sections,
)

logger = get_logger(__name__)
settings = get_settings()

_PROMPTS_DIR = Path(__file__).parent / "prompts"


def _load_prompt(filename: str) -> str:
    """Carga un prompt versionado desde el directorio de prompts.

    Args:
        filename: Nombre del archivo de prompt.

    Returns:
        Contenido del prompt.
    """
    return (_PROMPTS_DIR / filename).read_text(encoding="utf-8")


def _clean_reglamento_fragment(text: Optional[str], limit: int = 400) -> Optional[str]:
    """Quita encabezados markdown y recorta fragmentos para la UI."""
    if not text:
        return None
    import re as _re

    cleaned = _re.sub(r"^#+\s*", "", text.strip())
    cleaned = _re.sub(r"\n#+\s*", "\n", cleaned)
    return cleaned[:limit] if cleaned else None


def _render_prompt(template: str, **values: str) -> str:
    """Sustituye placeholders ``{clave}`` sin usar str.format.

    Evita errores si el historial o el JSON de tools incluyen llaves literales.
    """
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace("{" + key + "}", value if value is not None else "")
    return rendered


_MAP_KEYWORDS = (
    "ubicación",
    "ubicacion",
    "dirección",
    "direccion",
    "dónde queda",
    "donde queda",
    "dónde está",
    "donde esta",
    "donde quedo",
    "en qué parte",
    "en que parte",
    "mapa",
    "cómo llego",
    "como llego",
    "cómo llegar",
    "como llegar",
    "google maps",
    "llegar a la biblioteca",
    "llegar a la sede",
)

_SEDE_LIST_KEYWORDS = (
    "qué sedes",
    "que sedes",
    "cuáles sedes",
    "cuales sedes",
    "lista de sedes",
    "sedes hay",
    "sedes tiene",
    "sedes tienen",
    "nuestras sedes",
    "las sedes de",
    "cuántas sedes",
    "cuantas sedes",
)

_FAKE_SEDE_PHRASES = (
    "biblioteca pública",
    "biblioteca publica",
    "virgilio barco",
    "el tunal",
    "el tintal",
    "manuel zapata",
    "la victoria",
    "santo domingo",
)


def _message_requests_mapa(
    intent: str,
    classification: IntentClassification,
    message: str,
) -> bool:
    """True si el turno debe incluir el mapa interactivo de sedes."""
    msg = message.lower()
    return (
        intent in ("sede_cercana", "disponibilidad")
        or classification.quiere_sede_cercana
        or bool(classification.sede)
        or any(k in msg for k in _MAP_KEYWORDS)
        or any(k in msg for k in _SEDE_LIST_KEYWORDS)
    )


def _sync_sedes_red(tool_data: Dict[str, Any]) -> None:
    """Catálogo oficial de sedes para el redactor (solo nombres de la BD)."""
    sedes = tool_data.get("sedes_mapa") or []
    tool_data["sedes_red"] = sorted(
        [
            {
                "nombre": s["nombre"],
                "direccion": s.get("direccion", ""),
                "horario": s.get("horario", ""),
            }
            for s in sedes
            if isinstance(s, dict) and s.get("nombre")
        ],
        key=lambda x: x["nombre"],
    )


def _perfil_listo_para_recomendar(state: ConversationState) -> bool:
    """Recomendaciones solo con señales claras de gusto (no mezclar con búsqueda)."""
    autores = len(state.autores_vistos or [])
    generos = len(state.generos_vistos or [])
    consultados = len(state.ultima_lista or [])
    if consultados >= 3 and autores >= 1:
        return True
    if autores >= 2:
        return True
    if generos >= 2 and consultados >= 2:
        return True
    return False


def _respuesta_reglamento_evade_tema(texto: str, tema_slug: str) -> bool:
    """True si el redactor dice que no hay info pese a tener sección detectada."""
    if tema_slug not in ("retrasos_multas", "dano_perdida"):
        return False
    lower = texto.lower()
    negaciones = (
        "no especifica",
        "no indica",
        "no dice",
        "no menciona",
        "no tengo información",
        "no hay información",
        "no aparece",
    )
    return any(n in lower for n in negaciones)


def _format_reglamento_tema_respuesta(
    tema_slug: str,
    user_name: str,
    user_message: str,
) -> Optional[str]:
    """Respuesta determinista anclada al markdown del reglamento."""
    section = get_section_by_slug(tema_slug)
    if not section or not section.get("texto"):
        return None
    titulo = section["titulo"]
    body = section["texto"].strip()
    bullets = [ln.strip().lstrip("-").strip() for ln in body.split("\n") if ln.strip().startswith("-")]
    if tema_slug == "retrasos_multas":
        intro = (
            f"¡Buena pregunta, {user_name}! Si lo devuelves tarde, aplica la sección "
            f"**{titulo}** del reglamento:"
        )
    elif tema_slug == "dano_perdida":
        intro = (
            f"¡Buena pregunta, {user_name}! Si pierdes o dañas un libro, aplica "
            f"**{titulo}** del reglamento:"
        )
    else:
        intro = f"¡Claro, {user_name}! Sobre **{titulo}**:"
    if bullets:
        cuerpo = "\n".join(f"• {b}" for b in bullets[:5])
        return f"{intro}\n\n{cuerpo}"
    return f"{intro}\n\n{body[:600]}"


def _format_sedes_respuesta(
    sedes_red: List[Dict[str, Any]],
    user_name: str,
    filtro: Optional[str] = None,
) -> str:
    """Texto determinista con las sedes reales de la red."""
    if not sedes_red:
        return (
            f"{user_name}, no pude cargar el listado de sedes ahora mismo. "
            "Intenta de nuevo en un momento."
        )
    if len(sedes_red) == 1:
        nombre = sedes_red[0]["nombre"]
        lines = [
            f"¡Hola {user_name}! Aquí tienes la información de **{nombre}**.",
            "En la ficha de abajo verás la **dirección** y los **horarios** por día.",
            "También tienes el **mapa** para abrir la ruta en Google Maps.",
        ]
    else:
        lines = [
            f"¡Hola {user_name}! Estas son las **{len(sedes_red)} sedes** oficiales de nuestra red.",
            "Cada ficha trae dirección y horarios desglosados; el **mapa** de abajo marca la ubicación exacta.",
        ]
    if filtro:
        lines.insert(
            1,
            f"Para tu consulta sobre «{filtro}», revisa la sede resaltada si aplica.",
        )
    return "\n\n".join(lines)


def _respuesta_inventa_sedes(texto: str) -> bool:
    lower = texto.lower()
    return any(p in lower for p in _FAKE_SEDE_PHRASES)


def _merge_sedes_mapa(
    tool_data: Dict[str, Any],
    extra: List[Dict[str, Any]],
) -> None:
    """Fusiona sedes en tool_data['sedes_mapa'] sin duplicar por id."""
    current: Dict[int, Dict[str, Any]] = {}
    for s in tool_data.get("sedes_mapa") or []:
        if isinstance(s, dict) and s.get("id"):
            current[int(s["id"])] = dict(s)
    for s in extra:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        sid = int(s["id"])
        if sid not in current:
            current[sid] = dict(s)
            continue
        merged = current[sid]
        if s.get("tiene_disponible"):
            merged["tiene_disponible"] = True
        if s.get("distancia_km") is not None:
            merged["distancia_km"] = s["distancia_km"]
        for key in ("nombre", "direccion", "horario", "lat", "lng"):
            if s.get(key) and not merged.get(key):
                merged[key] = s[key]
    tool_data["sedes_mapa"] = list(current.values())


async def _attach_sedes_mapa_if_needed(
    tool_data: Dict[str, Any],
    intent: str,
    classification: IntentClassification,
    message: str,
) -> None:
    """Carga coordenadas de sedes cuando el usuario pide ubicación o sede cercana."""
    if intent == "reglamento" and tool_data.get("tema_principal") == "horarios":
        todas = await listar_sedes_mapa(None)
        if todas:
            _merge_sedes_mapa(tool_data, todas)

    if not _message_requests_mapa(intent, classification, message):
        if tool_data.get("sedes_mapa"):
            _sync_sedes_red(tool_data)
        return
    sedes = await listar_sedes_mapa(classification.sede)
    if sedes:
        _merge_sedes_mapa(tool_data, sedes)
    elif not tool_data.get("sedes_mapa"):
        todas = await listar_sedes_mapa(None)
        if todas:
            tool_data["sedes_mapa"] = todas
    cerca_block = tool_data.get("sede_cercana") or {}
    if cerca_block.get("todas_disponibles"):
        _merge_sedes_mapa(tool_data, cerca_block["todas_disponibles"])
    if cerca_block.get("sede_cercana"):
        _merge_sedes_mapa(tool_data, [cerca_block["sede_cercana"]])

    if tool_data.get("sedes_mapa"):
        _sync_sedes_red(tool_data)


async def run_turn(
    user_message: str,
    user_id: str,
    user_name: str = "lector",
    conversation_id: Optional[str] = None,
    location: Optional[Dict[str, float]] = None,
) -> AgentResponse:
    """Ejecuta un turno completo de conversación.

    Args:
        user_message: Mensaje del usuario sin procesar.
        user_id: UUID del usuario autenticado.
        conversation_id: UUID de la conversación (None = nueva conversación).
        location: Coordenadas GPS del usuario (opcional).

    Returns:
        AgentResponse completo con intención, datos y texto de respuesta.
    """
    client = get_supabase_client()
    openai_client = AsyncOpenAI(api_key=settings.openai_api_key)

    # ── 1. Crear o recuperar conversación ─────────────────────────────────────
    if not conversation_id:
        conversation_id = str(uuid.uuid4())
        client.table("conversations").insert({
            "id": conversation_id,
            "user_id": user_id,
            "titulo": user_message[:60],
            "state": ConversationState().model_dump(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
        state = ConversationState()
    else:
        conv_result = (
            client.table("conversations")
            .select("state")
            .eq("id", conversation_id)
            .eq("user_id", user_id)
            .single()
            .execute()
        )
        raw_state = (conv_result.data or {}).get("state", {})
        state = ConversationState(**(raw_state or {}))

    # ── 2. Guardrail de entrada ────────────────────────────────────────────────
    guard_result = validate_input(user_message)
    if not guard_result.is_safe:
        await log_audit_event(
            "input_blocked",
            {"reason": guard_result.block_reason, "message_len": len(user_message)},
            user_id=user_id,
            conversation_id=conversation_id,
        )
        _save_messages(client, conversation_id, user_message, SAFE_RESPONSE_BLOCKED)
        return AgentResponse(
            conversation_id=conversation_id,
            intent="fuera_alcance",
            respuesta=SAFE_RESPONSE_BLOCKED,
            guardrail_bloqueado=True,
        )

    sanitized_message = guard_result.sanitized_message

    # ── 3. Recuperar historial de conversación ────────────────────────────────
    history_result = (
        client.table("messages")
        .select("role, content")
        .eq("conversation_id", conversation_id)
        .order("created_at")
        .limit(10)
        .execute()
    )
    history: List[Dict[str, str]] = history_result.data or []

    memoria_lector = await get_resumen_conversaciones(user_id) or ""

    # ── 4. Clasificar intención ────────────────────────────────────────────────
    context_summary = build_context_summary(state)
    if memoria_lector:
        context_summary = (
            f"{context_summary}\nMemoria previa del lector:\n{memoria_lector[:800]}"
            if context_summary
            else f"Memoria previa del lector:\n{memoria_lector[:800]}"
        )

    classifier_prompt = _render_prompt(
        _load_prompt("classifier_v1.md"),
        context_summary=context_summary or "",
        user_message=sanitized_message,
    )

    classification_response = await openai_client.beta.chat.completions.parse(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": classifier_prompt},
        ],
        response_format=IntentClassification,
        **build_chat_completion_params(
            settings.openai_model,
            temperature=0,
            max_output_tokens=400,
        ),
    )
    classification = classification_response.choices[0].message.parsed
    if classification is None:
        logger.warning(
            "Clasificador sin JSON parseado; usando saludo. content=%r",
            (classification_response.choices[0].message.content or "")[:200],
        )
        classification = IntentClassification(intent="saludo", confianza=0.5)
    logger.info(
        "Clasificación: intent=%s, confianza=%.2f",
        classification.intent, classification.confianza
    )

    if classification.intent == "fuera_alcance":
        respuesta_scope = SAFE_RESPONSE_OUT_OF_SCOPE
        agent_response = AgentResponse(
            conversation_id=conversation_id,
            intent="fuera_alcance",
            respuesta=respuesta_scope,
            guardrail_bloqueado=False,
        )
        _save_messages(client, conversation_id, user_message, respuesta_scope, agent_response)
        return agent_response

    # ── 5. Resolver referencias ordinales (Python, no LLM) ────────────────────
    resolved_libro_id: Optional[int] = None
    if classification.referencia_ordinal:
        resolved_libro_id = resolve_ordinal_reference(
            state, classification.referencia_ordinal
        )
    elif state.libro_foco and (
        classification.intent in ("disponibilidad", "reserva")
        or state.reserva_pendiente_sede
    ):
        resolved_libro_id = state.libro_foco

    # ── 6. Ejecutar tool según intención ──────────────────────────────────────
    tool_data: Dict[str, Any] = {}
    intent = classification.intent
    tool_calls_count = 0

    forced_reglamento = forced_reglamento_slug(sanitized_message)
    if forced_reglamento:
        intent = "reglamento"

    # El agente preguntó "¿en qué sede?": la respuesta ("Usaquén", "la de Suba")
    # continúa la reserva aunque el clasificador la vea como sede_cercana.
    if (
        state.reserva_pendiente_sede
        and not forced_reglamento
        and (
            intent in ("sede_cercana", "disponibilidad", "saludo")
            or (
                intent == "buscar_libro"
                and not (classification.autor or classification.titulo or classification.tema)
            )
        )
    ):
        intent = "reserva"

    # "Libros de García Márquez disponibles" suele clasificarse mal como disponibilidad sin libro_id
    has_autor_o_titulo = bool(
        classification.autor or classification.titulo or classification.tema
    )
    if intent == "disponibilidad" and not resolved_libro_id and has_autor_o_titulo:
        intent = "buscar_libro"
        logger.info(
            "Reinterpretando disponibilidad sin libro concreto como buscar_libro (autor/título/tema)"
        )
    # Si solo dijo "disponible" pero el mensaje nombra un autor conocido en el texto
    elif intent == "disponibilidad" and not resolved_libro_id:
        msg_norm = sanitized_message.lower()
        if any(
            k in msg_norm
            for k in ("garcía márquez", "garcia marquez", "hemingway", "borges")
        ):
            intent = "buscar_libro"
            if not classification.autor:
                if "márquez" in msg_norm or "marquez" in msg_norm:
                    classification.autor = "Gabriel García Márquez"
                elif "hemingway" in msg_norm:
                    classification.autor = "Ernest Hemingway"
                elif "borges" in msg_norm:
                    classification.autor = "Jorge Luis Borges"

    if intent == "buscar_libro":
        tool_check = check_tool_allowed("buscar_libros", tool_calls_count)
        if tool_check.is_allowed:
            # Detectar si mencionó 'corta' para aplicar filtro de páginas
            max_pags = None
            msg_lower = sanitized_message.lower()
            if any(w in msg_lower for w in ["corta", "corto", "pequeño", "breve"]):
                max_pags = 200

            cat_titulo, cat_autor, cat_tema = normalize_catalog_search(
                classification, sanitized_message
            )
            if cat_autor and not classification.autor:
                classification.autor = cat_autor
            libros_encontrados = await TOOLS["buscar_libros"](
                titulo=cat_titulo,
                autor=cat_autor,
                tema=cat_tema,
                max_paginas=max_pags,
            )
            if cat_autor:
                libros_encontrados = filter_libros_por_autor(libros_encontrados, cat_autor)
            tool_data = {"libros": libros_encontrados}
            tool_calls_count += 1

    elif intent == "consulta_literaria":
        tool_data = {"modo_fuente": "literatura_con_catalogo_y_web"}
        cat_titulo, cat_autor, cat_tema = normalize_catalog_search(
            classification, sanitized_message
        )
        if cat_titulo or cat_autor or cat_tema:
            tool_check = check_tool_allowed("buscar_libros", tool_calls_count)
            if tool_check.is_allowed:
                libros_cat = await TOOLS["buscar_libros"](
                    titulo=cat_titulo,
                    autor=cat_autor,
                    tema=cat_tema,
                    max_paginas=None,
                )
                if cat_autor:
                    libros_cat = filter_libros_por_autor(libros_cat, cat_autor)
                tool_data["libros"] = libros_cat
                tool_calls_count += 1

        tavily_configured = bool(settings.tavily_api_key)
        if should_use_tavily(
            sanitized_message,
            classification,
            api_configured=tavily_configured,
        ):
            web_check = check_tool_allowed("buscar_web_literatura", tool_calls_count)
            if web_check.is_allowed:
                tavily_query = build_tavily_query(classification, sanitized_message)
                tool_data["web"] = await TOOLS["buscar_web_literatura"](tavily_query)
                tool_calls_count += 1
        elif not tavily_configured:
            tool_data["web"] = {"ok": False, "skipped": True, "reason": "tavily_not_configured"}

    elif intent in ("disponibilidad", "sede_cercana"):
        libro_id_to_use = resolved_libro_id
        if libro_id_to_use:
            tool_check = check_tool_allowed("disponibilidad", tool_calls_count)
            if tool_check.is_allowed:
                disp_data = await TOOLS["disponibilidad"](libro_id=libro_id_to_use)
                tool_data.update(disp_data)
                tool_calls_count += 1

            # Si pide sede cercana y hay ubicación
            if intent == "sede_cercana" and location:
                cerca_check = check_tool_allowed("sede_mas_cercana", tool_calls_count)
                if cerca_check.is_allowed:
                    cerca_data = await TOOLS["sede_mas_cercana"](
                        libro_id=libro_id_to_use,
                        lat=location["lat"],
                        lng=location["lng"],
                    )
                    tool_data["sede_cercana"] = cerca_data
                    tool_calls_count += 1

    elif intent == "reglamento":
        if forced_reglamento:
            payload = build_reglamento_tool_payload(forced_reglamento)
            if payload:
                tool_data.update(payload)
        else:
            tema_en_mensaje = detect_reglamento_tema(sanitized_message)
            pregunta_rag = sanitized_message
            # Solo añadir contexto previo si el mensaje actual no define otra sección (ej. multas)
            if (
                classification.continua_tema_reglamento
                and state.ultimo_tema_reglamento
                and not tema_en_mensaje
            ):
                pregunta_rag = f"{state.ultimo_tema_reglamento}. {sanitized_message}"

            tool_check = check_tool_allowed("consultar_reglamento", tool_calls_count)
            if tool_check.is_allowed:
                reg_data = await TOOLS["consultar_reglamento"](
                    pregunta=pregunta_rag,
                    tema_desde=sanitized_message,
                )
                tool_data.update(reg_data)
                tool_calls_count += 1

    elif intent == "reserva":
        # Flujo determinista: libro -> sede -> propuesta (el usuario confirma en la UI)
        tool_data = await preparar_reserva(
            libro_id=resolved_libro_id,
            titulo_hint=(
                classification.titulo if not classification.referencia_ordinal else None
            ),
            sede_hint=classification.sede,
            mensaje=sanitized_message,
            user_id=user_id,
            user_name=user_name or "lector",
            location=location,
            tool_calls_count=tool_calls_count,
        )
        libro_reserva = tool_data.get("libro")
        if libro_reserva and libro_reserva.get("id"):
            resolved_libro_id = libro_reserva["id"]

    elif intent == "recomendacion":
        if _perfil_listo_para_recomendar(state):
            rec_check = check_tool_allowed("recomendar_libros", tool_calls_count)
            if rec_check.is_allowed:
                tool_data["recomendaciones"] = await TOOLS["recomendar_libros"](
                    libros_consultados=state.ultima_lista[:5],
                    generos_vistos=state.generos_vistos,
                    autores_vistos=state.autores_vistos,
                )
                tool_calls_count += 1
        else:
            tool_data["recomendacion_necesita_perfil"] = True
    elif classification.cierre_conversacion and _perfil_listo_para_recomendar(state):
        rec_check = check_tool_allowed("recomendar_libros", tool_calls_count)
        if rec_check.is_allowed:
            tool_data["recomendaciones"] = await TOOLS["recomendar_libros"](
                libros_consultados=state.ultima_lista[:5],
                generos_vistos=state.generos_vistos,
                autores_vistos=state.autores_vistos,
            )
            tool_calls_count += 1

    await _attach_sedes_mapa_if_needed(
        tool_data, intent, classification, sanitized_message
    )

    # ── 7. Redactar respuesta ─────────────────────────────────────────────────
    # La reserva se redacta en Python (reserva_flow) con datos reales: sin LLM
    reserva_msg = tool_data.get("reserva_mensaje") if intent == "reserva" else None
    respuesta_text: str
    if reserva_msg:
        respuesta_text = reserva_msg
    else:
        history_text = "\n".join(
            f"{m['role'].upper()}: {m['content']}" for m in history[-6:]
        )

        memoria_block = (
            f"\nMemoria de sesiones anteriores:\n{memoria_lector[:600]}"
            if memoria_lector
            else ""
        )
        composer_file = (
            "composer_literario_v1.md"
            if intent == "consulta_literaria"
            else "composer_v1.md"
        )
        composer_kwargs: Dict[str, str] = {
            "tool_results": json.dumps(tool_data, ensure_ascii=False, default=str)[:4000],
            "conversation_history": (history_text or "Sin historial previo.") + memoria_block,
            "user_message": sanitized_message,
            "user_name": user_name or "lector",
        }
        if composer_file == "composer_v1.md":
            composer_kwargs.update({
                "intent": intent,
                "entidades": json.dumps({
                    "titulo": classification.titulo,
                    "autor": classification.autor,
                    "tema": classification.tema,
                    "referencia": classification.referencia_textual,
                }, ensure_ascii=False),
            })

        composer_prompt = _render_prompt(
            _load_prompt(composer_file),
            **composer_kwargs,
        )

        composer_temp = (
            settings.openai_temperature_literario
            if intent == "consulta_literaria"
            else settings.openai_temperature
        )

        composer_response = await openai_client.chat.completions.create(
            model=settings.openai_model,
            messages=[{"role": "system", "content": composer_prompt}],
            response_format={"type": "json_object"},
            **build_chat_completion_params(
                settings.openai_model,
                temperature=composer_temp,
                max_output_tokens=600,
            ),
        )

        raw_composer = json.loads(composer_response.choices[0].message.content or "{}")
        respuesta_text = raw_composer.get("respuesta", "Lo siento, no pude generar una respuesta.")

    if forced_reglamento:
        formatted = _format_reglamento_tema_respuesta(
            forced_reglamento, user_name or "lector", sanitized_message
        )
        if formatted:
            respuesta_text = formatted
        payload = build_reglamento_tool_payload(forced_reglamento)
        if payload:
            tool_data.update(payload)
    elif intent == "reglamento":
        slug = tool_data.get("tema_principal")
        if slug and _respuesta_reglamento_evade_tema(respuesta_text, slug):
            formatted = _format_reglamento_tema_respuesta(
                slug, user_name or "lector", sanitized_message
            )
            if formatted:
                respuesta_text = formatted

    sedes_red_pre = tool_data.get("sedes_red") or []
    msg_lower = sanitized_message.lower()
    if sedes_red_pre and any(k in msg_lower for k in _SEDE_LIST_KEYWORDS):
        respuesta_text = _format_sedes_respuesta(
            sedes_red_pre, user_name or "lector", classification.sede
        )

    # ── 8. Guardrail de salida ────────────────────────────────────────────────
    output_check = validate_output(respuesta_text, tool_data, intent=intent)
    sedes_red = tool_data.get("sedes_red") or []
    if sedes_red and (
        _respuesta_inventa_sedes(respuesta_text)
        or (
            intent in ("sede_cercana", "disponibilidad")
            and any("sede inventada" in i for i in output_check.get("issues", []))
        )
    ):
        respuesta_text = _format_sedes_respuesta(
            sedes_red, user_name or "lector", classification.sede
        )
        output_check = validate_output(respuesta_text, tool_data, intent=intent)

    if not output_check["is_safe"]:
        await log_audit_event(
            "output_blocked",
            {"issues": output_check["issues"]},
            user_id=user_id,
            conversation_id=conversation_id,
        )
        respuesta_text = "Lo siento, ocurrió un error al procesar la respuesta. Por favor intenta de nuevo."

    # ── 9. Construir AgentResponse ─────────────────────────────────────────────
    libros_raw = tool_data.get("libros") or []
    if intent == "buscar_libro" and classification.autor:
        libros_raw = filter_libros_por_autor(libros_raw, classification.autor)

    libros_result = [
        LibroResultado(**lib) for lib in libros_raw
        if isinstance(lib, dict) and all(k in lib for k in ("id", "titulo", "autor", "genero", "anio", "paginas", "sinopsis"))
    ]

    disponibilidad_result = [
        DisponibilidadItem(
            sede=ej["sede"],
            sede_id=ej["sede_id"],
            estado=ej["estado"],
            fecha_devolucion=ej.get("fecha_devolucion"),
        )
        for ej in (tool_data.get("ejemplares") or [])
    ]

    sedes_mapa_result = [
        SedeMapaItem(**s)
        for s in (tool_data.get("sedes_mapa") or [])
        if isinstance(s, dict)
    ]

    # También agregar sede cercana al mapa si existe
    if tool_data.get("sede_cercana", {}).get("sede_cercana"):
        s = tool_data["sede_cercana"]["sede_cercana"]
        if not any(sm.id == s["id"] for sm in sedes_mapa_result):
            sedes_mapa_result.append(SedeMapaItem(
                id=s["id"], nombre=s["nombre"], direccion=s["direccion"],
                horario=s["horario"], lat=s["lat"], lng=s["lng"],
                tiene_disponible=True,
            ))

    fuentes: List[FuenteInfo] = []
    for sec in (tool_data.get("secciones") or []):
        fuentes.append(FuenteInfo(
            tipo="reglamento",
            seccion=sec["seccion"],
            texto=_clean_reglamento_fragment(sec.get("texto"), limit=280),
        ))

    reglamento_secciones_result: List[ReglamentoSeccionItem] = []
    if intent == "reglamento":
        reglamento_secciones_result = [
            ReglamentoSeccionItem(
                id=s["id"],
                titulo=s["titulo"],
                icon=s["icon"],
                texto=s["texto"],
            )
            for s in load_reglamento_sections()
        ]

    recomendaciones_result = [
        RecomendacionItem(
            libro=LibroResultado(
                id=r["id"], titulo=r["titulo"], autor=r["autor"],
                genero=r["genero"], anio=r["anio"], paginas=r["paginas"],
                sinopsis=r["sinopsis"],
            ),
            razon=r.get("razon", "Recomendado para ti."),
        )
        for r in (tool_data.get("recomendaciones") or [])
        if isinstance(r, dict) and "id" in r
    ]

    nuevo_libro_foco = resolved_libro_id
    nuevos_ids = [lib.id for lib in libros_result] if libros_result else []

    # Si encontramos disponibilidad de un libro, ese es el libro focal
    libro_focal_data = tool_data.get("libro")
    if libro_focal_data and "id" in libro_focal_data:
        nuevo_libro_foco = libro_focal_data["id"]
        if not nuevos_ids:
            nuevos_ids = [libro_focal_data["id"]]

    new_state = update_state_after_response(
        state=state,
        intent=intent,
        nuevos_libro_ids=nuevos_ids if nuevos_ids else None,
        libro_foco=nuevo_libro_foco,
        tema_reglamento=(
            tool_data.get("tema_principal_titulo") or tool_data.get("tema_principal")
            if intent == "reglamento"
            else None
        ),
        genero=libros_result[0].genero if libros_result else None,
        autor=classification.autor,
    )

    # Si preguntamos la sede, el siguiente turno continúa la reserva
    new_state.reserva_pendiente_sede = bool(tool_data.get("reserva_necesita_sede"))

    # Actualizar estado en Supabase
    client.table("conversations").update({
        "state": new_state.model_dump(),
    }).eq("id", conversation_id).execute()

    # ── 10. Guardar mensajes ───────────────────────────────────────────────────
    agent_response = AgentResponse(
        conversation_id=conversation_id,
        intent=intent,
        entidades=EntidadesExtraidas(
            titulo=classification.titulo,
            autor=classification.autor,
            tema=classification.tema,
            sede=classification.sede,
            referencia=classification.referencia_textual,
            referencia_ordinal=classification.referencia_ordinal,
        ),
        libro_id=nuevo_libro_foco,
        libros=libros_result,
        resultados=disponibilidad_result,
        sedes_mapa=sedes_mapa_result,
        fuentes=fuentes,
        recomendaciones=recomendaciones_result,
        accion_pendiente=(
            AccionPendiente(
                pending_id=propuesta["pending_id"],
                tipo="reserva",
                libro_titulo=propuesta["libro_titulo"],
                sede_nombre=propuesta["sede_nombre"],
                expires_at=propuesta["expires_at"],
                dias_recogida=propuesta.get("dias_recogida", 3),
            )
            if (propuesta := tool_data.get("reserva_propuesta"))
            else None
        ),
        respuesta=respuesta_text,
        reglamento_tema=tool_data.get("tema_principal"),
        reglamento_secciones=reglamento_secciones_result,
    )

    _save_messages(client, conversation_id, user_message, respuesta_text, agent_response)

    # Actualizar perfil del usuario con libros vistos
    if nuevos_ids:
        _update_user_profile(client, user_id, nuevos_ids, new_state)
        # Pasaporte Lector: insignias por explorar géneros / literatura latinoamericana
        evaluar_insignias_consulta(client, user_id)

    reglamento_seccion = None
    if tool_data.get("secciones"):
        reglamento_seccion = tool_data["secciones"][0].get("seccion")

    memory_line = build_memory_line(
        intent,
        sanitized_message,
        titulo=classification.titulo,
        autor=classification.autor,
        tema=classification.tema,
        libro_titulo=libro_titulo_from_tool_data(tool_data),
        reglamento_tema=reglamento_seccion,
    )
    if memory_line:
        await append_resumen_conversaciones(user_id, memory_line)

    return agent_response


def _save_messages(
    client: Any,
    conversation_id: str,
    user_message: str,
    assistant_text: str,
    payload: Optional[AgentResponse] = None,
) -> None:
    """Guarda los mensajes del turno en Supabase.

    Args:
        client: Cliente Supabase.
        conversation_id: UUID de la conversación.
        user_message: Mensaje del usuario.
        assistant_text: Respuesta del asistente.
        payload: AgentResponse completo (para el mensaje del asistente).
    """
    now = datetime.now(timezone.utc).isoformat()
    messages = [
        {
            "id": str(uuid.uuid4()),
            "conversation_id": conversation_id,
            "role": "user",
            "content": user_message[:2000],
            "created_at": now,
        },
        {
            "id": str(uuid.uuid4()),
            "conversation_id": conversation_id,
            "role": "assistant",
            "content": assistant_text,
            "payload": slim_message_payload(payload) if payload else None,
            "created_at": now,
        },
    ]
    client.table("messages").insert(messages).execute()


def _update_user_profile(
    client: Any,
    user_id: str,
    libro_ids: List[int],
    state: ConversationState,
) -> None:
    """Actualiza el perfil del usuario con libros y géneros vistos.

    Args:
        client: Cliente Supabase.
        user_id: UUID del usuario.
        libro_ids: IDs de libros vistos en este turno.
        state: Estado actualizado de la conversación.
    """
    try:
        # Upsert en user_profile para acumular historial
        existing = (
            client.table("user_profile")
            .select("libros_consultados, generos_favoritos, autores_favoritos")
            .eq("user_id", user_id)
            .execute()
        )
        if existing.data:
            profile = existing.data[0]
            merged_libros = list(set(profile.get("libros_consultados", []) + libro_ids))
            merged_generos = list(set(
                profile.get("generos_favoritos", []) + state.generos_vistos
            ))
            merged_autores = list(set(
                profile.get("autores_favoritos", []) + state.autores_vistos
            ))
            client.table("user_profile").update({
                "libros_consultados": merged_libros[:50],
                "generos_favoritos": merged_generos[:20],
                "autores_favoritos": merged_autores[:20],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("user_id", user_id).execute()
        else:
            client.table("user_profile").insert({
                "user_id": user_id,
                "libros_consultados": libro_ids[:50],
                "generos_favoritos": state.generos_vistos[:20],
                "autores_favoritos": state.autores_vistos[:20],
            }).execute()
    except Exception as exc:
        logger.error("Error actualizando user_profile: %s", exc)
