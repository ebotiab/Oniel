# El 17031 en Guadiana y Montijo el 21 y el 22 de diciembre de 2026

El tren de Badajoz hacia Cáceres presenta posiciones cercanas a la 026 a la altura de Guadiana y a la 520 en Montijo y en dirección a La Garrovilla. Las posiciones dejan sin resolver dónde enlaza una línea con otra. Se mantiene la revisión de [#607](https://github.com/ebotiab/Oniel/issues/607).

| Fecha de recepción en Madrid | Guadiana, 026 | Montijo y El Molino, 520 | La Garrovilla, 520 |
| --- | ---: | ---: | ---: |
| 21 de diciembre | 17 | 2 | 14 |
| 22 de diciembre | 11 | 2 | 8 |

Cada cifra cuenta posiciones distintas dentro de la ventana geográfica y del día. Se aplica el criterio de [montijo.py](../../montijo.py). Para aceptar un eje, la distancia tiene que ser inferior a tres metros y la del otro superior a siete. Las distancias al trazado de referencia permiten comparar las dos líneas. Se desconoce la precisión real de cada posición.

## Límites de la observación

* El 21 faltan posiciones entre las 15:13:53 y las 15:14:53. Los extremos de ese minuto distan 3.945 m. A las 15:17:23 aparece un punto 5.235 m al oeste del anterior, recibido 15 segundos antes.
* El 22 las consultas de las 15:10:31 y las 15:10:55 sitúan el tren en puntos separados por 4.669 m en línea recta. Sus cabeceras difieren en 15 segundos. De las 15:11:44 a las 15:12:07 se observa otro salto hacia el oeste de 2.239 m.
* El identificador de viaje de Renfe conserva el sufijo del día 21 en la muestra del 22. El reloj de la cabecera figura aproximadamente una hora por detrás de la consulta. Valfiguer marca la corrección horaria aplicada en el fichero del 21. Se conservan las dos referencias de tiempo de cada origen. La fecha de recepción separa las muestras. El [GTFS de Renfe del día 22](../renfe-20261222) usa el mismo identificador desde el 21 hasta el 31 de diciembre con excepciones los días 25, 26 y 27. Tanto el 21 como el 22 tienen circulación prevista.

Los saltos son diferencias entre coordenadas sucesivas comunicadas. La velocidad real del tren y la posición de las agujas que usó no se deducen de esos intervalos. Tampoco se pueden extrapolar estos datos al sentido opuesto.

## Reproducción y procedencia

Desde `inventario/`, con el entorno del inventario y los originales de los tramos de Adif disponibles, ejecutar lo siguiente.

```sh
d=registro/montijo-20261222
python "$d/comprobar.py" | diff -u "$d/mediciones.tsv" -
```

Por la salida de diagnóstico se escriben los recuentos, los saltos superiores a dos kilómetros entre posiciones próximas a la zona de estudio y los cambios de eje o retrocesos en las ventanas. Cada salto indica las dos consultas, las longitudes geográficas, la distancia en metros y las diferencias en segundos entre las consultas y entre los relojes de la fuente.

Origen de las posiciones del 22, [Renfe Data](https://data.renfe.com/dataset/posicion-vehiculos-av-ld-md), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Se han extraído del [flujo de posiciones](https://gtfsrt.renfe.com/vehicle_positions_LD.json) únicamente la cabecera y la entrada del 17031, con el instante de consulta y la huella SHA-256 de cada respuesta. Para el 21, datos de Renfe Data normalizados por [Valfiguer](https://trenes.valfiguer.com/datos). Se conservan las dos filas del 21 a las 15:45:16 con igual posición y distinta información de retraso. Están fuera de las tres ventanas. Se conserva la cabecera y la selección de filas del 17031 del [archivo del día 21](https://trenes.valfiguer.com/api/v1/historial/2026-12-21.csv.gz). La procedencia y las huellas de ambos ficheros constan en `renfe-17031_2026-12-22.json.gz`. Consulta del 22 de diciembre de 2026.
