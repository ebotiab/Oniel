# Madrid – Huelva sin parada comercial en Sevilla

Consulta del 23 de diciembre de 2026 para [#311](https://github.com/ebotiab/Oniel/issues/311). En los [ocho archivos diarios](posiciones.tsv) se examinaron 3.157.009 filas del grupo `renfe_ld` del 15 al 22 de diciembre, incluidos los registros sin coordenadas. El 02384 no aparece. El [calendario](calendario.tsv) lo incluye los siete días del 16 al 22 y en 38 fechas del periodo estudiado.

La ausencia de un número en las posiciones no prueba una cancelación. Tampoco determina si el tren siguió la 454 hacia San Jerónimo o pasó por otra rama de Majarabique. Se mantiene la hora programada y queda pendiente el acceso en este itinerario.

## Cómo separar los trenes

| Número | Recorrido y horas programadas | Parada comercial en Santa Justa | Días en el calendario del 15/12 al 24/01 | Filas de posiciones del 15 al 22/12 UTC |
| --- | --- | --- | ---: | ---: |
| 02384 | Madrid 18:05 – Huelva 22:15 | No | 38 | 0 |
| 02375 | Huelva 17:42 – Madrid 22:19 | Sí | 40 | 6.298 |
| 02494 | Madrid 09:25 – Huelva 14:17 | Sí | 40 | 5.954 |
| 13095 | Sevilla 20:46 – Huelva 22:38 | Sí, sale de allí | 39 | 2.948 |

El 13095 aparece en los ocho archivos con Huelva como parada de referencia. Es un Regional con origen en Sevilla. Su llegada está prevista 23 minutos después de la del 02384. Se conservan ambos servicios por separado. Los registros del 02375 y del 02494 respaldan únicamente sus propios itinerarios. Véase el [contraste de las dependencias de Sevilla](../itinerarios-20261222/README.md).

Los recuentos se hacen por el número inicial del identificador de viaje. Se busca también el prefijo 02384 en las otras fuentes del fichero. El resultado es cero. El código de parada 43019 permite una segunda comprobación, con 2.369 filas. Es el identificador de Huelva en el mensaje y no acredita que el tren ya estuviera en la estación. Las filas son actualizaciones de posición, por lo que varios registros pueden corresponder a una sola circulación.

## Fuentes y reproducción

Fuente: Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Posiciones normalizadas por [Valfiguer](https://trenes.valfiguer.com/). Se reutilizan las [URL diarias y las huellas SHA-256 de los ocho archivos completos](../acceso-sants-365/fuentes.json). Los extractos de los trenes de Vilafranca no se usan en la medición. El horario comercial procede de las [ediciones de Renfe conservadas por el inventario](../../fuentes.json), incluidos sus calendarios y excepciones.

Desde `inventario`, para repetir la medición de posiciones se necesitan los ocho ficheros completos con el nombre de la URL en un directorio. La variable `DIRECTORIO` señala esa carpeta. El programa comprueba cada huella antes de leer el archivo.

```bash
d=registro/huelva-20261223
uv run python "$d/contrastar.py" --originales "$DIRECTORIO" | diff -u "$d/posiciones.tsv" -
uv run python "$d/contrastar.py" | diff -u "$d/calendario.tsv" -
uv run python "$d/pruebas.py"
```
