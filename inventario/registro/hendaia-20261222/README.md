# El tren de Matiko a Hendaia del 2 de enero

Revisión de [#753](https://github.com/ebotiab/Oniel/issues/753) a partir de las dos copias del
horario de Euskotren descargadas el 21 y el 22 de diciembre de 2026. La prolongación está
**pendiente de corroboración**. No suma kilómetros, estaciones ni servicios verificados en el visor.

## Qué ha cambiado

En el GTFS distribuido por Transitous el 21 de diciembre, el tren de las 17:52 del sábado
2 de enero de 2027 termina en Pasaia a las 20:55. En la edición del 22 mantiene el origen y
la salida, añade Altzola a las 19:26 y sale de Pasaia a las 20:58 hacia Hendaia, donde llega
a las 21:24. La nueva ficha tiene 60 paradas. Cambia de E1 a FCC. De las 288 circulaciones
de FCC contadas por fecha, 287 tienen un extremo en Lezama. La excepción exige contrastar
el recorrido y las paradas antes de aplicar la clasificación de proximidad del Txorierri.

- La búsqueda incluye los dos sentidos y todos los calendarios y excepciones de cada edición.
  Solo aparece el tren directo de ida del día 2. La infraestructura de vuelta permite contrastar
  la continuidad del eje. No da fundamento para añadir un tren de vuelta.
- En la misma fecha hay dos T1 a Hendaia que salen de Pasaia a las 20:47 y las 21:02.
  Ambos proceden de Lasarte-Oria y siguen excluidos como servicios de proximidad.
- Al comparar la E1 por estación y hora cambia un viaje en el intervalo común.
  Las 169 bajas del 21 de diciembre y las 119 altas del 31 de enero corresponden a los
  extremos de las ventanas. Quedan veinte días laborables de enero sin datos de E1 en
  ambas copias. Se mantienen como lagunas del horario.
- En el cuadro ordinario de [Matiko a Pasaia](https://euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Matiko-Pasaia.pdf), los sábados figuran paradas
  en Altzola a las 10:26, 13:26 y 21:26. El [cuadro de la T1](https://euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/T1_LasarteOria-Hendaia_CARTEL_50x70cm_Invierno_2026.pdf) describe otro
  servicio. Estos cuadros por sí solos no resuelven si hay un cambio excepcional el día 2.
  Queda pendiente comprobar la expedición en una fuente del operador que cubra esa fecha.

## Cómo se ha medido la posible ampliación

Se han recorrido en orden los nodos de las dos relaciones de la T1 de OpenStreetMap.
Para comparar los dos sentidos se orientan desde Pasaia y se cortan en el límite del IGN
en el Bidasoa. Se exige un solo cruce por trazado. El cálculo usa ETRS89 / UTM 30N.
La distancia desde Pasaia hasta el límite es de 13.500,52 m en la ida y 13.516,13 m en la
vuelta. La distancia de Hausdorff es de 9,68 m. Es un corredor común. No se suman los dos
resultados. El punto de cruce del trazado del GTFS está a 2,86 m del de las relaciones.

La referencia de partida es `pasaia-euskotren` de `bilbao-pasaia`. Hay nueve paradas adicionales
del lado español. La última es Ficoba-Irun, a unos 111 m de la frontera según el eje de ida.
Hendaia queda fuera de la medición. La relación de cada sentido aporta 61 vías de OSM
hasta el cruce, incluidas las que atraviesan la frontera. Faltan etiquetas de velocidad máxima
en cuatro de ida y seis de vuelta. Se conservan los huecos sin deducir valores.

## Cómo reproducir el contraste

Desde `inventario/` con las dependencias del proyecto se pueden ejecutar las siguientes órdenes.

```sh
cd registro/hendaia-20261222
PYTHONPATH=../.. ../../.venv/bin/python bidasoa.py | diff -u contraste.json -
PYTHONPATH=../.. ../../.venv/bin/python -m unittest pruebas
```

[El resultado](contraste.json) conserva las correspondencias de las paradas, los dos
itinerarios y las diferencias de calendario. [El manifiesto](fuentes.json) da la URL, la
consulta y el SHA-256 de cada fichero antes de la compresión local. En las dos relaciones de OSM se han omitido el nombre y el identificador de cuenta y la referencia al conjunto de cambios. El campo `sha256_descarga` conserva la huella de la respuesta íntegra. Las copias del GTFS
proceden de Transitous, distribuidor independiente. Los datos de Eusko Trenbideak se
atribuyen al operador conforme a [la ficha del CTB](https://data.ctb.eus/api/3/action/package_show?id=horarios-servicios-euskotren) y a la
[licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). El límite procede del
Instituto Geográfico Nacional, CC BY 4.0. Las relaciones y los datos derivados de
[© colaboradores de OpenStreetMap](https://www.openstreetmap.org/copyright)
se distribuyen bajo ODbL 1.0. Los cuadros horarios y el aviso institucional se citan para
consulta. Solo se archivan las fuentes reutilizables.
