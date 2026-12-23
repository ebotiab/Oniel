# Regionales de Catalunya del 23 de diciembre al 21 de enero

El [fichero de Renfe Viajeros](fuente.json) del 23 de diciembre de 2026 a las 04:30 de Madrid aclara tres horarios de Nochebuena y amplía los días con oferta en Lleida y L’Aldea. Estos datos se preparan para [#765](https://github.com/ebotiab/Oniel/issues/765). La publicación y el recuento en producción se comprueban aparte.

## Qué viaja por ferrocarril

De los 130.290 registros del fichero mixto, 3.885 corresponden a servicios regionales de las líneas R11, R13, R14, R15, R16 y R17. Se excluyen 106.908 de Cercanías, 17.713 de autobús y 1.784 del tranvía metropolitano. El [recorte](seleccion.json) conserva las referencias incompletas para poder auditarlas. En cada uno de los 30 días el 18059 carece de paradas y el 18050 solo tiene una. No se puede reconstruir un viaje con ellas. Quedan 3.825 combinaciones de número y día con al menos dos paradas en 85 estaciones.

### R11 el 24 de diciembre

El [cuadro especial de Rodalies](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_17_Reduccio_Nadal/R11_2026-A3-a-partir-22-12-26-NADAL.pdf) y la nueva oferta regional coinciden en el origen, las horas, el destino y el número de paradas. Los cuatro trenes llegan a Barcelona Sants. El [GTFS nacional del 23](../renfe-20261223) conserva otra versión en tres de ellos.

| Tren | Versión nacional | Oferta regional y cuadro de Navidad |
| --- | --- | --- |
| 15770 | Figueres 05:41 – 07:40 | Girona 06:14 – 07:40 |
| 15862 | Portbou 12:35 – 15:10 | Portbou 12:35 – 15:10 |
| 15866 | Portbou 14:05 – 16:40 | Portbou 14:35 – 17:10 |
| 15868 | Figueres 15:15 – 17:10 | Figueres 15:46 – 17:40 |

Los 30516 y 30520 coinciden en todas las estaciones y horas con los 15816 y 15820, respectivamente, durante los 14 días en que figuran con esos números. Se mantienen una sola vez. Las bajas expresas de los trenes 15738 y 15850 del 25 de diciembre siguen sujetas al aviso.

### Días sin salida en Navidad

La [página 2 del cuadro de la R11](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_17_Reduccio_Nadal/R11_2026-A3-a-partir-22-12-26-NADAL.pdf#page=2) marca en amarillo el tren 15738 que sale de Barcelona a las 20:46. La leyenda excluye el 25. El GTFS regional omite el 24 y lo ofrece el 25. El nacional incluye ambos días. No se dan por comprobadas las dos fechas del 15738. El 2 de enero el 15738 falta en las dos ofertas, una ausencia distinta de las excepciones de Navidad. El 15850 de Figueres a las 06:41 ya falta el día 25 en la edición regional como indica la página 4. Consulta del 23 de diciembre a las 05:15 de Madrid, SHA-256 `001b23f32a04920a8db0352c91e7392a175315fcd992952a9b24f9176f7c5786`.

En la R16 el GTFS regional ya recoge la ausencia del 18135 de Barcelona el 24 y del 18120 de Tortosa el 25. El nacional todavía publica los dos. El contraste comprueba las horas y los extremos de los cuatro trenes cada día del 23 de diciembre al 6 de enero, sin cambiar los ficheros originales.

### R13 entre Lleida y Les Borges Blanques

Los regionales 33500 a 33509 suman 190 circulaciones en 19 fechas. Frente al [recorte del 18](../../originales/rodalies_2026-12-18.zip), la oferta común desde el 23 mantiene 100 y añade otras 90 el 24 de diciembre, del 1 al 6 de enero y los días 17 y 21 de enero. No se extrapola a los días sin respaldo ni se prolonga el recorrido a través del transbordo por carretera.

### R16 en L’Aldea

Se contrastan 120 paradas entre Ulldecona y Tortosa, incluidas las 20 del 17 al 21 de enero que quedaban fuera de la edición del 18. El enlace se comprueba por la sucesión de estaciones y por la hora en ambos sentidos. El tren puede pasar dos veces por L’Aldea. Los viajes 18054 y 18055 se contrastan con los tramos nacionales 18084 y 18189 y con los regionales 18052 y 18056. Para los trenes 18093 y 18096 se usan los regionales 18094 y 18096. Queda fuera de este cotejo la discrepancia de itinerario de [#691](https://github.com/ebotiab/Oniel/issues/691).

## Repetir el contraste

Desde `inventario/`, con las dependencias del proyecto y los originales archivados, se puede ejecutar

```sh
PYTHONPATH=. uv run python registro/regionales-20261223/comprobar.py | diff -u registro/regionales-20261223/resultado.json -
```

El [resultado](resultado.json) separa las variaciones de la ventana de fechas de los cambios en los días comunes. Cuenta antes y después por número, fecha, línea, bloque, paradas, horas y permisos. La comparación de las seis líneas incluye también las R14, R15 y R17. Una diferencia entre ficheros puede reflejar solo una numeración distinta. Se contrasta antes de contarla como un viaje nuevo.

La [fuente y sus huellas](fuente.json) identifican la descarga y el recorte de Renfe Viajeros, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Con el original mixto de esa edición se puede repetir la selección mediante [recortar.py](../../recortar.py). Los ficheros publicados conservan únicamente los servicios regionales seleccionados.
