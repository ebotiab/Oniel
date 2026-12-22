# Horarios de Navidad entre Tortosa y Vinaròs

Contraste del 20 de diciembre de 2026 para [#691](https://github.com/ebotiab/Oniel/issues/691). El [aviso de Rodalies](https://rodalies.gencat.cat/ca/detalls/article/12_17_Reduccio_Nadal) rige del 22 de diciembre al 6 de enero, ambos incluidos. El [cuadro de la R16](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_17_Reduccio_Nadal/R16-A3-A-partir-22-16-26-NADAL.pdf) se identifica por el SHA-256 `8123915b1277f77a9ea32775e9a2c12e39038a54b3cc81acc64de530d7c96945`. El pie impreso lleva fecha de julio. Solo se toma como específico de Navidad por el aviso y sus leyendas del 24 y 25. Se facilita el enlace oficial sin redistribuir el PDF.

Descargar ese PDF y ejecutar desde `inventario` con Poppler y el entorno de este directorio.

```sh
PYTHONPATH=. uv run python registro/tortosa-691/comparar.py /ruta/al/cuadro.pdf > /tmp/contraste-r16.tsv
diff -u registro/tortosa-691/fechas.tsv /tmp/contraste-r16.tsv
```

[El resultado por día y sentido](fechas.tsv) coteja las 28 filas del cuadro principal durante 16 días con las dos entregas de Renfe conservadas en [originales](../../originales). La oferta de Avant Exprés que se repite al pie no forma otra circulación. Se comparan las horas en el orden de las columnas con parada. En la columna final figuran el código de estación y la hora publicada seguida de la del fichero. Por Tortosa un tren puede pasar dos veces por L’Aldea. Se mantiene la identidad de ambas visitas. Para los números distintos se cotejan candidatos, sin cambiar números ni asignar trenes a partir de una coincidencia de horas.

- En 362 combinaciones de fila y fecha coinciden las horas. Se incluyen los candidatos 18052 con 18054 y su prolongación 18084, el 18055 con la prolongación 18189 y los dos Avant Exprés. Al pie, el de salida de Barcelona a las 17:50 aparece como 08869 en vez del 08968 del cuerpo. El fichero de Renfe usa 35968. Para las 6:00 de Tortosa aparecen 18868 y 35869.
- Las leyendas excluyen el 33718 los domingos y el 30716 los sábados. En las cuatro fechas afectadas tampoco aparecen los candidatos del fichero. El cuadro retira dos trenes expresamente por Navidad. Se tratan aparte en [#688](https://github.com/ebotiab/Oniel/issues/688).
- Difieren 73 combinaciones. El 18093 marca en L’Aldea las 12:01 y las 12:42 frente a las 11:56 y las 12:32. En el 18096 las diferencias entre Vinaròs y la primera visita a L’Aldea alcanzan 17 minutos. En Vilanova se compara la hora del fichero de largo recorrido con la del cuadro. El cotejo posterior de [la continuación 18098](../../ordinario.py) ya conserva las 23:02 en la aplicación. Las otras diferencias atañen al 33718, 30722 y 33704 hacia València.
- Para otras siete combinaciones no aparece el candidato. El 14016 falta el 24 y el 31 de diciembre. El 14018 falta el 25 y 26 de diciembre y el 1, 2 y 6 de enero, además de los dos domingos. El fichero nacional ofrece un 14014 los días 26 de diciembre, 2 y 6 de enero que carece de fila propia en el cuadro. Su ausencia en la tabla no justifica suprimirlo.

Se reservan los patrones de los 18093 y 18096 hasta el 16 de enero, el de los 14018, 14022 y 14304, y el del 14016. Quedan fuera del indicador de horario verificado mientras persistan las diferencias. El aviso no permite deducir horarios después del 6 de enero, la identidad de los números diferentes ni cambios en el trazado. Se conservan las fechas de los GTFS a falta de una rectificación confirmada.

## Horas que mostró Renfe el 22 de diciembre

El [visor de Renfe](https://tiempo-real.largorecorrido.renfe.com/renfe-visor/trenesConEstacionesLD.json) permite contrastar los horarios del día. La [muestra](consultas.tsv) recoge 128 respuestas diferentes y un error HTTP 503. La primera consulta fue a las 12:30 y la última a las 23:56, hora de Madrid. Las seis respuestas de la última hora de muestreo mantienen los mismos resultados para las 24 salidas. Se comparó el campo `hs` con la salida en el cuadro de Navidad y en los GTFS del 22 de diciembre de Renfe y del 18 de Rodalies.

De las [24 salidas examinadas](salidas.tsv), en seis coinciden las tres fuentes, en siete solo coinciden el visor y el cuadro, y en seis el visor ofrece una tercera hora. En otras cinco faltó la observación. En L’Aldea se separan las visitas anterior y posterior a Tortosa. El 18093 figura a las 12:01 y a las 12:42. El 18096 figura a las 19:54 en Vinaròs, a las 20:12 en Ulldecona y a las 20:43 y las 21:14 en L’Aldea.

El 14304 figura a las 19:00 en L’Aldea y a las 19:14 en Ulldecona. El cuadro muestra allí las 18:38 y las 18:51 para el 33704, y el GTFS nacional, las 18:51 y las 19:13 para el 14304. El 14016 también difiere en L’Aldea. Se mantienen los identificadores por separado. Estas horas describen el contenido del visor durante la muestra. Quedan por acreditar la hora efectiva de paso, la identidad de los servicios con números diferentes y la aplicación a los demás días.

### Repetir el contraste

Para cotejar otra copia conservada del día se necesita el PDF citado arriba y los mensajes originales con la forma `pasos-ld-20261222-HHMMSS.json` y su registro `.json.meta` al lado. El registro contiene la URL, el estado HTTP, el código de salida y la huella SHA-256. Se comprueban la fecha y las huellas antes de agrupar por tren, estación y visita. Los archivos TSV incluyen los hechos del contraste y las referencias a los mensajes. El servicio en directo cambia con el tiempo y no se puede recuperar esta muestra descargándolo otro día.

```sh
PYTHONPATH=. uv run python registro/tortosa-691/pruebas.py
PYTHONPATH=. uv run python registro/tortosa-691/visor.py /ruta/a/consultas /ruta/al/cuadro.pdf /tmp/r16-2212 --hasta 2026-12-22T23:59:59+01:00
diff -u registro/tortosa-691/consultas.tsv /tmp/r16-2212/consultas.tsv
diff -u registro/tortosa-691/salidas.tsv /tmp/r16-2212/salidas.tsv
```
