-- La geometría, los atributos y los pasos pertenecen a una sola arista.
-- Cada línea que la recorre conserva la referencia y su kilometraje en line_nodes.
ALTER TABLE lines ADD COLUMN shared_segment_ids TEXT[] NOT NULL DEFAULT '{}';
