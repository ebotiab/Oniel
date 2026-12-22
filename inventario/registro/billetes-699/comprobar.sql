-- Contrastar los billetes sin usar el resultado de la consulta del visor.
-- La columna seat_order se añadió en la migración 0024.
WITH billetes AS (
    SELECT d.dataset_id, d.service_date, d.service_id, d.train_service_id,
           d.seat_order, s.origin_stop_id, s.destination_stop_id,
           t.train_service_id AS enlace_indirecto
    FROM service_dates d
    JOIN services s ON s.dataset_id = d.dataset_id AND s.id = d.service_id
    JOIN service_dates t ON t.dataset_id = d.dataset_id
        AND t.service_id = d.train_service_id AND t.service_date = d.service_date
    WHERE d.train_service_id IS NOT NULL
), grupos AS (
    SELECT dataset_id, service_date, train_service_id, count(*) AS cantidad,
           min(seat_order) AS primero, max(seat_order) AS ultimo
    FROM billetes
    GROUP BY dataset_id, service_date, train_service_id
), dobles AS (
    SELECT b.* FROM billetes b JOIN grupos g USING (dataset_id, service_date, train_service_id)
    WHERE g.cantidad > 1
), extremos AS (
    SELECT b.dataset_id, b.service_date, b.train_service_id, b.seat_order,
           count(*) FILTER (WHERE p.stop_id = b.origin_stop_id) AS origenes,
           count(*) FILTER (WHERE p.stop_id = b.destination_stop_id) AS destinos,
           min(p.seq) FILTER (WHERE p.stop_id = b.origin_stop_id) AS inicio,
           max(p.seq) FILTER (WHERE p.stop_id = b.destination_stop_id) AS fin
    FROM dobles b
    LEFT JOIN service_stops p ON p.dataset_id = b.dataset_id AND p.service_id = b.train_service_id
    GROUP BY b.dataset_id, b.service_date, b.train_service_id, b.seat_order
), orden AS (
    SELECT *, lag(fin) OVER (
        PARTITION BY dataset_id, service_date, train_service_id ORDER BY seat_order
    ) AS anterior
    FROM extremos
), pasos AS (
    SELECT b.dataset_id, b.service_date, b.train_service_id, b.service_id,
           p.segment_id, t.service_id IS NOT NULL AS en_tren
    FROM dobles b
    LEFT JOIN service_segment_passes p ON p.dataset_id = b.dataset_id AND p.service_id = b.service_id
    LEFT JOIN service_segment_passes t ON t.dataset_id = b.dataset_id
        AND t.service_id = b.train_service_id AND t.segment_id = p.segment_id
), repetidos AS (
    SELECT dataset_id, service_date, train_service_id, segment_id FROM pasos
    GROUP BY dataset_id, service_date, train_service_id, segment_id
    HAVING count(*) > 1
)
SELECT (SELECT count(*) FROM billetes) AS billetes,
       (SELECT count(*) FROM grupos WHERE cantidad > 1) AS trenes_con_varios,
       (SELECT count(*) FROM pasos) AS tramos_de_billete,
       (SELECT count(*) FROM billetes WHERE enlace_indirecto IS NOT NULL) AS cadenas,
       (SELECT count(*) FROM grupos WHERE primero <> 1 OR ultimo <> cantidad) AS huecos,
       (SELECT count(*) FROM orden WHERE origenes <> 1 OR destinos <> 1
           OR inicio >= fin OR inicio < anterior) AS intervalos_incorrectos,
       (SELECT count(*) FROM pasos WHERE NOT en_tren) AS tramos_ajenos,
       (SELECT count(*) FROM repetidos) AS tramos_repetidos;
