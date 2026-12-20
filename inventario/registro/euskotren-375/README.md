# Qué trenes de Euskotren quedan por incorporar

Corte del 20 de diciembre de 2026, Europe/Madrid. Incidencias [#647](https://github.com/ebotiab/Oniel/issues/647) y [#375](https://github.com/ebotiab/Oniel/issues/375).
En este inventario provisional se distinguen los servicios entre áreas de los refuerzos locales. Todavía no se suma ningún recorrido de Euskotren como cubierto por la aplicación.

## Qué se cuenta

Se toman las estaciones en orden, agrupando los andenes de cada estación. Cada combinación de línea, sentido de marcha y paradas identifica un patrón. El sentido lo determina el orden. En siete patrones de la E1 cambia el valor de `direction_id` en la misma edición sin que cambie el orden. Un tren que circula cinco días cuenta como cinco trenes-día.

La copia de Transitous de la edición 20261219043158 de Eusko Trenbideak tiene 10.663 viajes, 35 calendarios semanales y 29 excepciones de supresión. Tras aplicar las fechas quedan 103 [patrones con servicio](patrones.tsv) en las 13 líneas del fichero. De ellos, 29 son de la E1, entre 50 estaciones.

| Servicios de la E1 | Patrones | Trenes-día desde el corte | Criterio |
| --- | ---: | ---: | --- |
| Matiko con Pasaia, Deba, Elgoibar o Eibar y Pasaia con Durango o Deba | 15 | 938 | Candidatos regionales por comunicar áreas distintas, en los dos sentidos |
| Matiko con Traña-Abadiño, Ermua con Eibar o Azitain y Zumaia con Pasaia o Añorga | 11 | 1.834 | Refuerzos dentro de un área de cercanías |
| Durango con Elgoibar en ambos sentidos y Eibar hacia Durango | 3 | 16 | Por determinar la función de estos cortos |

Los 15 patrones son los que se leen en la fuente. La discrepancia de Arroa puede cambiar el número efectivo. Los tres cortos se mantienen identificados, fuera de las exclusiones definitivas. Tampoco se descartan sus tramos compartidos.

### Cómo se separan los servicios

- La [memoria de la red de ETS](https://www.ets-rfv.euskadi.eus/contenidos/noticia/nptv_segundo_pts_ferroviario/es_def/adjuntos/MEMORIA.pdf), apartado 5.1.6.2, distingue la relación de Bilbao a Donostia de los servicios locales que la refuerzan. El extremo en Amara de esa descripción histórica ha cambiado. Los cuadros de Euskotren de [ida](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Matiko-Pasaia.pdf) y [vuelta](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Pasaia-Matiko.pdf) y el horario de diciembre llegan a Pasaia.
- El [plan territorial del Gobierno Vasco](https://www.euskadi.eus/contenidos/informacion/7261/es_4123/adjuntos/PTS-ME-9_AP_ed3.pdf) identifica las cercanías de Bermeo (A3), Durango (A4), Lezama (A5), Hendaia (B1), Zumaia (B3) y el servicio de Ermua a Elgoibar (C1). Una distancia de unos 50 km, por sí sola, no decide la inclusión. Se contrasta la función de la relación con las [definiciones del INE](https://www.ine.es/daco/daco43/notatvir.pdf), p. 5. El [Observatorio del Ferrocarril 2024](https://cdn.transportes.gob.es/portal-web-transportes/ferroviario/observatorio/ofe_2024.pdf), pp. 80 y 121–122, agrupa la oferta de Euskotren con las cercanías a efectos estadísticos y menciona los viajes más largos.
- Se excluyen por su función las relaciones de Txorierri (E3 y E3a), Bilbao a Bermeo (E4), Topo (T0 y T1), metro (L3), tranvía (41, TR, TG1 y TG2) y funicular (FE). Se comprueba aparte que los servicios FCC enlazan Lezama por Matiko y Kukullaga con las ramas de cercanías, de acuerdo con el [plan de explotación de la línea 3](https://www.atuc.es/sites/default/files/euskotren_cierra_el_plan_de_explotacion_de_la_linea_3_del_metro_de_bilbao.pdf). Cualquier nueva relación de la E1 y cualquier nueva línea exigen clasificación.

## Qué falta por verificar

1. **Arroa-Zestoa en sentido Bilbao.** Los [301 trenes-día](arroa.tsv) afectados salen de Pasaia. Son 164 viajes del fichero en los que se pasa de Zumaia a Deba saltándose un índice de la secuencia de paradas. La omisión también está en las copias anteriores del PAN. En el cuadro de vuelta se comprueban diez filas que incluyen Arroa entre las dos, con servicio por frecuencias. Se conserva el dato de cada fuente, sin insertar horas calculadas. En Altzola el operador indica expresamente las horas de parada mediante una nota y las variantes se mantienen separadas.
2. **Navidad.** El [Punto de Acceso Nacional](https://nap.transportes.gob.es/ConjuntoDato/Detail/1062) de Euskotren se ha contrastado mediante las ediciones del 17 y 18 conservadas en [Mobility Database](https://mobilitydatabase.org/feeds/gtfs/mdb-2715). Su fecha fin es el 31 de diciembre. Hay 994 trenes-día de la E1 más allá de esa fecha en cada edición, fuera del cómputo. Las dos dejan sin representar los días 24, 25 y 31. En la copia transformada del 19 hay 156, 49 y 156 trenes respectivamente. El domingo 27 faltan cinco circulaciones respecto a la edición anterior.
3. **Enero.** La última copia contrastada declara vigencia del 19 de diciembre al 24 de enero. El [detalle diario](calendario-e1.tsv) muestra oferta de la E1 en 21 de los 36 días desde el corte. Faltan las fechas de lunes a viernes de las semanas del 4, 11 y 18 de enero. Se califican como horario sin respaldo. Hay que volver a comprobarlas con las próximas ediciones antes de afirmar qué circula.
4. **Identificadores.** En la [versión ec3a962](https://github.com/ebotiab/Oniel/commit/ec3a962c00618953a316c1f753721751a4374c81) se cotejan los 1.498 nodos y los operadores de horarios. Solo Pasaia tiene un nodo a menos de 250 m, a 211 m de distancia. Hay que distinguir las dos estaciones. Las [claves de la E1](estaciones-e1.tsv) se conservan para el cruce con las instalaciones de ETS.

## Reproducción

Los [orígenes, fechas de consulta y huellas SHA-256](fuentes.json) identifican cada edición. Los dos GTFS de diciembre del PAN se consultan en un archivo de terceros. La copia de [Transitous](https://api.transitous.org/gtfs/es_Euskotren.gtfs.zip) es una transformación y el enlace puede cambiar de contenido. El [catálogo del CTB](https://data.ctb.eus/api/3/action/package_show?id=horarios-servicios-euskotren) identifica la licencia CC BY 4.0 para los horarios de Euskotren. Las tablas son un análisis de los datos de Eusko Trenbideak con agrupación de andenes, filtrado de fechas y clasificación propia. No se distribuyen aquí los PDF. Para la incorporación en la base de datos queda por archivar la edición reutilizable definitiva y sus condiciones.

Desde `inventario/`, con las dependencias del inventario y `pdftotext`, guardar los ficheros `pan17`, `pan18`, `transitous19` y `vuelta` bajo los nombres registrados en `fuentes.json`. La opción `--visor` usa el directorio del acta de producción de ec3a962 con `acta.json`, `index.json` y `coverage.json`. Se puede omitir para repetir el análisis de las fuentes por separado.

```sh
python contraste_euskotren.py "$ORIGINALES" "$SALIDA" --visor "$ACTA"
for fichero in medicion.json patrones.tsv estaciones-e1.tsv calendario-e1.tsv arroa.tsv
do
    cmp "$SALIDA/$fichero" "registro/euskotren-375/$fichero"
done
python -m unittest -q test_euskotren
```

El [resultado](medicion.json) recoge las tres lecturas, las diferencias de oferta por fecha y el cotejo con el visor. Si cambia un fichero de entrada hay que revisar su procedencia y las diferencias antes de renovar la huella.
