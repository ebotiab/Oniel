# Cuatro llegadas a Sants por L’Hospitalet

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
