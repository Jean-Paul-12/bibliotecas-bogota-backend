"""Configuración global de pytest para BibliotecasBot.

Configura variables de entorno mínimas para tests y fixtures compartidos.
"""

import os
import pytest

# Variables de entorno mínimas para que Settings() no falle en tests
os.environ.setdefault("OPENAI_API_KEY", "sk-test-key")
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")
