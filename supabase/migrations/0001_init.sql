-- ============================================================
-- Migración inicial: Red de Bibliotecas Públicas de Bogotá
-- ============================================================
-- Aplicar en Supabase: Dashboard > SQL Editor > Run
-- O con: supabase db push

-- ── Extensión pgvector (vectores de 1536 dims para OpenAI) ───
CREATE EXTENSION IF NOT EXISTS vector;

-- ── Tabla: sedes ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sedes (
    id          INTEGER PRIMARY KEY,
    nombre      TEXT    NOT NULL,
    direccion   TEXT    NOT NULL,
    horario     TEXT    NOT NULL,
    latitud     NUMERIC(10, 7) NOT NULL,
    longitud    NUMERIC(10, 7) NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- ── Tabla: libros ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS libros (
    id          INTEGER PRIMARY KEY,
    titulo      TEXT    NOT NULL,
    autor       TEXT    NOT NULL,
    genero      TEXT    NOT NULL,
    anio        INTEGER NOT NULL,
    paginas     INTEGER NOT NULL,
    sinopsis    TEXT    NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- ── Tabla: ejemplares ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ejemplares (
    id               INTEGER PRIMARY KEY,
    libro_id         INTEGER NOT NULL REFERENCES libros(id) ON DELETE CASCADE,
    sede_id          INTEGER NOT NULL REFERENCES sedes(id)  ON DELETE CASCADE,
    estado           TEXT NOT NULL CHECK (estado IN ('disponible', 'prestado')),
    fecha_devolucion DATE,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ejemplares_libro_id ON ejemplares(libro_id);
CREATE INDEX IF NOT EXISTS idx_ejemplares_sede_id  ON ejemplares(sede_id);
CREATE INDEX IF NOT EXISTS idx_ejemplares_estado   ON ejemplares(estado);

-- ── Tabla: users ──────────────────────────────────────────────
-- Almacena consentimiento Habeas Data con versión e IP (Ley 1581/2012)
CREATE TABLE IF NOT EXISTS users (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email            TEXT NOT NULL UNIQUE,
    nombre           TEXT NOT NULL,
    apellido         TEXT NOT NULL,
    celular          TEXT NOT NULL,
    consent_at       TIMESTAMPTZ NOT NULL,
    consent_version  TEXT NOT NULL,
    consent_ip       TEXT,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email   ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_celular ON users(celular);

-- ── Tabla: user_profile ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS user_profile (
    user_id              UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    generos_favoritos    TEXT[]      DEFAULT '{}',
    autores_favoritos    TEXT[]      DEFAULT '{}',
    libros_consultados   INTEGER[]   DEFAULT '{}',
    resumen_conversaciones TEXT,
    updated_at           TIMESTAMPTZ DEFAULT NOW()
);

-- ── Tabla: conversations ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS conversations (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    titulo     TEXT NOT NULL DEFAULT 'Nueva conversación',
    state      JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id);

-- ── Tabla: messages ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS messages (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id  UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content          TEXT NOT NULL,
    payload          JSONB,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id);

-- ── Tabla: documents (RAG con pgvector) ──────────────────────
CREATE TABLE IF NOT EXISTS documents (
    id         BIGSERIAL PRIMARY KEY,
    content    TEXT NOT NULL,
    doc_type   TEXT NOT NULL CHECK (doc_type IN ('libro', 'reglamento')),
    metadata   JSONB NOT NULL DEFAULT '{}',
    embedding  vector(1536),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_doc_type ON documents(doc_type);
-- Índice HNSW para búsqueda vectorial rápida
CREATE INDEX IF NOT EXISTS idx_documents_embedding ON documents
    USING hnsw (embedding vector_cosine_ops);

-- ── Tabla: pending_actions ────────────────────────────────────
-- Reservas propuestas por el agente, pendientes de confirmación humana
CREATE TABLE IF NOT EXISTS pending_actions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tipo       TEXT NOT NULL CHECK (tipo IN ('reserva')),
    payload    JSONB NOT NULL DEFAULT '{}',
    status     TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'confirmada', 'cancelada', 'expirada')),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pending_actions_user_id ON pending_actions(user_id);
CREATE INDEX IF NOT EXISTS idx_pending_actions_status  ON pending_actions(status);

-- ── Tabla: reservations ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS reservations (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id              UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    libro_id             INTEGER REFERENCES libros(id),
    sede_id              INTEGER REFERENCES sedes(id),
    libro_titulo         TEXT NOT NULL,
    sede_nombre          TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'confirmada',
    fecha_limite_recogida TIMESTAMPTZ,
    created_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reservations_user_id ON reservations(user_id);

-- ── Tabla: user_badges (Pasaporte Lector) ────────────────────
CREATE TABLE IF NOT EXISTS user_badges (
    id         BIGSERIAL PRIMARY KEY,
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    badge_id   TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, badge_id)
);

CREATE INDEX IF NOT EXISTS idx_user_badges_user_id ON user_badges(user_id);

-- ── Tabla: audit_events ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_events (
    id              BIGSERIAL PRIMARY KEY,
    event_type      TEXT NOT NULL,
    user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
    conversation_id UUID REFERENCES conversations(id) ON DELETE SET NULL,
    details         TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_events_event_type ON audit_events(event_type);
CREATE INDEX IF NOT EXISTS idx_audit_events_user_id    ON audit_events(user_id);

-- ── Función RPC: match_documents ─────────────────────────────
-- Búsqueda semántica por similitud coseno con pgvector
CREATE OR REPLACE FUNCTION match_documents(
    query_embedding  vector(1536),
    match_count      INT          DEFAULT 5,
    match_threshold  FLOAT        DEFAULT 0.3,
    filter_doc_type  TEXT         DEFAULT NULL
)
RETURNS TABLE (
    id          BIGINT,
    content     TEXT,
    doc_type    TEXT,
    metadata    JSONB,
    similarity  FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        d.id,
        d.content,
        d.doc_type,
        d.metadata,
        1 - (d.embedding <=> query_embedding) AS similarity
    FROM documents d
    WHERE
        (filter_doc_type IS NULL OR d.doc_type = filter_doc_type)
        AND 1 - (d.embedding <=> query_embedding) > match_threshold
    ORDER BY d.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

-- ── RLS: deshabilitar acceso anónimo ─────────────────────────
-- La service-role del backend tiene acceso completo.
-- La clave anon NO debe tener acceso a ninguna tabla.
ALTER TABLE users          ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_profile   ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations  ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages       ENABLE ROW LEVEL SECURITY;
ALTER TABLE pending_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE reservations   ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_badges    ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events   ENABLE ROW LEVEL SECURITY;
-- Tablas públicas (sin PII): no requieren RLS estricto
-- pero mantenemos habilitado para coherencia
ALTER TABLE sedes     ENABLE ROW LEVEL SECURITY;
ALTER TABLE libros    ENABLE ROW LEVEL SECURITY;
ALTER TABLE ejemplares ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;

-- Sin políticas para 'anon': acceso solo via service-role (backend)
-- (No se crean políticas SELECT/INSERT/UPDATE para el rol anon)
