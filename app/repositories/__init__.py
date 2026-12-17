"""Repositorios: acceso parametrizado a Supabase.

Ningún módulo fuera de repositories/ debe construir queries directamente.
Todas las consultas usan el query builder de supabase-py o RPCs tipadas,
nunca SQL crudo concatenado.
"""
