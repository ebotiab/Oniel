# Los pasos por Moreda, Las Maravillas, Villallana y El Padrún

Consulta del 21 de diciembre de 2026. El [desglose de los intervalos pendientes](../alternativas-20261221) distingue la geometría ya cargada de la asignación de un tren a cada alternativa. Aquí se revisan **5.908 mensajes de posición** de los días 12 a 20 de diciembre. Las fechas anteriores al 15 ayudan a distinguir las ramas y no se extrapolan a los horarios posteriores.

## Qué se puede acreditar

| Lugar | Observaciones de Renfe | Consecuencia |
|---|---|---|
| Moreda | 23 puntos distinguibles de la 414 en 23 combinaciones de número y fecha. Hay muestras de los ocho números de Media Distancia entre Granada y Huércal-Viator. | Se confirma el baipás en ambos sentidos. No hay un punto inequívoco en la 044160010 hacia la estación ni en la 044100040 desde ella. No se asigna a un Intercity el trazado de otro tren por coincidencia de paradas. |
| Las Maravillas | Se revisaron 2.937 mensajes del entorno. Ninguno distingue el acceso directo a Bobadilla por la sección 044200010. | El [plan de Renfe](avisos.json) describe seis autobuses rápidos y cuatro con todas las paradas. Los diez atienden Antequera AV y Antequera-Santa Ana. El recorrido ferroviario conservado pasa por Santa Ana. El Alvia tiene transbordos distintos según destino. |
| Villallana | 283 posiciones junto al río en 47 combinaciones de número y fecha. De estas, 197 posiciones corresponden a 32 casos entre el 15 y el 20. | No hay un punto inequívoco sobre la vía I por el túnel. La falta de recepción y el ajuste de las coordenadas a la cartografía limitan lo que se puede deducir sobre esa vía. |
| El Padrún | En 16 circulaciones se observan las dos secciones de la 132 en orden hacia Ablaña. De ellas, nueve corresponden al periodo del 15 al 20. En una más solo se identifica una de las secciones. | Se mantienen separados los pasos por Olloniego y por la 130. Un solo tramo observado no permite asignar el otro ni invertir el sentido de paso. |

Las posiciones no permiten certificar que una alternativa esté clausurada, que se utilice exclusivamente en un sentido o que todos los trenes de una relación empleen el mismo recorrido. Ninguna ausencia en este muestreo se usa para retirar infraestructura del inventario.

## Cruce de Asturias

El [detalle por número y fecha](asturias.tsv) compara el archivo con la versión de las fichas posterior a [#721](https://github.com/ebotiab/Oniel/pull/721) y las ediciones efectivas de Renfe en el inventario.

- De los 41 pasos con evidencia suficiente entre el 15 y el 20, se reconocen los 18 registrados. Hay 14 en la vía del río y cuatro por Olloniego.
- Otros **20 pasos** tienen una pareja de paradas en el horario y requieren contraste en la importación y en producción. Hay 15 en la vía del río y cinco por Olloniego. Un mismo tren puede utilizar ambas variantes en distintos lugares. Cada fila corresponde a un paso.
- Para tres pasos del día 15 en Villallana no hay una pareja de paradas verificable en la edición de trabajo. Se mantienen identificados el 04080, el 04140 y el 04170. El 04060 del 16 solo tiene una sección acreditada en la 132.

## Método y límites

Las [fuentes de posiciones](fuentes.json) son de Renfe Data bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). [Valfiguer](https://trenes.valfiguer.com/) conserva y normaliza los mensajes. El extracto conserva las filas completas de `renfe_ld` en cuatro ventanas calculadas desde las secciones de interés, con una única cabecera. Los límites, fechas, URL, huellas y recuentos se adjuntan para repetir la extracción. Se citan por separado [los avisos del operador](avisos.json) revisados el 21 de diciembre. La versión descargada de cada página tiene una huella distinta de la consulta del 18. Se han vuelto a consultar los términos de los planes de transporte.

Se usa la marca de tiempo comunicada en cada fila, convertida a la hora de Madrid. Se cuenta una sola vez cada coordenada de un tren en un lugar y una fecha aunque cambie su identificador de viaje. Se proyecta el punto en ETRS89 / UTM 30N y se compara con todas las secciones del modelo. Solo se acepta a 10 m o menos de la sección y a más de 80 m de cualquier otra. En Villallana, la referencia junto al río se limita a la parte separada, entre los metros geométricos 3.680 y 6.910 de la 061300170. El [resultado](contraste.json) conserva la hora, sección, distancia proyectada desde su origen y error transversal de cada punto aceptado. Estas distancias sobre el dibujo no sustituyen los kilómetros oficiales de Adif.

## Repetición

Desde `inventario/`, con esta revisión y las dependencias del inventario, se puede comprobar el extracto incluido.

```bash
export PYTHONPATH=.
p=registro/ramales-20261221
uv run --locked python "$p/verificar.py" | cmp - "$p/contraste.json"
uv run --locked python "$p/cruzar.py" | cmp - "$p/asturias.tsv"
uv run --locked python -m unittest discover -s "$p" -p ejemplos.py
```

Para regenerar el extracto desde los nueve archivos de Valfiguer, guardar cada original con el nombre `AAAAMMDD.csv.gz` y ejecutar `uv run --locked python "$p/extraer.py" /ruta/originales /ruta/directorio-nuevo`. El registro de huellas y el CSV descomprimido deben coincidir con los de esta carpeta.
