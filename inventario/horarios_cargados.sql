-- Solo lectura sobre la base aislada que reproduce una versión de Oniel.
-- Un viaje puede abarcar días sueltos. Se enumeran todas las fechas reales.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT to_regclass('later_segment_passes') IS NOT NULL AS tiene_vueltas \gset
WITH pasos AS NOT MATERIALIZED (
    SELECT dataset_id, service_id, segment_id, km_increasing, kind, enter_s, exit_s
    FROM service_segment_passes
\if :tiene_vueltas
    UNION ALL
    SELECT dataset_id, service_id, segment_id, km_increasing, kind, enter_s, exit_s
    FROM later_segment_passes
\endif
), ediciones AS (
    SELECT DISTINCT ON (source_id)
        id, operator_id, source_id, sha256, retrieved_on
    FROM datasets
    ORDER BY source_id, retrieved_on DESC, id DESC
)
SELECT json_build_object(
    'edición', d.id, 'fuente', d.source_id, 'sha256', d.sha256, 'fecha', d.retrieved_on,
    'operador', s.operator_id, 'viaje', s.id, 'número', s.train_number,
    'producto', s.product, 'resolución', s.resolution,
    'días', (
        SELECT json_agg(service_date ORDER BY service_date)
        FROM service_dates
        WHERE (dataset_id, service_id) = (d.id, s.id)
    ),
    -- Mismo criterio de paso acreditado por día que en dated_segment_passes.
    'sin_paso', (
        SELECT json_object_agg(service_date, itinerary_line_id ORDER BY service_date)
        FROM service_dates
        WHERE (dataset_id, service_id) = (d.id, s.id)
          AND itinerary_line_id IS NOT NULL AND itinerary_source_id IS NULL
    ),
    'paradas', (
        SELECT json_agg(json_build_array(
            stop_id, arrival_s, departure_s, pickup_type IS DISTINCT FROM 1,
            drop_off_type IS DISTINCT FROM 1
        ) ORDER BY seq)
        FROM service_stops
        WHERE (dataset_id, service_id) = (d.id, s.id)
    ),
    'pasos', (
        SELECT json_agg(json_build_array(segment_id, km_increasing, kind)
                        ORDER BY enter_s, exit_s, segment_id)
        FROM pasos
        WHERE (dataset_id, service_id) = (d.id, s.id)
    )
)
FROM ediciones d JOIN services s ON s.dataset_id = d.id
ORDER BY s.operator_id, s.train_number, s.id;
COMMIT;
