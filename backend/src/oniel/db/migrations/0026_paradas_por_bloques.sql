-- El árbol de búsqueda puede ocupar más que una copia recién construida.
-- Conservar la búsqueda por igualdad mientras se libera el espacio del árbol.
CREATE INDEX service_stops_stop_brin ON service_stops
    USING brin (stop_id text_bloom_ops(n_distinct_per_range = 256))
    WITH (pages_per_range = 16, autosummarize = on);
DROP INDEX service_stops_stop_idx;
