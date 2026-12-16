-- El primer paso sigue contando una vez por tren, tramo y conjunto de datos.
-- El resto conserva los mismos tipos, precisión y controles que el primero.
CREATE TABLE later_segment_passes (
    LIKE service_segment_passes INCLUDING CONSTRAINTS,
    ordinal SMALLINT NOT NULL CHECK (ordinal > 1),
    PRIMARY KEY (dataset_id, service_id, segment_id, ordinal),
    FOREIGN KEY (dataset_id, service_id, segment_id)
        REFERENCES service_segment_passes (dataset_id, service_id, segment_id) ON DELETE CASCADE
);

CREATE TRIGGER data_version_write AFTER INSERT OR UPDATE OR DELETE ON later_segment_passes
    FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version();
CREATE TRIGGER data_version_truncate AFTER TRUNCATE ON later_segment_passes
    FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version();
