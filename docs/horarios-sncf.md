# Horarios de SNCF por el Pertús y Portbou

Los TGV de SNCF Voyageurs entre París y Barcelona recorren la línea de Barcelona a Figueres (#230) y el tramo español de la sección internacional hasta la frontera del Pertús (#360). Perpiñán sigue siendo un destino exterior.

## Renovación del 18 de diciembre de 2026

Se descargó el [GTFS de SNCF Voyageurs](https://transport.data.gouv.fr/datasets/horaires-sncf) a las 22:10 del 18 de diciembre en Madrid. La última modificación del fichero lleva fecha de las 20:44 UTC del día 18. El [manifiesto](../backend/data/raw/sncf/gtfs_sncf_espagne_2026-12-18.json) conserva la huella SHA-256 del original, la del extracto y los identificadores de los autocares excluidos. Licencia ODbL 1.0.

Entre el 18 de diciembre y el 31 de mayo hay 660 TGV, dos por sentido cada día, y 2.250 TER, de los que 1.026 salen de Portbou y 1.224 llegan. De los 2.910 trenes con fecha, 2.907 coinciden en todo el recorrido con la edición del 17. Las variantes son 74 de TGV y 36 de TER.

- El viernes 18 vuelve a aparecer el 86960 de las 20:06 desde Portbou. En la misma edición hay un autocar 459960 de las 20:21 y otro 459989 en sentido contrario. El horario de trenes de ese día pasa de doce a trece pasos por la vía de ancho estándar. La fuente se modificó después de la salida y no acredita la circulación efectiva.
- El sábado 19 el 86985 suprime una parada francesa. El domingo 20 el 86978 termina antes en Francia. Ambos mantienen sus horas y condiciones de acceso en Portbou y Cerbère.
- El domingo 20 quedan nueve TER. Se retiran los cruces del 86970, 86973, 86974, 86975 y 86987. El 459973 es un autocar. Los nueve trenes de la R11 de ese día se cuentan por separado en la vía de ancho ibérico.

Se conservan los extractos previos. Para contrastar las dos últimas ediciones se comparan todos los trenes por número, fecha y secuencia de paradas. Los 18 viajes del día 17 que quedan fuera del periodo de la edición nueva conservan su calendario anterior.

## Renovación del 17 de diciembre de 2026

El [horario de SNCF Voyageurs](https://transport.data.gouv.fr/datasets/horaires-sncf) publicado el 17 de diciembre a las 21:00 UTC se descargó a las 22:10 en Madrid. El [extracto de España](../backend/data/raw/sncf/gtfs_sncf_espagne_2026-12-17.zip), bajo ODbL 1.0, ocupa 20.538 bytes. La [ficha de extracción](../backend/data/raw/sncf/gtfs_sncf_espagne_2026-12-17.json) conserva las huellas, el identificador de cada autocar excluido y los recuentos. La edición anterior sigue dando servicio a las consultas del 15 y el 16 de diciembre.

El viernes 18 cambian dos viajes de la K8. El TER 86960 no sale de Portbou y el 86989 no llega desde Cerbère por ferrocarril. SNCF recoge en su lugar los autocares 459960 y 459989, con salida a las 20:21 de Portbou y a las 20:49 de Cerbère. No se atribuye el cambio a una causa que el fichero no indica. Ese día se mantienen cinco salidas en tren hacia Francia y siete llegadas. La R11 utiliza la vía de ancho ibérico.

La K8 figura como ferroviaria en `routes.txt` incluso para esas dos circulaciones. Se examinan las paradas de cada viaje. Solo se apartan como autocares los viajes directos entre `StopPoint:OCECar TER-71793150` y `StopPoint:OCECar TER-87785006`, en cualquier sentido. Una mezcla de modos, otra parada intermedia en el autocar o un modo desconocido en Portbou detienen la extracción para revisar el original. El aviso figura en la ficha de la línea. No se registra un corte de vía, que anularía también los doce trenes que sí circulan.

| Del 17 de diciembre de 2026 al 31 de mayo de 2027 | Variantes | Circulaciones |
|---|---:|---:|
| TGV por el Pertús | 74 | 664 |
| TER por Portbou | 33 | 2.268 |
| Total en 166 fechas | 107 | 2.932 |

En el periodo común, las 2.932 circulaciones conservan los horarios, las paradas y los permisos de la edición anterior. En Portbou se cuentan 1.235 llegadas y 1.033 salidas. Por el Pertús siguen pasando dos TGV en cada sentido todos los días. Los dos TER del día 18 son las únicas bajas en fechas comunes.

## Renovación del 16 de diciembre de 2026

El [Point d’Accès National de Francia](https://transport.data.gouv.fr/datasets/horaires-sncf) publica el GTFS de SNCF Voyageurs con licencia [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). El [original archivado](https://transport-data-gouv-fr-resource-history-prod.cellar-c2.services.clever-cloud.com/83582/83582.20261216.003105.338462.zip) coincide byte a byte con la descarga de la fuente del 16 de diciembre a las 10:40 y con la segunda comprobación a las 14:27, hora peninsular. El fichero de 4.780.117 bytes tiene fecha del 15 de diciembre a las 20:41:51 UTC. Las huellas, la fecha de consulta, el origen y los recuentos se conservan en el [manifiesto del extracto](../backend/data/raw/sncf/gtfs_sncf_paris_espagne_2026-12-16.json).

El [extracto](../backend/data/raw/sncf/gtfs_sncf_paris_espagne_2026-12-16.zip) ocupa 9.184 bytes. El mismo procedimiento del 26 de noviembre conserva las 74 variantes completas de la ruta, sus 778 paradas horarias, las 30 filas de estaciones y puntos de parada y las 657 filas de excepciones. Resultan 672 circulaciones, una de cada número al día durante los 168 días del 15 de diciembre al 31 de mayo. El 9704 y el 9708 salen de Barcelona. El 9711 y el 9715 salen de París. En España se mantienen las restricciones de subida y bajada.

- En los 137 días compartidos con la [edición de noviembre](../backend/data/raw/sncf/gtfs_sncf_paris_espagne_2026-11-26.json) coinciden todos los números y las horas en España. El único cambio de esas 548 circulaciones está en Nîmes Pont du Gard. El 9711 llega a las 09:49 en lugar de las 09:48 el 1, 2, 5, 8, 9 y 12 de marzo de 2027. La salida se mantiene a las 09:52.
- El nuevo código `87761007` identifica Valence Ville. Aparece en ocho circulaciones los días 8, 15, 16, 22 y 29 de mayo. Es una estación distinta de Valence TGV, para la que se mantiene la equivalencia de `87763029` con `87810`. Cada una conserva su destino.
- La importación en PostgreSQL resuelve las 74 variantes, con 74 pasos publicados y 444 estimados en los siete tramos de la 050 desde Barcelona. Desde la incorporación de la sección internacional hay además 148 pasos estimados de esos TGV en sus dos tramos españoles. Las horas del túnel se interpolan entre Figueres-Vilafant y Perpiñán. El 18 de diciembre, los cuatro TGV pasan por los siete tramos en las dos ediciones. El histórico de la nueva edición toma el día 16. Al contrastar los 28 días del 15 de diciembre al 11 de enero, resultan 112 circulaciones por tramo en ambas ediciones. Solo Barcelona-Sants, Girona y Figueres-Vilafant reciben paradas de esta fuente.
- El [primer extracto de diciembre](../backend/data/raw/sncf/gtfs_sncf_paris_espagne_2026-12-16.json) se limitaba a los TGV. Para [#368](https://github.com/ebotiab/Oniel/issues/368) se repitió la extracción con los TER de Portbou.

## Los TER de Portbou

El [extracto ampliado del 16 de diciembre](../backend/data/raw/sncf/gtfs_sncf_espagne_2026-12-16.zip) procede del mismo original de SNCF. La [ficha de extracción](../backend/data/raw/sncf/gtfs_sncf_espagne_2026-12-16.json) registra ambas huellas y el número de filas. El fichero de 20.349 bytes conserva los 74 TGV y añade 33 variantes de TER. Son 107 viajes, 1.717 fechas de excepción, 1.446 tiempos de parada, 98 registros de paradas y cuatro rutas. Se usa una única edición del operador con los dos productos. El extracto anterior queda archivado para repetir la comparación.

El indicador `--portbou` selecciona los viajes con el punto de parada español `StopPoint:OCETrain TER-71793150`. Exige Cerbère justo al lado, tanto a la ida como a la vuelta. Las rutas K3, K8 y P13 también contienen trenes que no salen de Francia. No basta con seleccionar la ruta completa. Se conservan las paradas del tren entero y sus límites de circulación. El lector reconoce el producto según la ruta y el tipo de transporte. La tabla de equivalencias de TER incluye 38 puntos de parada. Portbou se asocia a 79315 y Cerbère al código de SNCF 87785006.

Entre el 15 de diciembre y el 31 de mayo se cuentan 1.252 llegadas desde Francia y 1.046 salidas hacia Francia. Las diferencias entre ambos sentidos no se rellenan con trenes supuestos. El 16 de diciembre se recuperó del catálogo francés el [original del 26 de noviembre](https://transport-data-gouv-fr-resource-history-prod.cellar-c2.services.clever-cloud.com/83582/83582.20261126.002511.551839.zip). Su SHA-256 coincide con el de la descarga de ese día. Se volvió a ejecutar el extractor sobre esos mismos bytes con `--portbou`. El [extracto ampliado de noviembre](../backend/data/raw/sncf/gtfs_sncf_espagne_2026-11-26.json) mantiene los 63 viajes de TGV con todos sus detalles y añade 63 de TER, 24 números y 2.187 circulaciones en 157 fechas. El 11 de diciembre hay 14 trenes en la vía de ancho estándar. Desde el 15 de diciembre se aplica la edición más reciente. No se suman los dos calendarios.

## Fuente y extracto del 26 de noviembre de 2026

Se comprobó el [catálogo oficial francés](https://transport.data.gouv.fr/datasets/horaires-sncf), que enlaza el GTFS de SNCF y declara **ODbL 1.0**, con su [licencia](https://opendatacommons.org/licenses/odbl/1.0/). La fuente `sncf-horarios-abiertos` cita SNCF Voyageurs y el punto de acceso nacional; la cobertura muestra esa atribución y licencia con el diseño existente. El extracto se redistribuye bajo esa misma licencia en `backend/data/raw/sncf/`, con las filas originales, y este procedimiento permite reproducirlo. No se cambia la licencia de las otras fuentes.

El original, `Export_OpenData_SNCF_GTFS_NewTripId.zip`, se descargó el **26/11/2026 a las 08:57:56 UTC (09:57:56 CET)**. Su cabecera `Last-Modified` indica 25/11/2026 a las 20:57:08 UTC. Pesa **5.544.385 bytes** comprimido y **98.783.268 bytes** sin comprimir, de los que 83.103.658 son `stop_times.txt`. SHA-256: `e05ea39f6e49db54d2a63e16659cbfa98141c2e8936d56b90741dc3eb86911b9`. El [archivo histórico oficial fechado](https://transport-data-gouv-fr-resource-history-prod.cellar-c2.services.clever-cloud.com/83582/83582.20261126.002511.551839.zip) se descargó también: coincide exactamente en tamaño y huella. El ZIP nacional no se incorpora al repositorio ni se procesa al arrancar Render.

`gtfs_sncf_paris_espagne_2026-11-26.json` conserva procedencia, fecha, cabeceras, URL estable, huellas, tamaño y criterio. El script `backend/src/oniel/gtfs/sncf_extract.py` selecciona la ruta cuyo `route_long_name` es exactamente **Paris - Espagne TGV**; exige una única coincidencia y conserva todos sus viajes, todas sus paradas de viaje, calendarios, paradas y padres, agencia, metadatos y las demás referencias aplicables. Conserva también tablas vacías. Rechaza tablas desconocidas para revisar un cambio de esquema antes de renovar. El ZIP de salida es determinista.

| Tabla | Filas del extracto |
|---|---:|
| agency.txt | 1 |
| routes.txt | 1 |
| trips.txt | 63 |
| stop_times.txt | 656 |
| calendar_dates.txt | 614 |
| stops.txt | 28 (14 paradas y 14 estaciones padre) |
| feed_info.txt | 1 |
| transfers.txt | 0 |

El extracto pesa **8.347 bytes**, el **0,15 %** del ZIP nacional. SHA-256: `8289a8a77d47e8a3712a4abf571fd929b465d2f4fc7064fd4d0ace85f2e41519`. El original solo usa `calendar_dates.txt`: no se fabrica un calendario semanal. Su validez efectiva es **25/11/2026–30/04/2027**; los 63 viajes son variantes de calendario de seis números comerciales, con **626 trenes-día** y ninguno duplicado por número y fecha. Las 614 filas de calendario se comparten entre algunos viajes: no son un recuento de trenes-día. El 26 y el 27 de noviembre circulan **9706, 9708, 9713 y 9715**, dos por sentido.

## Lectura, paradas y límite

Se reutilizan las opciones de `feeds`: `product: "TGV"`, `stop_id_prefix: "StopPoint:OCETGV INOUI-"`, `names_stops: false` y estos alias explícitos, contrastados con nombres y coordenadas del original y los nodos existentes. No se aplica una regla de recorte del dígito de control a todos los códigos.

| Código después del prefijo | Código de Oniel | Estación |
|---|---|---|
| 71718010 | 71801 | Barcelona-Sants |
| 71793000 | 79300 | Girona |
| 71043075 | 04307 | Figueres-Vilafant |
| 87784009 | 87374 | Perpignan |
| 87781104 | 87088 | Narbonne |
| 87773002 | 87173 | Montpellier Saint-Roch |
| 87775007 | 87302 | Nimes / Nîmes Centre |
| 87763029 | 87810 | Valence TGV |

`train_number_field: "trip_headsign"` declara dónde publica SNCF el número comercial. Los otros feeds conservan `trip_short_name`: no se interpreta un destino cualquiera como número de tren. Los nombres de las estaciones españolas siguen siendo los que ya usa Oniel.

Los cinco destinos franceses compartidos usan los códigos ya cargados de Renfe: nombres y coordenadas los identifican a menos de 150 m. Así Perpignan y Narbonne salen una sola vez, sumando los trenes de ambos operadores. Montpellier Sud de France y Nîmes Pont du Gard son estaciones distintas de Saint-Roch y Nîmes Centre y conservan códigos propios. Los trenes dejan la 050 en Llers. El camino de Perpiñán, la única parada francesa contigua a Figueres-Vilafant, se mide por la sección internacional hasta el límite estatal. Los TGV recorren los siete tramos de la 050 desde Barcelona y los dos de la I001 hasta la frontera. No se asignan a la convencional de Portbou. No se solapan con los AVE internacionales de Renfe.

Se conservan `pickup_type` y `drop_off_type`: en las tres estaciones españolas el TGV hacia Francia permite subir pero no bajar; el de regreso permite bajar pero no subir. Cuenta como tren que pasa y para, pero no se ofrece como conexión comercial Barcelona–Girona–Figueres. La estimación del último tramo usa el mismo límite y criterio que los internacionales de Renfe.

## Instantánea y coste medidos

Con `main` integrado (`e85d663`, incluida #303), la importación final con exportación del 26/11 tardó **310,048 s**, con un máximo de **202.360 KiB de memoria residente** en Codex Cloud, con PostgreSQL local y otras pruebas concurrentes. La llamada real a `import_gtfs` del extracto SNCF tardó **1,336 s** para 63 viajes; las tres de Renfe, 28,669, 39,896 y 28,613 s; Ouigo, 0,603 s; Iryo, 5,552 s. Son medidas de este entorno, no una predicción del plan de Render. En producción solo entra el extracto de 8.347 bytes, sin descarga ni filtrado nacional.

La referencia pasa del 20/11 al **11/12/2026**, el laborable con más servicios en la nueva intersección de vigencias (25/11–12/12, descartando el primer día parcial). La red pasa de 1.446 a **1.452 servicios**, sin cambiar sus 311 estaciones ni sus líneas. En Barcelona–Figueres hay **47 trenes** hasta Figueres (43 Renfe + 4 SNCF) y **8** hasta el límite (4 + 4). Los cuatro TGV aparecen una sola vez en las tres estaciones. Los cambios de otras líneas proceden del nuevo día de referencia: terminan los cuatro Intercity desviados por Manzanares el 22/11 y cambian algunos servicios de Levante; no se han modificado esos feeds.

Las pruebas fijan el extracto a su fichero de descarga, comprueban 626 pares únicos de número y día, ambas direcciones, sus restricciones, todas las referencias conservadas, la extracción determinista, los siete tramos y la repetición de la importación. Las pruebas del visor comprueban SNCF/TGV, cuatro trenes sin duplicados, París como destino externo y licencia ODbL en cobertura, tanto en escritorio como en móvil.

## Renovación manual reproducible

El recordatorio semanal `oniel-data refresh expiring` ya incluye todas las fuentes salvo la de Renfe, que se refresca automáticamente. Por ello avisará de SNCF cuando queden 21 días o menos; no se amplía la automatización en esta entrega. #282 sigue abierta para el relevo de Ouigo, cuya cobertura termina el 12/12/2026: incorporar SNCF no alarga esa cobertura.

1. Revisar `AGENTS.md`, la skill `refresco-gtfs`, las PR de datos y el catálogo oficial. Comprobar licencia y URL GTFS actuales. No iniciar otra actualización de datos si hay una en curso.
2. Descargar el original fuera del repositorio y registrar la fecha real y su huella. Desde `backend/`, este ejemplo obtiene el fichero publicado; cambiar la URL si el catálogo oficial la ha sustituido:

```bash
uv run python - <<'PY'
import datetime as dt
import hashlib
import json
import urllib.request
from pathlib import Path

url = 'https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip'
with urllib.request.urlopen(url, timeout=60) as response:
    content = response.read()
    provenance = {
        'url': url,
        'downloaded_at': dt.datetime.now(dt.timezone.utc).isoformat(),
        'sha256': hashlib.sha256(content).hexdigest(),
        'size_bytes': len(content),
        'last_modified': response.headers.get('Last-Modified'),
        'etag': response.headers.get('ETag'),
    }
Path('/tmp/sncf-original.zip').write_bytes(content)
Path('/tmp/sncf-procedencia.json').write_text(json.dumps(provenance, indent=2))
PY
uv run python -m oniel.gtfs.sncf_extract \
  --original /tmp/sncf-original.zip \
  --provenance /tmp/sncf-procedencia.json \
  --portbou --output data/raw/sncf/gtfs_sncf_espagne_AAAA-MM-DD.zip
```

Sustituir `AAAA-MM-DD` por la fecha real. Si el catálogo ofrece un archivo histórico para esa versión, comprobar su SHA-256 y añadir su URL como `archive_url` al JSON de procedencia antes de extraer. Para reproducir la entrega del 26/11, descargar su URL histórica, verificar la huella indicada y usar como procedencia el objeto `original` del manifiesto conservado: el extracto debe tener exactamente la huella de arriba.

3. Comprobar las tablas y calendarios reales, no copiar los recuentos de esta entrega. Revisar nuevos códigos, destinos, restricciones y la ausencia de duplicados por número y día. Comparar los servicios con los otros feeds. Conservar el ZIP y el manifiesto juntos, sin modificar después sus filas. Si cambia la ruta o el formato, revisar el extractor y sus pruebas antes de declararlo.
4. Añadir la descarga al final de `feeds`, copiando las opciones de lectura anteriores; mantener el histórico. Actualizar `file`, fecha, cobertura y notas de `sncf-horarios-abiertos`, sus asignaciones si procede y la documentación. El código de importación no descarga ni extrae nada.
5. Pasar las comprobaciones rápidas, `pytest` con PostgreSQL y `oniel-data validate`. Con `main` integrado, ejecutar una sola vez `oniel-data import all`, medir el coste, revisar el nuevo día de referencia y sus recuentos, y pasar las pruebas del visor afectadas. La prueba del fichero de esta entrega queda fijada a su nombre, como las de Renfe y Ouigo.
6. Publicar mediante PR, esperar el CI y la fusión; verificar commit, importación y ausencia de errores con `oniel-data obs estado --verificar --commit <SHA> --esperar 15`, y las fichas/API en producción según `AGENTS.md`.
