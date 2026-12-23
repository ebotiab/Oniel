# Cuatro días más en el horario de Euskotren

Consulta del 23 de diciembre de 2026 a las 07:30 en Madrid. El [índice de Moveuskadi](https://opendata.euskadi.eus/transport/moveuskadi/data-index-gtfs.json), consultado a las 08:07, fecha el fichero de trenes de Euskotren a las 07:01:32. Se compara el [original del 23](../../originales/euskotren_2026-12-23_0730.zip) con el [original del 22](../moveuskadi-20261222/originales/euskotren.zip). El periodo común va del 23 de diciembre al 31 de enero, ambos incluidos.

| Cambios en la E1 | 4 de enero | 5 de enero | 6 de enero | 7 de enero |
| --- | ---: | ---: | ---: | ---: |
| Regionales entre áreas | 65 | 65 | 65 | 65 |
| Durango a Elgoibar a las 06:09 | 1 | 1 | 1 | 1 |
| Trenes de proximidad excluidos | 103 | 103 | 103 | 103 |
| De los 66 incluidos, con salto de índice en Arroa | 16 | 16 | 16 | 16 |

Hay 264 circulaciones regionales adicionales y 412 de proximidad fuera del alcance. Se han cotejado las dos direcciones y los horarios en cada parada, incluidos los calendarios y sus excepciones. En el periodo común no se pierde ninguna circulación regional de la edición anterior. Se conserva una sola expedición interurbana de Matiko a Hendaia el 2 de enero bajo la etiqueta FCC. El resto de FCC, con origen o destino en Lezama, queda fuera. La selección de los tres servicios cortos se apoya en [los cuadros cotejados con el operador](../e1-704).

## Qué queda pendiente

- Los cuatro días tienen la misma oferta regional que el lunes 28 de diciembre, hasta el segundo. El 6 de enero es festivo en Euskadi según el artículo 1 del [Decreto 90/2026](https://www2.irekia.euskadi.eus/contenidos/informacion/5907/es_2296/Calendario-laboral-2027.pdf). Los cuadros de [ida](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Matiko-Pasaia.pdf) y [vuelta](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Pasaia-Matiko.pdf) distinguen los días laborables de los festivos. Es necesario aclarar qué horario aplica ese día antes de contarlo como verificado.
- El fichero del 23 contiene 1.116 circulaciones del ámbito estudiado. En 348 se observa el [salto de Zumaia a Deba](../euskotren-375). No se ha calculado ninguna hora para Arroa-Zestoa.
- El GTFS llega al 31 de enero, pero sigue sin ofrecer regionales para el 8, del 11 al 15, del 18 al 22 y del 25 al 29 de enero. Son 16 fechas sin respaldo. La referencia de 15 fechas de la [edición previa al día 22](../euskotren-375) solo llegaba al 24 de enero. Al ampliarse el periodo hasta el 31 se añadieron cinco días sin datos. Esta edición aporta cuatro de los veinte. Se conserva el histórico anterior al 23 de diciembre fuera de la comparación.

Este control corresponde a [#375](https://github.com/ebotiab/Oniel/issues/375) y [#753](https://github.com/ebotiab/Oniel/issues/753). No incrementa los recuentos de producción.

## Fuentes y reproducción

Datos de Eusko Trenbideak, Gobierno Vasco, [Moveuskadi](https://opendata.euskadi.eus/transport/moveuskadi/euskotren/gtfs_euskotren.zip), bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). El [registro](fuentes.json) identifica la consulta, las huellas SHA256 y las referencias documentales. Los dos GTFS se conservan completos para el contraste. Solo se estudian los servicios del ámbito descrito y se cuenta por separado la oferta de proximidad de la E1. Los PDF se enlazan para comprobación.

Desde `inventario/` se puede reproducir el [resultado](resultado.json).

```bash
d=registro/e1-20261223
PYTHONPATH=. uv run --locked python "$d/calendario_e1.py" | diff -u "$d/resultado.json" -
PYTHONPATH=. uv run --locked python "$d/pruebas.py"
```
