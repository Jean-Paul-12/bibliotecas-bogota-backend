"""Modelos Pydantic para el chat y las respuestas del agente.

Define el contrato completo de la API de conversación, incluyendo
el AgentResponse que es un superconjunto del formato del reto.
"""

from datetime import date
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field


# ── Tipos de intención ────────────────────────────────────────────────────────

IntentType = Literal[
    "buscar_libro",
    "disponibilidad",
    "reglamento",
    "consulta_literaria",
    "fuera_alcance",
    "sede_cercana",
    "recomendacion",
    "reserva",
    "saludo",
]


# ── Sub-modelos del AgentResponse ─────────────────────────────────────────────

class EntidadesExtraidas(BaseModel):
    """Entidades identificadas en el mensaje del usuario.

    Attributes:
        titulo: Título de libro mencionado (parcial o completo).
        autor: Autor mencionado.
        tema: Tema o género literario.
        sede: Sede de biblioteca mencionada.
        referencia: Referencia ordinal como 'el segundo', 'ese mismo'.
        referencia_ordinal: Índice 0-based resuelto por Python.
    """

    titulo: Optional[str] = Field(default=None, description="Título del libro.")
    autor: Optional[str] = Field(default=None, description="Autor mencionado.")
    tema: Optional[str] = Field(default=None, description="Tema o género literario.")
    sede: Optional[str] = Field(default=None, description="Sede mencionada.")
    referencia: Optional[str] = Field(
        default=None, description="Referencia textual al contexto previo."
    )
    referencia_ordinal: Optional[int] = Field(
        default=None, description="Índice 0-based resuelto de la lista previa."
    )


class DisponibilidadItem(BaseModel):
    """Estado de un ejemplar en una sede.

    Attributes:
        sede: Nombre de la sede.
        sede_id: ID numérico de la sede.
        estado: 'disponible' o 'prestado'.
        fecha_devolucion: Fecha de devolución si está prestado.
    """

    sede: str = Field(description="Nombre de la sede.")
    sede_id: int = Field(description="ID de la sede.")
    estado: Literal["disponible", "prestado"] = Field(description="Estado del ejemplar.")
    fecha_devolucion: Optional[date] = Field(
        default=None, description="Fecha de devolución (solo si está prestado)."
    )


class LibroResultado(BaseModel):
    """Resultado resumido de un libro del catálogo.

    Attributes:
        id: ID del libro.
        titulo: Título completo.
        autor: Autor(es).
        genero: Género literario.
        anio: Año de publicación.
        paginas: Número de páginas.
        sinopsis: Sinopsis breve.
    """

    id: int = Field(description="ID del libro en el catálogo.")
    titulo: str = Field(description="Título completo.")
    autor: str = Field(description="Autor(es).")
    genero: str = Field(description="Género literario.")
    anio: int = Field(description="Año de publicación.")
    paginas: int = Field(description="Número de páginas.")
    sinopsis: str = Field(description="Sinopsis del libro.")


class SedeMapaItem(BaseModel):
    """Datos de una sede para renderizar en el mapa.

    Attributes:
        id: ID de la sede.
        nombre: Nombre de la sede.
        direccion: Dirección física.
        horario: Horario de atención.
        lat: Latitud.
        lng: Longitud.
        tiene_disponible: Si tiene el libro buscado disponible.
    """

    id: int
    nombre: str
    direccion: str
    horario: str
    lat: float
    lng: float
    tiene_disponible: bool = Field(default=True)
    distancia_km: Optional[float] = Field(
        default=None,
        description="Distancia al usuario en km (sede más cercana).",
    )


class ReglamentoSeccionItem(BaseModel):
    """Sección del reglamento para la UI del chat."""

    id: str
    titulo: str
    icon: str
    texto: str


class FuenteInfo(BaseModel):
    """Referencia a la fuente de información usada.

    Attributes:
        tipo: Tipo de fuente ('reglamento', 'catalogo', 'ejemplar').
        seccion: Sección específica del documento.
        texto: Fragmento relevante del texto fuente.
    """

    tipo: Literal["reglamento", "catalogo", "ejemplar"]
    seccion: str = Field(description="Sección del documento.")
    texto: Optional[str] = Field(default=None, description="Fragmento relevante.")


class AccionPendiente(BaseModel):
    """Acción que requiere confirmación humana antes de ejecutarse.

    Attributes:
        pending_id: ID de la acción pendiente.
        tipo: Tipo de acción ('reserva').
        libro_titulo: Título del libro.
        sede_nombre: Sede para la reserva.
        expires_at: Timestamp de expiración (10 minutos).
    """

    pending_id: str = Field(description="UUID de la acción pendiente.")
    tipo: Literal["reserva"] = Field(description="Tipo de acción.")
    libro_titulo: str
    sede_nombre: str
    expires_at: str = Field(description="ISO timestamp de expiración.")
    dias_recogida: int = Field(
        default=3, description="Días para recoger el libro tras confirmar (reglamento)."
    )


class RecomendacionItem(BaseModel):
    """Libro recomendado para el usuario.

    Attributes:
        libro: Datos básicos del libro.
        razon: Breve justificación de la recomendación.
    """

    libro: LibroResultado
    razon: str = Field(description="Por qué se recomienda este libro.")


# ── Request ────────────────────────────────────────────────────────────────────

class LocationInput(BaseModel):
    """Coordenadas GPS del usuario.

    Attributes:
        lat: Latitud.
        lng: Longitud.
    """

    lat: float = Field(ge=-90, le=90, description="Latitud.")
    lng: float = Field(ge=-180, le=180, description="Longitud.")


class ChatRequest(BaseModel):
    """Payload de un turno de conversación.

    Attributes:
        conversation_id: UUID de la conversación (opcional para el primer turno).
        message: Mensaje en texto libre del usuario.
        location: Coordenadas GPS opcionales para buscar sede cercana.
    """

    conversation_id: Optional[str] = Field(
        default=None,
        description="UUID de la conversación existente. Null para nueva conversación.",
    )
    message: str = Field(
        min_length=1,
        max_length=2000,
        description="Mensaje del usuario.",
    )
    location: Optional[LocationInput] = Field(
        default=None, description="Ubicación GPS del usuario."
    )


# ── Response ───────────────────────────────────────────────────────────────────

class AgentResponse(BaseModel):
    """Respuesta completa del agente, superconjunto del formato del reto.

    Attributes:
        conversation_id: UUID de la conversación.
        intent: Intención detectada.
        entidades: Entidades extraídas del mensaje.
        libro_id: ID del libro focal (si aplica).
        libros: Lista de libros encontrados.
        resultados: Disponibilidad por sede.
        sedes_mapa: Datos para renderizar el mapa.
        fuentes: Fuentes de información usadas.
        accion_pendiente: Reserva pendiente de confirmación.
        recomendaciones: Libros recomendados.
        respuesta: Texto en lenguaje natural para el usuario.
        guardrail_bloqueado: True si se activó un guardrail de entrada.
    """

    conversation_id: str = Field(description="UUID de la conversación.")
    intent: IntentType = Field(description="Intención detectada.")
    entidades: EntidadesExtraidas = Field(
        default_factory=EntidadesExtraidas,
        description="Entidades extraídas del mensaje.",
    )
    libro_id: Optional[int] = Field(default=None, description="ID del libro focal.")
    libros: List[LibroResultado] = Field(
        default_factory=list, description="Libros encontrados."
    )
    resultados: List[DisponibilidadItem] = Field(
        default_factory=list, description="Disponibilidad por sede."
    )
    sedes_mapa: List[SedeMapaItem] = Field(
        default_factory=list, description="Sedes para el mapa."
    )
    fuentes: List[FuenteInfo] = Field(
        default_factory=list, description="Fuentes consultadas."
    )
    accion_pendiente: Optional[AccionPendiente] = Field(
        default=None, description="Acción pendiente de confirmación."
    )
    recomendaciones: List[RecomendacionItem] = Field(
        default_factory=list, description="Recomendaciones personalizadas."
    )
    respuesta: str = Field(description="Texto en lenguaje natural para el usuario.")
    reglamento_tema: Optional[str] = Field(
        default=None,
        description="Slug de la sección del reglamento más relevante (UI).",
    )
    reglamento_secciones: List["ReglamentoSeccionItem"] = Field(
        default_factory=list,
        description="Texto completo del reglamento por secciones (UI modal).",
    )
    guardrail_bloqueado: bool = Field(
        default=False, description="True si un guardrail bloqueó el mensaje."
    )


# ── Modelos de conversación ────────────────────────────────────────────────────

class ConversationSummary(BaseModel):
    """Resumen de una conversación para el historial lateral.

    Attributes:
        id: UUID de la conversación.
        titulo: Primer mensaje o título generado.
        created_at: Fecha de creación.
        message_count: Número de mensajes.
    """

    id: str
    titulo: str
    created_at: str
    message_count: int = 0


class MessageRecord(BaseModel):
    """Registro de un mensaje en una conversación.

    Attributes:
        id: UUID del mensaje.
        role: 'user' o 'assistant'.
        content: Texto del mensaje.
        payload: Payload completo del agente (solo para mensajes del asistente).
        created_at: Timestamp de creación.
    """

    id: str
    role: Literal["user", "assistant"]
    content: str
    payload: Optional[Dict[str, Any]] = None
    created_at: str
