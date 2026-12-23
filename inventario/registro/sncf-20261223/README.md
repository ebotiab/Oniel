# TER de Portbou del 23 de diciembre de 2026

A las 05:30 de Madrid hay dos previsiones diferentes para el 86967. El [calendario de SNCF del día 22 por la noche](../sncf-20261222-noche) incluye un solo TER a Portbou el 23, el 86983 de las 13:46. El calendario y las previsiones de llegada se contrastan por separado.

| Tren | SIRI-Lite | GTFS en tiempo real | Tramo Cerbère–Portbou |
| --- | --- | --- | --- |
| 86967 de Nîmes | Anuncia 22 paradas. Indica salida de Cerbère a las 08:40 y llegada prevista a Portbou a las 08:44. El registro del tren es del día 21. | Anuncia un tren añadido de 21 paradas que termina en Cerbère a las 08:30, sin hora de salida. | Sin confirmar |
| 86969 de Nîmes | Hay 22 paradas en el mensaje. El destino es Narbonne. Las últimas 12, incluidas Cerbère y Portbou, están anuladas. | Termina en Narbonne. Coinciden los diez puntos en servicio. | No se cuenta |
| 86983 de Avignon Centre | Aún fuera de la muestra de las 05:30 | Aún fuera de la muestra de las 05:30 | Previsto en el horario estático |

Se comparan las dos muestras tomadas a las 05:15 y a las 05:30 en Europe/Madrid. Coinciden las 21 primeras estaciones del 86967 y las horas de llegada disponibles. La diferencia se localiza en la salida de Cerbère y el tramo final. Ningún mensaje seleccionado acredita una llegada efectiva a Portbou a esa hora. Una parada anulada puede conservar una hora prevista. El número de estaciones por sí solo resulta insuficiente para distinguir esos dos casos.

## Fuentes y licencia

[Datos de SNCF Voyageurs a través del punto de acceso nacional francés](https://transport.data.gouv.fr/datasets/horaires-sncf). La selección se redistribuye bajo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1.0/), con las [condiciones del portal](https://doc.transport.data.gouv.fr/presentation-et-mode-demploi-du-pan/conditions-dutilisation-des-donnees/licence-odbl#conditions-particulieres-dutilisation). Se extrajeron los viajes relacionados con Portbou y las referencias directas de avisos. Se conservaron las horas y los identificadores del proveedor.

| Archivo de origen | Datos publicados |
| --- | --- |
| [SIRI-Lite ET](https://proxy.transport.data.gouv.fr/resource/sncf-siri-lite-estimated-timetable) | Destino declarado, estado y hora de cada llamada. |
| [GTFS-RT TU](https://proxy.transport.data.gouv.fr/resource/sncf-gtfs-rt-trip-updates) | Actualizaciones de viaje con el estado de cada parada. |
| [GTFS-RT SA](https://proxy.transport.data.gouv.fr/resource/sncf-gtfs-rt-service-alerts) | Avisos con mención del tren o la estación en texto o identificadores. |

SIRI-Lite identifica Portbou con `87785956` y el GTFS estático utiliza `71793150`. Los dos identificadores se buscan también al revisar avisos. No se hallaron menciones directas en estas dos descargas. Los avisos generales de línea necesitan un contraste adicional.

## Repetir el contraste

Desde `inventario/` se puede verificar la [selección fechada](observaciones.json) frente al horario estático de la víspera. El [resultado](resultado.json) se obtiene con este comando.

```bash
d=registro/sncf-20261223
PYTHONPATH=. uv run --locked python "$d/comprobar.py" | diff -u "$d/resultado.json" -
```

Para regenerar la selección a partir de las descargas originales se necesitan los tres mensajes de cada hora. Las direcciones en tiempo real cambian de contenido. En la selección se registra la fecha de respuesta y la huella SHA-256 de cada mensaje descomprimido. Los nombres de los ficheros siguen el formato `sncf-20261223-HHMM-` seguido de `siri.xml.gz`, `gtfs-rt-trip-updates.gz` o `gtfs-rt-service-alerts.gz`.

```bash
uv run --no-project --with gtfs-realtime-bindings==3.0.0 python "$d/extraer.py" "$ORIGINALES" 0515 0530 | diff -u "$d/observaciones.json" -
```

## Seguimiento de las llegadas a Portbou

SNCF [advierte de una huelga local](https://www.ter.sncf.com/occitanie/se-deplacer/info-trafic/mouvement-social) el 23 de diciembre en el eje Marseille / Avignon / Port Bou. Es un aviso de línea. No identifica qué trenes cruzan la frontera. El buscador [liO Trafic](https://lio-trafic-occitanie.fr/trafic-temps-reel/votre-trajet) mostraba a las 07:47 dos trenes directos de Perpignan a Portbou, de 07:55 a 08:44 y de 08:54 a 09:44. La consulta de Cerbère a Portbou de las 07:49 ofrecía también los tramos de 08:40 a 08:44 y de 09:40 a 09:44. La búsqueda desde Perpignan sugería además una combinación con el autocar 458867 a las 08:00. El tramo por carretera queda fuera del inventario ferroviario.

Estas son las columnas de la página 2 de la [ficha 23 de liO](https://ter-fiches-horaires.sncf.fr/publish/WEB%20FH23%20PORT-BOU%20-%20NARBONNE%20SEMAINE%20%26%20WE.pdf#page=2) para días laborables, en la versión de diciembre de 2026 verificada el 23 a las 07:48. La ficha y el buscador ofrecen horarios orientativos. En el caso de la salida de las 08:54, la anulación explícita en SIRI pesa más que su presencia en el buscador.

| TER | Perpignan | Cerbère | Portbou |
| --- | ---: | ---: | ---: |
| 86967 | 07:55 | 08:40 | 08:44 |
| 86969 | 08:54 | 09:40 | 09:44 |
| 86983 | 12:56 | 13:42 | 13:46 |

La hora de Cerbère en la ficha corresponde al paso hacia Portbou. En GTFS-RT se distingue entre la llegada a Cerbère del 86967 a las 08:30 y la salida, que no figura en esa actualización. La desaparición de un tren en un mensaje posterior tampoco acredita su llegada.

En la consulta de las 08:00, la última llamada marcada como registrada del 86967 era Perpignan. La del 86969 era Narbonne. Ninguna incluía una hora real de llegada. El 86969 figuraba en las dos fuentes a las 07:30 y solo en SIRI a las 08:00, con las doce últimas paradas anuladas. El 86967 seguía anunciado hasta Portbou en SIRI y hasta Cerbère en GTFS-RT.

La [serie de consultas](dia.tsv) conserva la hora de respuesta de cada fuente, convertida a la hora de Madrid. Cuenta las paradas sin anular en cada mensaje, incluso si hay dos códigos distintos para una misma estación entre fuentes. Una marca `RecordedCall` sin `ActualArrivalTime` no permite confirmar una llegada. Se distinguen las paradas ausentes, anuladas y anunciadas. En una parada anulada puede seguir apareciendo una hora. En GTFS-RT, `ADDED` se refiere al viaje de ese mensaje, no a una nueva vía.

Desde `inventario/`, con el PDF descargado en `$FICHA` y Poppler instalado, se puede comprobar la huella y cotejar las columnas por sus coordenadas. El PDF y el buscador se enlazan como referencia. Las búsquedas se refieren al día de la consulta. El planificador cambia con la hora. Las [selecciones de los mensajes posteriores](dia.json.gz) tienen la misma licencia y procedencia que las iniciales. Para volver a extraerlas hay que usar las copias originales de cada hora.

```bash
d=registro/sncf-20261223
uv run --locked python "$d/ficha.py" "$FICHA"
uv run --locked python "$d/evolucion.py" | diff -u "$d/dia.tsv" -
horas=$(gzip -dc "$d/dia.json.gz" | python3 -c 'import json,sys; print(*sorted(json.load(sys.stdin)))')
uv run --no-project --with gtfs-realtime-bindings==3.0.0 python "$d/extraer.py" "$ORIGINALES" $horas | gzip -9n | cmp "$d/dia.json.gz" -
```

## Qué cambió a las 08:37

En la consulta de las 08:35 SIRI marcó las 26 paradas del 86983 como anuladas. A las 08:37 también lo hizo GTFS-RT. Coinciden la fecha de servicio, el número, el destino y la llegada prevista a Portbou a las 13:46. El identificador completo del viaje en GTFS-RT y sus 26 paradas coinciden con la edición estática del día 22. [El cruce](supresion.py) descarta únicamente esa circulación del 23. Se conservan las otras 109 fechas de ese tren y los 644 TGV del fichero. El [resultado](supresion.json) enumera las consultas en las que coinciden ambas fuentes. Varias consultas pueden corresponder a la misma respuesta del proveedor.

No se puede afirmar que ese día no hubiera TER a Portbou. En el 86967 el indicador de Cerbère cambia a `RecordedCall` en la respuesta de las 08:40:38. El de Portbou conserva `EstimatedCall` a las 08:43:49 y cambia a `RecordedCall` a las 08:45:24, sin hora real de llegada. La consulta de las 08:45 aún devuelve la respuesta de las 08:43:49. En GTFS-RT la relación añadida terminaba en Cerbère. La discrepancia queda abierta y no se añade una circulación por deducción.

El [buscador de liO](https://lio-trafic-occitanie.fr/) ofrecía desde Cerbère las llegadas a Portbou de las 08:44 y 09:44. La consulta de las 09:40:46 aún ofrecía la de las 09:44 desde Cerbère. No indicaba el número de tren. A esa hora SIRI seguía dando por anuladas las doce últimas paradas del 86969. [La comparación](lio.tsv) distingue las propuestas ferroviarias directas de la combinación con el autocar 458867 desde Perpignan y de los resultados sin medio de transporte identificado. Se compara cada llegada o salida de Portbou con la hora prevista de la última consulta de tráfico iniciada en un minuto anterior. Una coincidencia de hora no identifica al tren.

En la respuesta de las 09:43:44, SIRI mantenía para el 86969 la parada de Portbou a las 09:44 como `EstimatedCall`. A las 09:45:18 ya figuraba como `RecordedCall`. En ambas respuestas las últimas doce paradas seguían anuladas, incluida Portbou, y faltaba la hora real de llegada. El cambio de etiqueta por sí solo no prueba que el tren llegara. En GTFS-RT ya no aparecía el 86969. Se mantiene la discrepancia con el buscador y no se añade el trayecto.

El buscador también ofrecía llegar a Portbou a las 11:44 desde Cerbère y Perpignan. En las dos consultas de tráfico anteriores a esos resultados no aparecía un TER a esa hora. A las 09:59:28 SIRI publicó una previsión coincidente del 86981 de Perpignan a Portbou. La primera parada está prevista a las 10:54. El registro del tren es del día 21. En el mensaje de GTFS-RT de las 10:03:51 no aparece este servicio.

### Salida de Portbou a las 10:03

A las 10:01:15 liO ofrecía un TER directo a Perpignan, con llegada a las 11:00. Se descarta la combinación con el autocar 458864. Los horarios de salida y llegada coinciden con la previsión de SIRI para el 86964, cuyo registro también es del día 21. La salida de Portbou cambió de `EstimatedCall` a `RecordedCall` entre las respuestas de las 10:02:39 y las 10:04:13, sin `ActualDepartureTime`. No hay confirmación de la salida efectiva. El tren tampoco figura en la consulta de GTFS-RT de las 10:03:51.

La comparación distingue las llegadas a Portbou de las salidas. Las horas previstas no se cuentan como observadas. Se conservan por separado en [la serie](dia.tsv) los cuatro campos de llegada y salida. Las consultas de GTFS-RT por sí solas no aportan una hora real.

### Cómo comprobarlo

Los datos de [la búsqueda](lio.json) son las horas, los hechos necesarios para el contraste y la huella del texto visible en la primera pantalla de resultados. La web cambia con el tiempo. Para repetir la extracción de consultas guardadas, `lio.py --capturas DIRECTORIO` lee ficheros `lio*-fichas.json` y `sortie*-fichas.json` con una lista y una entrada de estado `panel`, la hora ISO con zona en `hora` y el texto en `txt`. El resumen se puede comprobar sin acceder a la web.

Desde `inventario` se ejecutan estos controles con el entorno del proyecto.

```bash
d=registro/sncf-20261223
uv run python "$d/lio.py" | diff -u "$d/lio.tsv" -
PYTHONPATH=. uv run python "$d/supresion.py" | diff -u "$d/supresion.json" -
PYTHONPATH=. uv run python "$d/pruebas.py"
```
