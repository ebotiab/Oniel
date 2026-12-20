# Comprobación del horario de Renfe del 20 de diciembre de 2026

A las 02:01 de Madrid se descargó el [GTFS de Renfe](https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip). La [ficha de descarga](fuente.json) recoge la procedencia, licencia, fecha y huella. Los tres ZIP son originales de Renfe Viajeros, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). El del día 19 es el que utiliza [la versión contrastada](https://github.com/ebotiab/Oniel/commit/68695522cc8c58ff28251ef75850a7b487fd18bc).

## Resultado

Los **42.815 pares de número y fecha** desde el 20 de diciembre coinciden en ambas ediciones. La [medición](medicion.json) compara la composición de los bloques y, para cada par, todas las combinaciones de producto, paradas ordenadas, horas al segundo y permisos de subida y bajada. Se respeta la multiplicidad. El número de variantes baja de 5.907 a 5.610 por diferencias en días anteriores. Hay 1.381 bajas del 18 y, para el 19, 213 altas, 72 bajas y 45 cambios. La nueva descarga se conserva para el contraste y se mantienen las ediciones publicadas para consultar el pasado.

La última columna diaria comparable a la oferta habitual sigue siendo la del 24 de enero de 2027, con 1.045 números. El 25 aparecen dos. Las apariciones aisladas hasta el 29 de septiembre de 2027 no prolongan la vigencia general. Se procesan tanto el calendario semanal como las 14.043 excepciones de la nueva entrega. El recuento incluye la oferta completa del fichero antes de clasificar servicios. No acredita por sí solo ni la circulación efectiva ni la cobertura nacional.

Se mantienen las 296 ausencias de doce números hacia Andalucía y de regreso respecto a la edición del 18 (#584). No consta que sean cancelaciones. El 17031 figura en 22 fechas comunes desde el corte (#607). El 15918 y el 18096 tienen 36 cada uno. No cambian los permisos ni las paradas en esas fechas. El 18097 no figura en el periodo común.

En las ofertas del 14123 y del 38123 (#626), el fichero del día 19 incluye para ese sábado el paso por Villena a las 08:22. El del 20 añade para el día anterior la alternativa de las 07:59. Las dos descargas coinciden en los 36 días comunes desde el 20 para cada número. Se conservan las diferencias sin inferir que hubiera dos trenes físicos.

## Reproducción desde inventario

```bash
python cotejo_diario_renfe.py originales/google_transit_av_ld_md_2026-12-{18,19,20}.zip \
  --desde 2026-12-20 --numero 14123 --numero 38123 --numero 17031 \
  --numero 15918 --numero 18096 --numero 18097 | cmp - registro/renfe-20261220/medicion.json
```

[Incidencia #633](https://github.com/ebotiab/Oniel/issues/633) · [Inventario #357](https://github.com/ebotiab/Oniel/issues/357)
