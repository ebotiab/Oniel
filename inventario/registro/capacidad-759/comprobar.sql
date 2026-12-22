-- Ejecutar antes y después del ensayo, sin operaciones de escritura.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT max(version) AS version, pg_database_size(current_database()) AS bytes
FROM schema_migrations;

SELECT c.relname AS indice, pg_relation_size(c.oid) AS bytes,
       a.amname AS metodo, i.indisvalid AS valido, i.indisunique AS unico
FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_am a ON a.oid = c.relam
WHERE c.relname IN ('services_train_number_idx', 'services_train_number_brin',
                    'service_stops_stop_idx', 'service_stops_stop_brin',
                    'service_dates_date_idx', 'service_segment_passes_segment_idx')
ORDER BY c.relname;

SELECT (SELECT count(*) FROM datasets) AS ediciones,
       (SELECT count(*) FROM services) AS servicios,
       (SELECT count(*) FROM service_dates) AS fechas,
       (SELECT count(*) FROM service_stops) AS paradas,
       (SELECT count(*) FROM service_segment_passes) AS pasos,
       (SELECT count(*) FROM later_segment_passes) AS pasos_posteriores,
       (SELECT count(*) FROM import_runs) AS cargas;
COMMIT;
