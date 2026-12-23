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
