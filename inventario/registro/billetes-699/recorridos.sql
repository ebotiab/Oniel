-- Tramos que se cierran por trayecto entre estaciones y no publican horas intermedias.
-- Se cuenta el tren una vez y se firma cada paso con su sentido kilométrico.
WITH tramos (id, clave) AS (
    VALUES
        ('avila-salamanca:bif-acceso-salamanca:salamanca', 'as14'),
        ('medina-del-campo-salamanca:medina-del-campo:cambio-tension-medina', 'ms1'),
        ('medina-del-campo-salamanca:cambio-tension-medina:bif-arroyo-de-la-golosa', 'ms2'),
        ('medina-del-campo-salamanca:bif-arroyo-de-la-golosa:campillo', 'ms3'),
        ('medina-del-campo-salamanca:campillo:el-carpio', 'ms4'),
        ('medina-del-campo-salamanca:el-carpio:fresno-el-viejo', 'ms5'),
        ('medina-del-campo-salamanca:fresno-el-viejo:cantalapiedra', 'ms6'),
        ('medina-del-campo-salamanca:cantalapiedra:el-pedroso-de-la-armuna', 'ms7'),
        ('medina-del-campo-salamanca:el-pedroso-de-la-armuna:pitiegua', 'ms8'),
        ('medina-del-campo-salamanca:pitiegua:gomecello', 'ms9'),
        ('medina-del-campo-salamanca:gomecello:moriscos', 'ms10'),
        ('medina-del-campo-salamanca:moriscos:bif-acceso-salamanca', 'ms11')
), ediciones AS (
    SELECT DISTINCT ON (dia, source_id) dia::date AS fecha, id
    FROM generate_series(date '2026-12-19', date '2027-01-24', interval '1 day') dia
    JOIN datasets ON dia::date BETWEEN valid_from AND valid_to
    ORDER BY dia, source_id, retrieved_on DESC, valid_to DESC, id DESC
), visitas AS (
    SELECT p.service_date, t.clave, s.operator_id || '/' || s.train_number AS tren,
           CASE WHEN p.km_increasing THEN '+' ELSE '-' END AS sentido
    FROM tramos t
    JOIN dated_segment_passes p ON p.segment_id = t.id
    JOIN services s ON s.dataset_id = p.dataset_id AND s.id = p.service_id
    JOIN ediciones e ON e.id = p.dataset_id AND e.fecha = p.service_date
)
SELECT to_char(service_date, 'YYYY-MM-DD') AS dia, clave AS k, count(DISTINCT tren) AS n,
       count(*) AS pasos,
       encode(sha256(convert_to(string_agg(tren || sentido, ',' ORDER BY (tren || sentido) COLLATE "C"), 'UTF8')), 'hex') AS huella
FROM visitas
GROUP BY service_date, clave
ORDER BY 1, 2;
