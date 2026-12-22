-- Conservar el acceso por fecha hasta que esté lista la copia compacta.
CREATE INDEX service_dates_date_new ON service_dates (service_date, dataset_id);
DROP INDEX service_dates_date_idx;
ALTER INDEX service_dates_date_new RENAME TO service_dates_date_idx;
