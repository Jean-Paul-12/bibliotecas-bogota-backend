-- ============================================================
-- 0003: notificación de insignias nuevas (Pasaporte Lector)
-- ============================================================
-- `vista` = false significa que el usuario aún no vio la felicitación.
-- El frontend muestra un punto en el icono del pasaporte mientras haya
-- insignias con vista = false, y las marca como vistas al cerrar el aviso.

ALTER TABLE user_badges
    ADD COLUMN IF NOT EXISTS vista BOOLEAN NOT NULL DEFAULT FALSE;
