"""Tools deterministas del agente.

Cada tool es una función Python pura que consulta datos estructurados.
El LLM NUNCA decide los hechos; solo interpreta los resultados de las tools.

Tools disponibles:
- buscar_libros: Búsqueda por título, autor o tema (fuzzy + semántica).
- disponibilidad: Disponibilidad de ejemplares por sede.
- consultar_reglamento: Búsqueda RAG en el reglamento de préstamo.
- sede_mas_cercana: Cálculo de distancia haversine.
- recomendar_libros: Recomendaciones personalizadas.
- proponer_reserva: Propuesta de reserva (requiere aprobación humana).
"""
