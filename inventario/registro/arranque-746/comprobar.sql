-- Lectura sobre la copia local. Ejecutar entre la preparación del esquema
-- y la carga completa. Repetir después de la carga y al reintentarla.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT (SELECT max(version) FROM schema_migrations) AS esquema,
       (SELECT max(id) FROM import_runs) AS ultima_carga,
       count(*) AS fechas,
       count(*) FILTER (WHERE train_service_id IS NOT NULL) AS regionales,
       count(*) FILTER (WHERE seat_order <> 1) AS orden_distinto
FROM service_dates;

SELECT pg_relation_size('service_dates') AS tabla,
       pg_relation_size('service_dates_regional_order_idx') AS indice_regional,
       pg_total_relation_size('service_dates') AS total_con_indices,
       (SELECT count(*) FROM pg_locks WHERE relation = 'service_dates'::regclass
        AND mode = 'AccessExclusiveLock' AND granted) AS bloqueos_exclusivos;
COMMIT;
