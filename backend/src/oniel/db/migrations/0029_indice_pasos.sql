-- El índice de más tamaño se reconstruye al final. No cambia la clave primaria.
CREATE INDEX service_segment_passes_segment_new ON service_segment_passes (segment_id);
DROP INDEX service_segment_passes_segment_idx;
ALTER INDEX service_segment_passes_segment_new RENAME TO service_segment_passes_segment_idx;
