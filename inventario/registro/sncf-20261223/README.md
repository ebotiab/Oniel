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
