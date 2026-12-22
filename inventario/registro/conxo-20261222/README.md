# Tres pasos más por el enlace de Conxo

El archivo de posiciones permite asignar la línea 842 a tres circulaciones de los días 20 y 21 de diciembre de 2026. La [incidencia #740](https://github.com/ebotiab/Oniel/issues/740) sigue su incorporación. Este contraste por sí solo no acredita una publicación en el mapa.

| Fecha | AVE | Entre paradas | Horario comercial | Posición en la 842 |
|---|---|---|---|---|
| 20/12 | 04384 | Vilagarcía de Arousa → Ourense | 18:00–18:52 | 18:18:23 |
| 21/12 | 04384 | Vilagarcía de Arousa → Ourense | 18:00–18:52 | 18:22:39 |
| 21/12 | 04515 | Ourense → Vilagarcía de Arousa | 13:42–14:39 | 14:24:01 |

Todas las horas son de Madrid. La última columna indica cuándo recibió Valfiguer la posición seleccionada. Puede ser una estimación del operador. No identifica una parada, una hora programada ni la hora exacta de paso. El 04515 figura los domingos en el calendario semanal, pero la excepción del 20 de diciembre lo retira expresamente. No se asigna a otras fechas.

## Cómo se identifica el recorrido

1. [Posiciones](fuentes.json) procedentes de Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Datos normalizados por [Valfiguer](https://trenes.valfiguer.com/). Conservamos las filas completas de los dos números, con las huellas SHA-256 por original, por selección y del CSV sin comprimir. Consulta del 22/12/2026.
2. [Contraste geométrico](../../conxo.py) con las secciones de Adif. Se exige un punto a 5 m o menos de la sección 068420010 y a más de 50 m de la alternativa más cercana. El mismo viaje debe aparecer antes y después en las ramas correctas en un intervalo máximo de diez minutos. Se descartan los indicios incompatibles de paso por Santiago.
3. [GTFS de Renfe del 19/12](../../originales/google_transit_av_ld_md_2026-12-19.zip), [Renfe Viajeros](https://data.renfe.com/dataset/horarios-de-alta-velocidad-larga-distancia-y-media-distancia), CC BY 4.0. Se aplican calendario y excepciones. El sufijo del identificador de posiciones cambia respecto al horario descargado. Se cruza por número, fecha de servicio, sentido y par consecutivo de paradas. Solo se admite un viaje candidato. En [resultados.json](resultados.json) se conservan ambos identificadores y la salida y llegada en segundos desde medianoche.
4. [Capturas del operador](renfe.json) del 20/12, 18:16–18:21. Un mismo punto de la 842 figura en la consulta de las 18:18:13. La cabecera indica las 17:18:12, una hora y un segundo antes. Conservamos ambos relojes. No se aplica esa diferencia al resto de los trenes.

## Reproducción

Desde la carpeta del inventario, ejecutar `python registro/conxo-20261222/comprobar.py`. Para reconstruir el extracto, descargar las dos URL de [fuentes.json](fuentes.json) como `20261220.csv.gz` y `20261221.csv.gz`. Ejecutar el mismo comando con `--extraer CARPETA_DE_ORIGINALES --destino CARPETA_NUEVA` y cotejar las huellas de los dos manifiestos. El fichero de posiciones en directo de Renfe se va sustituyendo. La comprobación utiliza las filas fechadas que se conservan aquí.
