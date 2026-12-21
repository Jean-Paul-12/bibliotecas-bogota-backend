-- ============================================================
-- 0004: fecha de recogida elegida por el usuario
-- ============================================================
-- Opcional: el día elegido también se puede leer de fecha_limite_recogida
-- (fin de ese día, hora de Bogotá). Esta columna lo deja explícito.
-- La aplicación funciona aunque esta migración no esté aplicada.

ALTER TABLE reservations
    ADD COLUMN IF NOT EXISTS fecha_recogida_programada DATE;

CREATE INDEX IF NOT EXISTS idx_reservations_libro_sede_fecha
    ON reservations (libro_id, sede_id, fecha_recogida_programada);
