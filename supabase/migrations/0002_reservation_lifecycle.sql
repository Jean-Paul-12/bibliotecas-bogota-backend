-- ============================================================
-- Migración 0002: ciclo de vida de las reservas (Mi Estantería)
-- ============================================================
-- Estados de una reserva:
--   reservada   -> confirmada por el usuario, lista para recoger en la sede
--   en_prestamo -> recogida: el libro está en posesión del usuario (15 días)
--   devuelta    -> el usuario ya devolvió el libro
--   cancelada   -> cancelada por el usuario antes de recoger
--   vencida     -> pasaron los 3 días de recogida sin retirarla
--
-- Aplicar en Supabase: Dashboard > SQL Editor > Run

ALTER TABLE reservations
    ADD COLUMN IF NOT EXISTS ejemplar_id             INTEGER REFERENCES ejemplares(id),
    ADD COLUMN IF NOT EXISTS fecha_recogida          TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS fecha_limite_devolucion TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS fecha_devuelta          TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS updated_at              TIMESTAMPTZ DEFAULT NOW();

-- Reservas del esquema anterior ('confirmada') pasan a 'reservada'
UPDATE reservations SET status = 'reservada' WHERE status = 'confirmada';

ALTER TABLE reservations ALTER COLUMN status SET DEFAULT 'reservada';

ALTER TABLE reservations DROP CONSTRAINT IF EXISTS reservations_status_check;
ALTER TABLE reservations
    ADD CONSTRAINT reservations_status_check
    CHECK (status IN ('reservada', 'en_prestamo', 'devuelta', 'cancelada', 'vencida'));

CREATE INDEX IF NOT EXISTS idx_reservations_status ON reservations(status);
