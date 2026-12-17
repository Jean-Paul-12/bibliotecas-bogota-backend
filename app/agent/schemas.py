"""Schemas Pydantic para la salida estructurada del clasificador LLM.

Estos modelos se usan con `response_format` de la API de OpenAI para
garantizar que el LLM devuelva siempre JSON válido y tipado.
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class IntentClassification(BaseModel):
    """Resultado del clasificador de intención del agente.

    El LLM produce este objeto JSON de forma garantizada mediante
    Structured Outputs de OpenAI. Python usa estos datos para:
    1. Elegir la tool correcta.
    2. Resolver referencias ordinales ('el segundo') de forma determinista.
    3. Detectar si el usuario sigue hablando del mismo tema.

    Attributes:
        intent: Intención principal del mensaje.
        titulo: Título de libro mencionado (si aplica).
        autor: Autor mencionado (si aplica).
        tema: Tema o género literario (si aplica).
        sede: Sede de biblioteca mencionada (si aplica).
        referencia_textual: Referencia textual al contexto previo.
        referencia_ordinal: Posición ordinal mencionada (1=primero, 2=segundo).
        continua_tema_reglamento: True si la pregunta continúa un tema de reglamento.
        quiere_sede_cercana: True si el usuario quiere saber qué sede le queda cerca.
        cierre_conversacion: True si el usuario se despide o termina la sesión.
        confianza: Nivel de confianza de la clasificación (0-1).
    """

    intent: Literal[
        "buscar_libro",
        "disponibilidad",
        "reglamento",
        "consulta_literaria",
        "fuera_alcance",
        "sede_cercana",
        "recomendacion",
        "reserva",
        "saludo",
    ] = Field(description="Intención principal del mensaje del usuario.")

    titulo: Optional[str] = Field(
        default=None, description="Título de libro mencionado (parcial o completo)."
    )
    autor: Optional[str] = Field(default=None, description="Autor mencionado.")
    tema: Optional[str] = Field(
        default=None, description="Tema, género o descripción temática."
    )
    sede: Optional[str] = Field(default=None, description="Sede mencionada.")
    referencia_textual: Optional[str] = Field(
        default=None,
        description="Referencia textual al contexto previo, ej: 'el segundo', 'ese mismo'.",
    )
    referencia_ordinal: Optional[int] = Field(
        default=None,
        ge=1,
        description="Posición ordinal mencionada (1=primero, 2=segundo, etc.).",
    )
    continua_tema_reglamento: bool = Field(
        default=False,
        description="True si la pregunta es un seguimiento de un tema de reglamento previo.",
    )
    quiere_sede_cercana: bool = Field(
        default=False,
        description="True si el usuario pregunta qué sede le queda más cerca.",
    )
    cierre_conversacion: bool = Field(
        default=False,
        description="True si el usuario se despide o indica que terminó.",
    )
    confianza: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Nivel de confianza de la clasificación (0-1).",
    )


class ConversationState(BaseModel):
    """Estado de la conversación guardado en Supabase (columna jsonb).

    Este estado permite resolver referencias como 'el segundo' o
    'y si lo devuelvo tarde?' de forma determinista, sin que el LLM
    necesite recordar por sí solo.

    Attributes:
        ultima_lista: IDs de libros de la última búsqueda (para ordinales).
        libro_foco: ID del libro focal actual.
        ultimo_tema_reglamento: Sección del reglamento discutida.
        ultima_intencion: Última intención resuelta.
        generos_vistos: Géneros consultados en esta sesión.
        autores_vistos: Autores consultados en esta sesión.
        reserva_pendiente_sede: El agente espera que el usuario elija sede para reservar.
    """

    ultima_lista: List[int] = Field(
        default_factory=list,
        description="IDs de libros de la última lista mostrada.",
    )
    libro_foco: Optional[int] = Field(
        default=None, description="ID del libro focal actual."
    )
    ultimo_tema_reglamento: Optional[str] = Field(
        default=None, description="Última sección del reglamento consultada."
    )
    ultima_intencion: Optional[str] = Field(
        default=None, description="Última intención resuelta."
    )
    generos_vistos: List[str] = Field(default_factory=list)
    autores_vistos: List[str] = Field(default_factory=list)
    reserva_pendiente_sede: bool = Field(
        default=False,
        description="True si el agente preguntó en qué sede recoger y espera la respuesta.",
    )
