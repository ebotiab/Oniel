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
    -- El inventario arranca con Renfe, SNCF y CP del 16. Los relevos
    -- conservan la parte anterior de su calendario. Para cada día se aplica
    -- el mismo orden de prioridad de la API, también en intervalos anidados.
    SELECT id, operator_id, source_id, sha256, retrieved_on, valid_from, valid_to,
        row_number() OVER (
            PARTITION BY source_id ORDER BY retrieved_on DESC, valid_to DESC, id DESC
        ) AS prioridad
    FROM datasets
), dias AS (
    SELECT sd.*
    FROM service_dates sd JOIN ediciones d ON sd.dataset_id = d.id
    WHERE (d.prioridad = 1
        OR (d.source_id IN ('renfe-gtfs-av-ld-md', 'sncf-horarios-abiertos', 'cp-raiano', 'euskotren-e1-gtfs')
            AND d.retrieved_on >= DATE '2026-12-16')
        -- Ouigo terminó su primera oferta el 12. La siguiente empieza el 15.
        OR d.id = 'ouigo-gtfs-nap-2026-11-12')
      AND sd.service_date BETWEEN d.valid_from AND d.valid_to
      AND NOT EXISTS (
          SELECT FROM ediciones e WHERE e.source_id = d.source_id AND e.prioridad < d.prioridad
             AND sd.service_date BETWEEN e.valid_from AND e.valid_to
      )
), fechas AS (
    SELECT dataset_id, service_id, json_agg(service_date ORDER BY service_date) AS calendario,
        json_object_agg(service_date, itinerary_line_id ORDER BY service_date)
            FILTER (WHERE itinerary_line_id IS NOT NULL AND itinerary_source_id IS NULL) AS pendientes
    FROM dias GROUP BY dataset_id, service_id
)
SELECT json_build_object(
    'edición', d.id, 'fuente', d.source_id, 'sha256', d.sha256, 'fecha', d.retrieved_on,
    'operador', s.operator_id, 'viaje', s.id, 'número', s.train_number,
    'producto', s.product, 'resolución', s.resolution,
    'días', f.calendario,
    -- La ficha devuelve los extremos de esa variante en el fichero, aunque
    -- la consulta por fecha elija otra edición para los días siguientes.
    'días_originales', CASE WHEN d.prioridad > 1 THEN (
        SELECT json_agg(service_date ORDER BY service_date) FROM service_dates
        WHERE (dataset_id, service_id) = (d.id, s.id)
    ) END,
    'sin_paso', f.pendientes,
    'paradas', (
        SELECT json_agg(json_build_array(
            stop_id, arrival_s, departure_s, pickup_type IS DISTINCT FROM 1,
            drop_off_type IS DISTINCT FROM 1
        ) ORDER BY seq)
        FROM service_stops
        WHERE (dataset_id, service_id) = (d.id, s.id)
    ),
    'pasos', (
        -- La exportación normal conserva la terna original para el contraste
        -- de recorridos. La auditoría temporal añade ambos extremos en segundos.
\if :{?con_horas}
        SELECT json_agg(json_build_array(segment_id, km_increasing, kind, enter_s, exit_s)
\else
        SELECT json_agg(json_build_array(segment_id, km_increasing, kind)
\endif
                        ORDER BY enter_s, exit_s, segment_id)
        FROM pasos
        WHERE (dataset_id, service_id) = (d.id, s.id)
    )
)
FROM ediciones d JOIN services s ON s.dataset_id = d.id
JOIN fechas f ON (f.dataset_id, f.service_id) = (d.id, s.id)
ORDER BY s.operator_id, s.train_number, s.id, d.id;
COMMIT;
