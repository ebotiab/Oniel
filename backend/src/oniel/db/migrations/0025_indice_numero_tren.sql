-- El número comercial se repite por edición y puede corresponder a varios
-- itinerarios. La identidad sigue siendo (dataset_id, id). Para buscar por
-- igualdad basta descartar bloques y verificar el número en las filas.
CREATE INDEX services_train_number_brin ON services
    USING brin (train_number text_bloom_ops(n_distinct_per_range = 256))
    WITH (pages_per_range = 16, autosummarize = on);
-- Si no había espacio para los dos, la preparación de la 0024 ya retiró
-- el índice secundario. También se puede reanudar después de ese paso.
DROP INDEX IF EXISTS services_train_number_idx;
