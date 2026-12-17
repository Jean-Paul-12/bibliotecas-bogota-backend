"""Módulo de guardrails del agente.

Implementa 4 capas de protección:
- input.py: Validación y sanitización del mensaje entrante.
- output.py: Validación de grounding y detección de PII en la respuesta.
- actions.py: Allowlist de tools y control de permisos de escritura.
- governance.py: Registro de auditoría y cumplimiento de políticas.
"""
