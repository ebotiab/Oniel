# Preparación de la importación de Galicia

El [despliegue de #756](https://github.com/ebotiab/Oniel/pull/756) dejó el mapa con los nuevos recuentos y la API anterior. El 22 de diciembre de 2026 a las 22:13 de Madrid, al consultar el día 21, [la instantánea del Eje Atlántico](https://oniel.vercel.app/data/lines/eje-atlantico.json) tenía 57 trenes en A Coruña–Uxes y [la API](https://oniel-api-5e63.onrender.com/api/lines/eje-atlantico?date=2026-12-21) devolvía 67. Los enlaces son dinámicos. El arranque falló por falta de espacio en la carga de las fechas.

El [cambio de #757](https://github.com/ebotiab/Oniel/issues/757) sustituye el índice secundario por número de tren por uno BRIN con filtro de Bloom. Se vuelve a comprobar la igualdad sobre las filas candidatas. Se conservan el índice de fechas y las claves de los servicios y los billetes. No se modifica la cuota.

## Ensayo de actualización en PostgreSQL 17

Se usó una base aislada con las 17 ediciones de la entrega anterior. El proceso empezó a las 22:24 del día 22. La carga con `be4f40ab4b5f6ed09d88060b7340b0ce863064eb` y la repetición terminaron a las 22:39. Las consultas a la API local se cotejaron a las 22:42.

| Momento | Tamaño de la base en bytes |
|---|---:|
| Antes de cambiar el índice | 536.901.299 |
| Tras la preparación | 536.655.539 |
| Tras cargar los datos en la base de pruebas | 536.745.651 |
| Al repetir el arranque | 536.745.651 |

El índice pasó de 311.296 a 40.960 bytes en la base del ensayo. La cifra depende de la historia de la base. En producción, el anterior ocupaba 688.128 bytes antes del cambio. La preparación conservó las 424.410 fechas, los 35.420 servicios y los 34 resultados del número 04475. Al repetirla no aplicó migraciones. Se verificaron también el estado de importación, la versión y los registros de carga antes y después de preparar el esquema.

La carga de Galicia añadió 331 asociaciones de billetes con el tren que los transporta, de 653 a 984, sin añadir fechas. En las 74 circulaciones que ya tenían dos billetes regionales sucesivos se mantienen 2.516 pasos. No se detectaron enlaces indirectos, solapamientos, tramos ajenos ni repetidos en el [control de billetes](../billetes-699/comprobar.sql). Se cotejaron 9.133 registros mediante [la consulta de horarios](../../horarios_cargados.sql). En 20 de ellos el identificador de la edición de SNCF del 16 de diciembre llevaba el sufijo de su huella en la base de pruebas. Para comparar, se normalizó solo ese sufijo tras exigir la misma huella completa. Las demás columnas coinciden en cada registro con la referencia de la entrega correspondiente. El segundo arranque omitió la importación.

## Reproducción

En una base de pruebas propia ya cargada con la red anterior a #756, ejecutar [comprobar.sql](comprobar.sql) antes y después de cada fase. En `backend/`, con la configuración de pruebas y el identificador de la versión nueva, ejecutar dos veces cada comando.

```sh
uv run oniel-data db migrate --before-import
uv run oniel-data db migrate --before-import
uv run oniel-data import all --if-changed --no-snapshot
uv run oniel-data import all --if-changed --no-snapshot
```

Con el día 21 de diciembre, la API de la versión anterior daba 67 pasos. La nueva da 57. Coinciden con el ensayo de #756 los 2.793 recuentos por tramo y día, los 34.788 pasos, las 1.558 consultas de servicios, los 12 cierres simulados y las 10 rutas. Se mantienen los 2.536 casos de plaza regional identificados en el contraste. Este ensayo no acredita un despliegue. El estado de producción se publica en [#344](https://github.com/ebotiab/Oniel/issues/344).
