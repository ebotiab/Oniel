-- Restaurar la búsqueda de paradas con el mismo árbol que en la 0005.
CREATE INDEX service_stops_stop_idx ON service_stops (stop_id);
DROP INDEX service_stops_stop_brin;
