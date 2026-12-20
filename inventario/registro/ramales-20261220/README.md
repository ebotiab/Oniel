# Los pasos por Grisén y Majarabique del 20 de diciembre de 2026

Se comparan dos tipos de información que publica Renfe. El visor de larga distancia indica por qué dependencias pasa cada tren. Las posiciones publicadas permiten contrastar una parte del recorrido con los ejes de Adif. No se puede deducir una aguja dentro de una estación a partir de una posición aislada.

## Grisén y la 702

En los siete servicios coinciden el sentido de las posiciones y el orden de las dependencias de Renfe. Los 00605, 00609, 00613 y 00801 van de Plasencia de Jalón hacia Cabañas de Ebro. Los 00606, 00610 y 00672 hacen el recorrido contrario. Entre los dos extremos aparecen el cambiador 70715, el enlace A7070 y la estación 70706 de Grisén. El paso por una dependencia no implica parada comercial.

Se han conservado 87 posiciones distintas sobre el tramo 027020010 de Adif. La selección exige menos de un metro hasta el eje y ninguna otra sección a diez metros o menos. La progresión entre la primera y la última muestra de cada tren supera un kilómetro. Las progresivas de [resultado.json](resultado.json) se miden en metros sobre la geometría proyectada de la sección. No son puntos kilométricos oficiales. Las coordenadas de Renfe siguen de cerca los ejes cartográficos. Su ajuste al eje no acredita esa precisión física.

Estas observaciones corroboran el uso del ramal en ambos sentidos. En [#310](https://github.com/ebotiab/Oniel/issues/310) falta ubicar el desvío de la 200 dentro de Grisén, que determina hasta dónde comparten vía los trenes que siguen hacia Casetas. Se mantienen pendientes los metros que dependen de esa identificación.

## Majarabique

El Alvia 02494 pasa por 37805, B5101, B5102, B5119 y 51003, en ese orden. El 02375 invierte la secuencia. Hay 34 consultas que recogen cada uno de esos dos itinerarios. Son repeticiones de la información de un solo día.

En una ventana de un minuto, tres posiciones consecutivas del 02494 se sitúan en los ejes 442, 454 y 442. Con una sola de ellas se le habría podido asignar la 454 por error. Se mantiene el recorrido hacia Sevilla-Santa Justa por Los Naranjos. Entre los trenes con paso por Huelva que figuran en las 184 consultas no aparece el 02384. La ausencia de una observación no acredita una supresión ni permite elegir el ramal de San Jerónimo. El acceso del 02384 sigue pendiente en [#311](https://github.com/ebotiab/Oniel/issues/311).

## Fuentes y reproducción

- [Posiciones de Renfe AV, LD y MD](https://data.renfe.com/dataset/posicion-vehiculos-av-ld-md), CC BY 4.0. Se conservan las 81 respuestas originales con las observaciones seleccionadas en [posiciones.zip](posiciones.zip). [fuentes.json](fuentes.json) da sus fechas de consulta y huellas SHA-256. El contraste usa el campo de tiempo del vehículo interpretado como tiempo Unix y lo presenta en Europe/Madrid. La hora de consulta se guarda aparte. Hay en torno a una hora de diferencia entre ambas marcas. No se han inferido retrasos ni horarios a partir de ellas.
- [Visor de larga distancia de Renfe](https://tiempo-real.largorecorrido.renfe.com/renfe-visor/trenesConEstacionesLD.json), consulta pública del 20 de diciembre entre las 08:29 y las 23:45 de Madrid. [secuencias.json](secuencias.json) conserva las huellas, la fecha de consulta y las coincidencias con las cuatro series de códigos indicadas, en el orden de la lista desde el índice cero. Se registran también los números observados con la dependencia 43019 de Huelva. No se redistribuye el contenido del visor. Las coincidencias de esta parte del cotejo se reproducen con los hechos anotados.
- Red de Adif y Adif AV, V68, según [las fuentes del inventario](../../fuentes.json). La comparación con los ejes se repite sobre los originales del inventario.

Desde el directorio `inventario` se ejecuta `PYTHONPATH=. uv run python registro/ramales-20261220/verificar.py | diff - registro/ramales-20261220/resultado.json`. El programa comprueba las huellas de las posiciones, identifica el viaje y la hora en cada original, verifica la distancia a todos los ejes próximos y contrasta el sentido de los siete servicios con los datos del visor de Renfe.
