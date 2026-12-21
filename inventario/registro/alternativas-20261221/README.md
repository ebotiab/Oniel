# Qué queda entre el catálogo y lo comprobado

Corte del 21 de diciembre de 2026, hora de Madrid. La [última versión verificada](../9b43552) acredita **13.356,115 km de los 13.400,465 km en estudio**. La diferencia de 44,350 km incluye posibles exclusiones, itinerarios ya dibujados que requieren más pruebas y tramos con revisiones pendientes. No es la distancia que falta por dibujar en España.

## Dónde están los 44,350 km

[Los 20 intervalos](pendientes.tsv) se obtienen del [contraste de la versión 9b43552](../../salida/9b435523d73e/geometría.json). Se separan las partes comunes hasta las agujas, se corta cada sección en todos los límites de los recorridos y se cuenta una vez cada intervalo físico. Basta que el intervalo esté contrastado en uno de los ejes coincidentes para que se incorpore al total. Por ejemplo, las partes de la 130 que faltan al mirar esa fila sola se han contabilizado ya en otros ejes.

| Ejes | Km sin acreditar | Situación a este corte |
|---|---:|---|
| 930 y directa de la 204 | 20,596 | El cruce de fuentes de este informe no encuentra un servicio ferroviario del alcance que utilice esas dos variantes. Se mantienen como candidatas de control. |
| 416 y 420 | 4,382 | Verificar el acceso a Moreda por la 416 y el directo desde Las Maravillas hasta Bobadilla. Hay que separar el baipás de Moreda y las paradas en Antequera-Santa Ana. |
| 132 y 130-I | 6,715 | Hay pasos individuales por Olloniego y Villallana. Su sentido y fecha no se pueden extender a los demás trenes por las mismas paradas. |
| 702 y 454 | 7,009 | Faltan la posición de la bifurcación en [Grisén](https://github.com/ebotiab/Oniel/issues/310) y la asignación del enlace de [Majarabique](https://github.com/ebotiab/Oniel/issues/311). |
| 270 y 276 | 5,569 | Pendientes la [salida hacia Sant Andreu](https://github.com/ebotiab/Oniel/issues/690) y la [entrada a Sants desde L’Hospitalet](https://github.com/ebotiab/Oniel/issues/696). |
| 468 y 740 | 0,079 | Hay 74 m en [Antequera](https://github.com/ebotiab/Oniel/issues/695) y 5 m en [Pravia](https://github.com/ebotiab/Oniel/issues/686). El cambio de Pravia está fusionado y pendiente de comprobar en el servidor. |
| **Total sin duplicados** | **44,350** | **12 ejes con algún intervalo pendiente en este catálogo** |

## Por qué se mantienen separadas las alternativas

En esta [medición](medicion.json) se leen las ofertas de Renfe antes de aplicar la clasificación de los patrones. Se expanden los calendarios y excepciones entre el 15 de diciembre y el 24 de enero, incluidos fines de semana. Se toma la edición efectiva de cada fecha y se agrupan las filas del mismo número y día. Se compara después con el catálogo de recorridos ferroviarios. Las dos candidatas suman 20,596 km. No se descuentan del catálogo nacional en este informe.

### De Tardienta a Canfranc

Los seis números de Regional que continúan al norte de Huesca en las ediciones analizadas ofrecen **162 combinaciones de número y día**, 81 por sentido. Hay 48 en fin de semana y 136 desde el día 21. Todos tienen parada comercial en Huesca (74200) entre Tardienta y Ayerbe o en el orden inverso. Los [dos recorridos](https://github.com/ebotiab/Oniel/issues/460) coinciden con la secuencia de paradas de los originales.

La 070 y la 212 comunican la estación con la 204. Diez posiciones del 17 de diciembre sitúan el 15640 y el 15645 en esos tramos y en la salida de la 204 hacia Ayerbe. La directa de la 204 (022040010, 2.296 m) evita Huesca. Para incorporarla hace falta identificar un servicio que la utilice. El programa avisa si aparece una oferta hacia el norte sin esa parada.

### De Madrid al Henares

La 930 por Vallecas mide 18.300 m hasta San Fernando. En la oferta de venta de Renfe hay 436 combinaciones de número y día en el conjunto de paradas de control del Henares y Soria. **20** muestran Atocha y Guadalajara en la misma secuencia, con los números 17408, 35403 y 35408. En las **17** a partir del 16 de diciembre, las 16 paradas del tramo coinciden en orden con la C2. Las horas de salida en las 14 paradas interiores difieren entre uno y dos minutos. Las diferencias en Guadalajara son mayores, de 12 o 33 minutos. Quedan anotadas por separado. De las 17 combinaciones hay 12 desde el corte del día 21. Las tres del 15 de diciembre son anteriores al inicio del control de Cercanías y no se marcan como coincidencias.

La proximidad horaria no basta para decidir qué servicio presta el tren. Los avisos de Renfe para [Zaragoza y Guadalajara](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/abril/pat-zaragoza-guadalajara) y [Soria y Madrid](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/abril/pat-soria-madrid) explican los desplazamientos por carretera y el enlace con Cercanías. Las dos páginas consultadas a las 08:32 de Madrid el 21 de diciembre conservan las huellas de las referencias del 17. El [itinerario suspendido por la vía de contorno](../../criterios/infraestructura-suspendida.tsv) sigue registrado. La comprobación no acredita un regional por Vallecas durante el plan ni resuelve el itinerario posterior a las obras. La C2 se utiliza exclusivamente para la comparación. Sus horarios no se incorporan a Oniel.

## Fuentes y repetición

Los [originales y huellas](../../fuentes.json) identifican la cartografía de Adif y Adif AV, los horarios de Renfe Viajeros y las posiciones del 17. Los datos de Renfe se usan bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). El suplemento de contraste utiliza los ZIP completos del [conjunto de Renfe](https://data.renfe.com/dataset/horarios-cercanias) en las ediciones del 16, 17 y 18 de diciembre, por ese orden. Las huellas requeridas son los campos `original_sha256` de `rodalies-20261216`, `rodalies-20261217` y `rodalies`. Se cotejaron las copias del 21 a las 08:10 y 08:53 con la del 18. El inventario conserva solo la parte regional de las descargas mixtas. Cuando cambie el original será necesario disponer de esas ediciones completas para repetir el cotejo de la C2.

La [comprobación de la edición del 21](../renfe-20261221-0203) compara el horario de Media Distancia con el del 19 utilizado aquí. Las 41.690 combinaciones desde el día 21 no cambian. Las cifras históricas de este informe son las de las ediciones aplicadas en cada fecha.

Desde `inventario/`, en esta revisión del repositorio, se puede repetir la comparación y verificar el cómputo sin descargar el visor.

```bash
export PYTHONPATH=.
p=registro/alternativas-20261221
uv run --locked python "$p/verificar.py" --comprobar /ruta/c2-16.zip /ruta/c2-17.zip /ruta/c2-18.zip
uv run --locked python "$p/intervalos.py" salida/9b435523d73e | cmp - "$p/pendientes.tsv"
uv run --locked python -m unittest discover -s "$p" -p ejemplos.py
```

La opción `--todos` de `intervalos.py` incluye los metros ya verificados y los ejes que los acreditan. La comparación de longitudes y las siete pruebas de ejemplo funcionan sin los ZIP completos de Cercanías.
