-- Comparación antes y después de preparar el índice y de importar la red.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT max(version) AS version, pg_database_size(current_database()) AS bytes
FROM schema_migrations;

SELECT c.relname AS indice, pg_relation_size(c.oid) AS bytes, i.indisvalid AS valido
FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
WHERE i.indrelid = 'services'::regclass
  AND c.relname IN ('services_train_number_idx', 'services_train_number_brin')
ORDER BY c.relname;

SELECT count(*) AS servicios, count(DISTINCT train_number) AS numeros,
       count(*) FILTER (WHERE train_number = '04475') AS tren_04475
FROM services;

SELECT count(*) AS fechas, count(train_service_id) AS billetes,
       count(*) FILTER (WHERE seat_order > 1) AS sucesivos
FROM service_dates;

SELECT count(*) AS ediciones, count(DISTINCT id) AS identificadores FROM datasets;
COMMIT;
