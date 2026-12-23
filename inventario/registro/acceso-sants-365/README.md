# El acceso a Sants de los regionales desviados por Vilafranca

El 23 de diciembre de 2026 se revisaron las 56 circulaciones con salida del 15 al 21 de diciembre, ocho por día. La [medición](medicion.tsv) respalda los 27 pasos ya publicados por la 276 entre L’Hospitalet de Llobregat y Barcelona-Sants. Para los otros 29 se necesita una fuente que distinga el acceso. El paso por el tramo común de la 240 no basta. Seguimiento en [#365](https://github.com/ebotiab/Oniel/issues/365).

| Resultado | Circulaciones | Qué se pudo comprobar |
| --- | ---: | --- |
| Acceso por la 276 | 27 | Hay una secuencia por circulación, en el sentido esperado. Corresponden a los trenes 15032, 17050, 17056, 18093 y 18096. |
| Sin filas de ese número y día | 9 | Los siete días del 17505 y el día 15 del 15035 y el 17056. |
| Con posiciones fuera de la zona | 8 | Las 520 filas del 15032 de los días 15 y 17 y del 15035 del 16 al 21 quedan fuera de la zona de estudio. |
| Sin posición intermedia que distinga el acceso | 12 | El 17501 del 15 al 21 y el 18093 del 15 al 19 tienen 173 filas en la zona. 65 repiten la misma coordenada de Sants y 108 caen en el tramo común. |

De las 108 observaciones del tramo común, cuatro están a menos de un metro de la 240 y de la 276 a la vez. No se asignan a ninguna de las dos por proximidad. La coordenada fija de Sants (41,379074° N, 2,139723° E) se repite incluso con distintos estados del tren. No identifica la vía de entrada o de salida. La falta de datos de posición tampoco demuestra que un tren se cancelara.

## Cómo se hizo el contraste

Se toman el número, el día de salida y el sentido de los [56 casos de la revisión 141](../revision-141/vilafranca.tsv). El código compara la clasificación calculada con la columna de acceso solo después de medir cada viaje. Las coordenadas y los tiempos proceden del archivo diario de posiciones. Se leen del 15 al 22 en UTC para cubrir la madrugada del 18096. Se usa Europe/Madrid y las observaciones anteriores a las 03:00 corresponden a la salida del día anterior para estos ocho trenes. El sufijo del identificador de Renfe puede cambiar al cruzar la medianoche.

Se cruzan 21.293 filas con la zona de longitud entre 2,075° y 2,150° E y latitud entre 41,32° y 41,41° N. Se consideran los 18 tramos del catálogo de Adif que intersectan el rectángulo ampliado 0,001° en su contorno. El tramo de la 276 es 022760200 y el de la 240 es 022400130. Se aplica el criterio de [#727](../hospitalet-727/README.md) a todos los viajes.

- Cada posición admitida debe estar a menos de un metro de la 276 y a más de diez metros de cualquier otro tramo. La recepción debe seguir a la hora de cabecera en un máximo de 20 segundos.
- Una serie exige dos o más observaciones del mismo viaje, con avance de ambos relojes y un máximo de 45 segundos entre recepciones. Cada paso debe superar 30 m en el sentido esperado y la serie debe cubrir al menos 100 m.
- Se separan las series en cada discontinuidad. Por ejemplo, el 17050 del 20 de diciembre tiene 13 puntos exclusivos y un hueco de 13 minutos. Solo se usa la secuencia de las 17:28:53 a las 17:31:38. Las posiciones no equivalen a horas reales de llegada comercial.

## Fuentes y reproducción

Fuente: Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Datos normalizados por [Valfiguer](https://trenes.valfiguer.com/). Los [recortes](originales) conservan la cabecera y las filas seleccionadas sin cambiar los valores ni el orden. Se conserva la marca de Valfiguer de hora de cabecera y corrección de una hora del reloj de la fuente. No se vuelve a aplicar esa corrección. [Fuentes, fechas, licencias y huellas](fuentes.json). [Infraestructura de referencia](../../fuentes.json).

Desde `inventario` se ejecutan estos controles.

```bash
d=registro/acceso-sants-365
PYTHONPATH=. uv run python "$d/contrastar.py" | diff -u "$d/medicion.tsv" -
PYTHONPATH=. uv run python "$d/pruebas.py"
```

Para comprobar también la extracción se puede añadir `--originales DIRECTORIO` a `contrastar.py`. Se necesitan los ocho ficheros diarios completos con el nombre de la URL. Se compara la huella de cada fichero y cada fila seleccionada. No se consulta la API de Oniel.
