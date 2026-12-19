-- Cuando se conocen dos desvíos de la misma circulación, la prueba de
-- uno no acredita el otro. El importador ya separó el viaje por fecha.
CREATE TABLE observed_segment_passes (
    dataset_id TEXT NOT NULL,
    service_id TEXT NOT NULL,
    segment_id TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    PRIMARY KEY (dataset_id, service_id, segment_id),
    FOREIGN KEY (dataset_id, service_id, segment_id)
        REFERENCES service_segment_passes (dataset_id, service_id, segment_id) ON DELETE CASCADE
);

CREATE TRIGGER data_version_write AFTER INSERT OR UPDATE OR DELETE ON observed_segment_passes
    FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version();

CREATE TRIGGER data_version_truncate AFTER TRUNCATE ON observed_segment_passes
    FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version();

CREATE OR REPLACE VIEW dated_segment_passes AS
SELECT p.*, d.service_date,
       CASE WHEN o.source_id IS NOT NULL THEN t.line_id ELSE d.itinerary_line_id END AS itinerary_line_id,
       coalesce(o.source_id, d.itinerary_source_id) AS itinerary_source_id
FROM service_segment_passes p
JOIN service_dates d USING (dataset_id, service_id)
JOIN segments t ON t.id = p.segment_id
LEFT JOIN observed_segment_passes o ON (o.dataset_id,o.service_id,o.segment_id) =
                                       (p.dataset_id,p.service_id,p.segment_id)
WHERE d.train_service_id IS NULL
  AND (d.itinerary_line_id IS DISTINCT FROM t.line_id OR d.itinerary_source_id IS NOT NULL);
