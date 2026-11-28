# Línea convencional Pamplona–Altsasu

Este plan prepara la conexión que falta entre Castejón–Pamplona y Vitoria–Irún. Comprende la línea convencional en servicio desde Pamplona/Iruña hasta Altsasu y el brazo que permite continuar hacia Vitoria. La referencia es `main` en `c7ebca42`. La carga y el turno de datos quedan pendientes. [Hoja de ruta][ruta] · [Castejón–Pamplona][pamplona] · [Vitoria–Irún][vitoria].

## Cómo enlazar la red

| Punto | Evidencia y tratamiento para la futura carga |
| --- | --- |
| Pamplona/Iruña | Reutilizar `pamplona` (80100), cabecera de Castejón–Pamplona. El catálogo de Adif sitúa la estación en el PK 181,0 de la 710. Conservar su ficha y proyectar su posición sobre el eje al medir la prolongación. |
| Corredor común | Seguir la 710 por Uharte-Arakil (80005), Etxarri-Aranatz (80003) y Altsasu-Pueblo (80001). Las tres dependencias figuran en Adif y tienen paradas programadas en los GTFS revisados. Altsasu-Pueblo y la estación de Altsasu son instalaciones distintas y tendrán fichas distintas. |
| Acceso a Altsasu y salida hacia Irún | Reutilizar `altsasu` (11300), estación definida en Vitoria–Irún. La 710 llega a su entorno y el extracto OSM muestra uniones con vías de la 100 en los nodos 254354340 y 1189448456. Comprobar en el grafo el corte de la geometría empleada por el atlas y la continuidad hacia San Sebastián, con una sola ficha de estación. |
| Acceso hacia Vitoria | Reutilizar `bif-altsasu`, el desvío de la 100 en el nodo OSM 254353875. La vía OSM 647901065 toca ese nodo. El extracto también etiqueta el ramal 712 desde 254353900. Adif registra la 712 como tramo 017120010, de 1.940 m, con B8000 en un extremo y código 0 en el otro. B8000 figura como «BIF. KM.231,5» y también es extremo del tramo 017100010 de la 710. Resolver la correspondencia entre extremos de catálogo, agujas y ejes del atlas antes de fijar el corte del brazo. |

La capa de tramos de Adif consultada el 28/11/2026 da 42.043, 8.416 y 1.446 m para la secuencia Pamplona–Etxarri–entorno de B8000–Altsasu. Los 51,905 km resultantes son una referencia de catálogo. Para la futura carga, medir sobre el eje elegido entre nodos, identificar dónde se separan ambos brazos y sumar una sola vez toda arista común. [Tramos 710 y 712][tramos] · [Dependencias][dependencias] · [Original OSM de la 710][osm710] · [Original OSM del nudo][nudo].

Los dos trazos representan destinos distintos del mismo corredor. `conv-pamplona-altsasu`, declarada en Castejón–Pamplona y visible también desde Altsasu, llega a la estación. `conv-bif-altsasu-pamplona`, declarada en Vitoria–Irún y visible también desde Pamplona, representa el acceso desde Vitoria que evita llegar a la estación. Ambos tienen estado `no_cargada`. El comparador carece de un camino por ellos. Retirar ambos croquis cuando el recorrido común y sus dos salidas sean navegables. Conservar el acceso a Hendaya fuera del alcance. [Especificación de Pamplona][pamplona] · [Especificación de Altsasu][vitoria] · [Construcción de Vitoria–Irún][construccion].

## Casos de viajeros

Se leyeron las ediciones de Renfe del 8, 12 y 17 de noviembre de 2026. Se cruzaron `trips.txt`, `stop_times.txt` y `stops.txt` por identificador y orden de parada, aplicando `calendar.txt` y las altas y bajas de `calendar_dates.txt` para los viernes 20/11 y 11/12. Los pasos de control de la tabla coinciden en las tres ediciones para ambos días. Las horas son locales y programadas. [Edición del 8][gtfs08] · [Edición del 12][gtfs12] · [Edición del 17][gtfs17] · [Catálogo de Renfe][renfe].

| Números y sentido | Paradas programadas de control | Qué comprobar en la futura carga |
| --- | --- | --- |
| 00530 Barcelona → San Sebastián y 00533 en sentido contrario | 00530 sale de Pamplona 18:46, para en Altsasu 19:23–19:25 y llega a San Sebastián 21:01. 00533 sale de San Sebastián 06:53, para en Altsasu 08:20–08:21 y llega a Pamplona 08:58. | Asignarlos por la estación 11300 y por el brazo hacia San Sebastián. La ficha de Altsasu conserva sus paradas publicadas, y los números quedan fuera del brazo exclusivo hacia Vitoria. |
| 18021 Zaragoza → Miranda y 18029 en sentido contrario | 18021 sale de Pamplona 15:26, para en Uharte-Arakil 15:54, Etxarri-Aranatz 16:03 y Altsasu-Pueblo 16:10. Llega a Vitoria 16:43. 18029 sale de Vitoria 15:22, para en Altsasu-Pueblo 15:53, Etxarri-Aranatz 15:59 y Uharte-Arakil 16:11 y llega a Pamplona 16:38. | Comprobar las tres fichas intermedias y la asignación por el brazo sur en ambos sentidos, sin parada comercial en 11300. |
| 00622 Barcelona → Vigo y 00621 en sentido contrario | 00622 sale de Pamplona 13:08 y llega a Vitoria 14:01. 00621 sale de Vitoria 16:23 y llega a Pamplona 17:21. Las paradas son consecutivas. | Comprobar que la selección admite trenes sin parada intermedia y que el comparador los lleva por el ramal hacia Vitoria. Revisar las variantes con el mismo número y las ofertas 37622/37721, que comparten horas en el corredor, antes de deducir circulaciones físicas o sumar pasos. |

Los horarios acreditan el orden de las paradas, las horas y la oferta de cada edición. La cartografía apoya la asignación por cada brazo. Quedan pendientes la confirmación de la vía de andén y los pasos por agujas de cada tren, la identificación de ofertas que comparten circulación, y la revisión de obras y sustituciones por carretera cuando se cargue la línea. Una hora interpolada en una bifurcación se mostrará como estimación. [Datos y horarios de Oniel][datos].

## Comprobaciones de la futura carga

1. Contrastar los cortes de geometría, los atributos y las licencias con los originales. Registrar fuentes, fecha y ámbito antes de incorporar datos. Comprobar las tres fichas nuevas, las dos cabeceras reutilizadas y la continuidad de cada brazo en el mapa y el esquema.
2. Probar los casos de la tabla en ambos sentidos, incluidas cabeceras completas hacia Zaragoza, Miranda y San Sebastián. Usar como control un tren Madrid–Irún que siga por Vitoria y Altsasu sin pasar por Pamplona. Conservar sus paradas y excluirlo de los tramos propios de la 710 y del brazo sur.
3. Comparar Pamplona↔Altsasu, Pamplona↔Vitoria y Pamplona↔San Sebastián en la API y la instantánea, con y sin cierres del corredor común o de cada brazo. El cierre de un brazo debe distinguir el servicio afectado del que utiliza el otro. Conciliar los pasos por tramo y el total de red sin duplicar el corredor común. Ejecutar las validaciones de línea y red y las pruebas pertinentes del visor. [Procedimiento de carga][procedimiento] · [Simulación y comparador][simulacion].

[ruta]: ../hoja-de-ruta.md#ampliar-la-red
[pamplona]: ../../backend/data/curated/castejon-pamplona.json
[vitoria]: ../../backend/data/curated/vitoria-irun.json
[construccion]: ../datos.md#cómo-se-construyó-la-línea-vitoriaaltsasusan-sebastiánirún
[datos]: ../datos.md
[procedimiento]: ../datos.md#añadir-otra-línea
[simulacion]: ../simulacion.md
[osm710]: ../../backend/data/raw/osm/relation_9392199_linea_710_castejon_alsasua_2026-11-20.json
[nudo]: ../../backend/data/raw/osm/nudo_altsasu_2026-11-26.json
[gtfs08]: ../../backend/data/raw/renfe/google_transit_av_ld_md_2026-11-08.zip
[gtfs12]: ../../backend/data/raw/renfe/google_transit_av_ld_md_2026-11-12.zip
[gtfs17]: ../../backend/data/raw/renfe/google_transit_av_ld_md_2026-11-17.zip
[renfe]: https://data.renfe.com/dataset/horarios-de-alta-velocidad-larga-distancia-y-media-distancia
[tramos]: https://services7.arcgis.com/XTupIrLX53AjaJqO/arcgis/rest/services/Tramos_en_servicio_Adif_p%C3%BAblico/FeatureServer/0/query?where=CODTRAMO+IN+%28%27017100010%27%2C%27017100020%27%2C%27017100030%27%2C%27017120010%27%29&outFields=CODTRAMO%2CDEPORIGEN%2CDEPDESTINO%2CPKI%2CPKD%2CLONGITUD&returnGeometry=false&f=pjson
[dependencias]: https://services7.arcgis.com/XTupIrLX53AjaJqO/arcgis/rest/services/Dependencias_Adif_p%C3%BAblico/FeatureServer/0/query?where=COD_DEPEND+IN+%28%27B8000%27%2C%2780003%27%2C%2780001%27%2C%2780005%27%2C%2780100%27%2C%2711300%27%29&outFields=NOMBRE%2CCOD_DEPEND%2CCOD_ESTADO&returnGeometry=false&f=pjson
