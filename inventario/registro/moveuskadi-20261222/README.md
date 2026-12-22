# Horarios de Euskotren y Renfe publicados por el Gobierno Vasco

El 22 de diciembre de 2026 a las 21:12 en Madrid se consultó el [índice de Moveuskadi](https://opendata.euskadi.eus/transport/moveuskadi/data-index-gtfs.json).
Se seleccionaron por separado los ficheros de Euskotren y RENFE Media. El primero
también contiene servicios urbanos y el segundo incluye trenes de larga distancia de
toda España. El recuento en este directorio sirve para comprobar las fuentes. No incorpora
todos los servicios de esos ficheros al visor.

## El viaje del día 2

El [original de Euskotren](originales/euskotren.zip) confirma el servicio de Matiko a
Hendaia del 2 de enero de 2027, identificado en [el primer contraste de la frontera](../hendaia-20261222).
El operador publica la expedición 15791310 como FCC. Incluye la parada en Altzola a las
19:26 y permite subir y bajar en las paradas de la prolongación. Es una excepción con fecha
concreta frente al cuadro ordinario de sábados. Las dos expediciones de la T1 con origen
en Lasarte-Oria se mantienen separadas.

En el [resultado](resultado.json) se comparan las filas de las dos distribuciones por sus
claves, sin depender del orden del archivo. Coinciden los 9.446 viajes, las 32 reglas de
calendario, las 26 excepciones y las horas y paradas de los 152.677 registros. Se admite
la distinta precisión de coordenadas y distancias. El programa comprueba también los
espacios finales de tres nombres y los valores por defecto que la copia deja en blanco.
La copia de Transitous y el fichero oficial representan la misma edición.

La publicación del dato respalda la existencia de un tren programado. La verificación
en el visor sigue pendiente en [#753](https://github.com/ebotiab/Oniel/issues/753).
Se mantienen sin completar las veinte fechas laborables de enero para las que no hay E1.

## Renfe

Los tres ZIP tienen distinta huella. Las siete tablas del [fichero de Moveuskadi](originales/renfe_media.zip)
coinciden byte a byte con la descarga directa de Renfe de las 20:30 y con el fichero
ensayado para [#733](https://github.com/ebotiab/Oniel/issues/733). Se guardan los SHA-256
de las tablas descomprimidas. Los 5.220 viajes son el total de la fuente antes de contrastar
fechas, autobuses, plazas compartidas y recorridos. No se suman dos veces.

## Reproducción y atribución

Desde la carpeta `inventario` se ejecutan las siguientes órdenes.

```sh
cd registro/moveuskadi-20261222
PYTHONPATH=../.. ../../.venv/bin/python moveuskadi.py | diff -u resultado.json -
PYTHONPATH=../.. ../../.venv/bin/python -m unittest pruebas
```

[El manifiesto](fuentes.json) da las fechas locales, los enlaces y los resúmenes de integridad.
Datos de Eusko Trenbideak y Renfe Viajeros distribuidos por el Gobierno Vasco en
[Open Data Euskadi](https://opendata.euskadi.eus/catalogo/-/moveuskadi-datos-de-la-red-de-transporte-publico-de-euskadi-operadores-horarios-paradas-calendario-tarifas-etc/)
bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Se incluyen los dos ZIP
sin modificar y el resultado del contraste elaborado por Oniel.
