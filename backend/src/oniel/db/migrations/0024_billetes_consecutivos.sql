-- Los billetes de dos partes consecutivas de un mismo tren se encuentran
-- en una estación. El orden se calcula por las paradas de cada día.
-- El valor constante conserva la primera oferta sin reescribir los horarios.
ALTER TABLE service_dates
    ADD COLUMN seat_order SMALLINT NOT NULL DEFAULT 1,
    ADD CHECK (seat_order = 1 OR (train_service_id IS NOT NULL AND seat_order > 1));

-- En la misma transacción, sustituir el índice por el de las partes
-- numeradas. Se conserva la referencia al tren y a su fecha de circulación.
CREATE UNIQUE INDEX service_dates_regional_order_idx
    ON service_dates (dataset_id, train_service_id, service_date, seat_order)
    WHERE train_service_id IS NOT NULL;
DROP INDEX service_dates_regional_idx;
