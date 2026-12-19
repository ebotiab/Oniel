-- Dos billetes pueden dar acceso al mismo tren solo una parte del calendario.
-- Cada uno conserva su ficha y sus permisos para subir y bajar en cada parada.
ALTER TABLE service_dates
    ADD COLUMN train_service_id TEXT,
    ADD CHECK (train_service_id <> service_id),
    ADD FOREIGN KEY (dataset_id, train_service_id, service_date)
        REFERENCES service_dates (dataset_id, service_id, service_date)
        DEFERRABLE INITIALLY DEFERRED;

-- En los casos cotejados hay una sola oferta regional por circulación.
CREATE UNIQUE INDEX service_dates_regional_idx
    ON service_dates (dataset_id, train_service_id, service_date)
    WHERE train_service_id IS NOT NULL;

-- Solo el tren deja un paso en el mapa y en la simulación. El inventario
-- conserva también el recorrido de cada billete en service_segment_passes.
CREATE OR REPLACE VIEW dated_segment_passes AS
SELECT p.*, d.service_date, d.itinerary_line_id, d.itinerary_source_id
FROM service_segment_passes p
JOIN service_dates d USING (dataset_id, service_id)
JOIN segments t ON t.id = p.segment_id
WHERE d.train_service_id IS NULL
  AND (d.itinerary_line_id IS DISTINCT FROM t.line_id OR d.itinerary_source_id IS NOT NULL);
