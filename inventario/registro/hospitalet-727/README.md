# Pasos por L’Hospitalet en ambos sentidos

## Cuatro llegadas a Sants

Consulta del 21 de diciembre de 2026. Corresponde a [#727](https://github.com/ebotiab/Oniel/issues/727). Es una comprobación anterior a la publicación en Oniel. No se suma aún al balance del visor.

| Tren | Día de salida en diciembre | Recepción en Madrid | Posiciones | Desplazamiento hacia Sants |
| --- | --- | --- | ---: | ---: |
| 15032 | 16 | 16 de 13:44:52 a 13:45:07 | 2 | 128,0 m |
| 17050 | 19 | 19 de 17:36:37 a 17:38:37 | 9 | 839,9 m |
| 17056 | 19 | 19 de 22:06:14 a 22:08:29 | 10 | 1.060,0 m |
| 18096 | 19 | 20 de 00:08:44 a 00:10:29 | 7 | 1.119,2 m |

Se comprueba el tramo 022760200 del catálogo V68 entre L’Hospitalet y Barcelona-Sants. El programa utiliza las coordenadas originales y la geometría del inventario. En cada observación exige menos de un metro hasta ese eje y más de diez metros hasta cualquiera de las otras seis referencias del entorno que se enumeran en `comprobar.py`. En el conjunto de las 28 muestras, la mayor distancia al eje fue de 0,326 m y la menor a otro eje fue de 10,288 m. Esta proximidad geométrica describe las posiciones publicadas, sin suponer esa precisión en la localización del tren.

Las dos marcas de tiempo deben avanzar en cada par de observaciones. Se admiten como máximo 45 segundos entre recepciones y 20 segundos entre la cabecera y la recepción. La distancia a Sants a lo largo del eje debe disminuir más de 30 metros por observación y al menos 100 metros en la serie completa. El 15032 solo tiene dos muestras válidas, con 15 segundos entre ellas. A diferencia de un punto aislado, permiten distinguir el sentido.

El registro del 18096 cae en la madrugada posterior a su salida. Se conserva el identificador original del viaje. La fecha escrita al final de ese identificador no determina el día del servicio. Se conservan las marcas de corrección del reloj que publica el archivo, sin aplicarles otro desplazamiento. No se incluye un nuevo paso del 17056 por su continuación tras la medianoche.

## Fuente y reproducción

Fuente: Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Datos normalizados por [Valfiguer](https://trenes.valfiguer.com). El archivo de Valfiguer es de terceros. Las horas y los desplazamientos de la tabla son un cálculo sobre las posiciones, sin sustituir el horario comercial.

[Fuentes, licencias y huellas de control](fuentes.json) de los tres originales diarios. El extracto conserva en orden las filas completas de los cuatro números de tren de `renfe_ld` en los originales de los días 16, 19 y 20. Se ha conservado una sola cabecera. La licencia de la geometría y su procedencia figuran en el [catálogo del inventario](../../fuentes.json).

Desde `inventario/` se puede comprobar el resultado sin conectar con la API de Oniel.

```sh
PYTHONPATH=. uv run --locked python -B registro/hospitalet-727/ejemplos.py
PYTHONPATH=. uv run --locked python -B registro/hospitalet-727/comprobar.py | diff -u registro/hospitalet-727/medicion.json -
```

La medición documenta cuatro entradas adicionales por la 276. No extiende esas conclusiones a fechas sin observaciones ni a los demás trenes desviados. La conciliación con el calendario y con los 56 viajes de la semana corresponde al cotejo del visor.

## Cinco pasos con salida el 21 de diciembre

La [segunda consulta](dia-21/fuentes.json), del 22 de diciembre de 2026, añade 41 posiciones de Renfe. Los ocho trenes desviados por Vilafranca suman 56 viajes del 15 al 21. Junto con las cuatro llegadas anteriores y los 18 casos de la [revisión 128](../revision-128/vilafranca.tsv), se dispone de evidencia de vía para 27 viajes. Siguen sin asignación los otros 29. La vía ya estaba dibujada en el visor. No se suman kilómetros por confirmar más trenes.

| Tren | Sentido de marcha | Recepción en Madrid | Posiciones | Desplazamiento |
|---|---|---|---:|---:|
| 15032 | Hacia Sants | 21, 13:00:08 a 13:02:08 | 9 | 1.106,2 m |
| 17050 | Hacia Sants | 21, 17:48:54 a 17:51:39 | 12 | 1.250,1 m |
| 17056 | Hacia Sants | 21, 22:14:16 a 22:16:31 | 10 | 1.067,5 m |
| 18093 | Hacia L’Hospitalet | 21, 09:41:53 a 09:42:53 | 5 | 805,1 m |
| 18096 | Hacia Sants | 22, 00:04:16 a 00:05:16 | 5 | 1.069,6 m |

El [resultado reproducible](dia-21/medicion.json) contrasta el sentido de cada viaje y las siete secciones de referencia de Adif. A lo largo de estas cinco series, la mayor distancia al eje de la 276 es de 0,375 m y la menor a otra sección es de 10,288 m. Se conserva el registro original normalizado por Valfiguer y se verifica la secuencia de los dos relojes sin volver a corregir la hora de cabecera. La posición más próxima al límite de diez metros pasa también el control con toda la red.

El archivo agrupa por días UTC. Las posiciones del 18096 en el fichero del 21 que se sitúan en la 276 se recibieron en Madrid el día 22. El identificador de Renfe cambió al cruzar la medianoche. Las cinco posiciones válidas pertenecen a la misma salida del día 21. El 17050 y el 18096 tienen observaciones en todas las fechas del plan. La falta de pruebas de otros viajes se mantiene en [#365](https://github.com/ebotiab/Oniel/issues/365).

Desde `inventario/` se puede repetir la comprobación con el extracto de las filas de larga y media distancia de los cinco trenes. El cálculo contrasta el identificador de viaje, la geometría y las horas. El número de tren por sí solo no asigna la vía.

```sh
PYTHONPATH=. uv run --locked python -B registro/hospitalet-727/comprobar.py --dia-21 | diff -u registro/hospitalet-727/dia-21/medicion.json -
```

Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer).

### Validación en la base aislada

La API del ensayo de #727 devolvió 287 recuentos en siete tramos para 41 días, 363 pasos y sus listas completas, nueve cierres y diez recorridos. En el visor pasaron las ocho pruebas de Vilafranca en escritorio y móvil. Entre ellas se comprueba que la simulación del día 22 incluye la salida del 18096 del día 21. Esta medición es anterior al turno de publicación y no entra en el total verificado.
