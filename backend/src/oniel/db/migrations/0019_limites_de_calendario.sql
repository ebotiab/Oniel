-- Observaciones de cada edición, calculadas al importar el calendario completo.
ALTER TABLE datasets ADD COLUMN calendar_limits JSONB NOT NULL DEFAULT '[]';
