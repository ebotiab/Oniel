# Preparación de los billetes regionales antes de cargar la red

El despliegue de la [PR #746](https://github.com/ebotiab/Oniel/pull/746) ([3fd6e2f](https://github.com/ebotiab/Oniel/commit/3fd6e2fbdbc9fbeb4d193ad84064ec31ccb1e0da)) falló el 22 de diciembre de 2026 a las 17:20 de Madrid. La comprobación de Logfire devolvió 1. Se agotó el almacenamiento al guardar el control de los horarios. La transacción se revirtió y la [versión anterior](../4dbc412/) siguió en servicio. El [seguimiento del arranque](https://github.com/ebotiab/Oniel/issues/747) es independiente de la [comprobación de las plazas regionales](../billetes-699/).

## Reproducción en una base local desechable

1. Cargar [4dbc412](https://github.com/ebotiab/Oniel/commit/4dbc4125edee06beb6a2f7b12a75858f6e7c8a0f) hasta la migración 0023 con las 17 ediciones de horarios. Desde `backend`, con la conexión local de pruebas configurada, ejecutar `uv run oniel-data import all --if-changed --no-snapshot`. Guardar la salida de [horarios_cargados.sql](../../horarios_cargados.sql) con `psql -XAtq -v ON_ERROR_STOP=1` y la marca de la última importación.
2. En la copia con el cambio de arranque, ejecutar dos veces `uv run oniel-data db migrate --before-import`. Solo en la primera debe aplicarse 0024. Consultar [el control del esquema](comprobar.sql) y [los billetes](../billetes-699/comprobar.sql) con `psql -XAtq -v ON_ERROR_STOP=1 -f` y la ruta de cada fichero. Comparar horarios, historial y marca de importación con el paso anterior.
3. Probar con el servidor de la versión anterior conectado a la base preparada. Desde `inventario`, ejecutar `python registro/arranque-746/comprobar.py http://127.0.0.1:8000` con el puerto del servidor local. Contrastar las 12 secciones que remiten al comparador entre estaciones con [el control de los 37 días](../billetes-699/control-699.tsv). Probar con el servidor de la nueva versión después de la carga completa.
4. Identificar la nueva versión con su propio SHA en `RENDER_GIT_COMMIT` y repetir la orden de carga dos veces. La primera debe volver a comprobar las ediciones sin aplicar migraciones. La segunda debe reconocer la misma versión y omitir la carga. Repetir ambas consultas de control.
5. Con la base de pruebas aislada, ejecutar `uv run pytest -q tests/test_preparar_esquema.py`. Se comprueban la reversión en caso de error, la compatibilidad con los datos anteriores y la repetición del comando.

## Ensayo del 22 de diciembre

En una primera medición de la migración con reversión, el índice anterior ocupaba 73.728 bytes y el nuevo 81.920. La tabla no creció. El bloqueo exclusivo de las fechas duraba hasta el final de la transacción. Las cifras de almacenamiento varían según la historia de cada base.

En la reproducción de 4dbc412 había 424.394 fechas y 505 vinculaciones regionales. El primer arranque preparó 0024 en 2,13 s, incluido el arranque del comando. La tabla conservó 37.797.888 bytes. El conjunto de la tabla y sus índices pasó de 76.390.400 a 76.398.592 bytes. Ninguna oferta cambió de orden. No quedó ningún bloqueo exclusivo durante la consulta con la API anterior. Se conservaron la huella de importación, la versión, el historial y las 9.125 filas del extracto de servicios. El control de las ofertas dio 505 referencias y siete contadores a cero.

Las dos bases de ensayo identificaban la misma edición de SNCF del 16 de diciembre con y sin el sufijo de ocho caracteres de su SHA. Tras comprobar el SHA completo y normalizar únicamente el identificador de esa edición, los extractos coincidieron byte por byte. Dentro de la misma base se compararon las filas originales sin normalización.

La preparación se limita al paso exacto de 0023 a 0024. El cambio de esquema se confirma antes de cargar los horarios. La importación de datos, el registro de los controles y la actualización de la versión mantienen una sola transacción. Si esa carga falla, la aplicación anterior puede consultar el esquema preparado. El ahorro durante la carga equivale al espacio que ya no ocupa el índice anterior. El ensayo no garantiza capacidad para incorporar ediciones nuevas.

## Segunda carga y comprobación con las dos API

La nueva carga comprobó las 17 ediciones en 9 min 15 s. Registró un único control nuevo. Se conservaron los 534.148.787 bytes de la base al final de la carga y al reintentarla con la misma versión. La segunda ejecución omitió la importación. Los 9.125 registros del extracto de servicios y los 505 vínculos de tarifas regionales permanecieron iguales.

Los [recuentos por tramo y día](recuentos.tsv) se contrastaron con el ensayo de [billetes regionales](../billetes-699/), la API anterior sobre el esquema preparado y la API nueva tras la carga. Los tres resultados fueron iguales. Hay 1.406 recuentos en 38 tramos y 37 fechas. Los 43.140 pasos suman trenes por tramo y día. Un mismo tren puede cruzar varios tramos. En 26 secciones se compararon también 962 listas de trenes y sus intervalos. Se repitieron nueve simulaciones de cierre y doce rutas.

El [programa de contraste](comprobar.py) exige la fecha correcta, la existencia de cada tramo y el recuento individual de cada combinación. El resultado corresponde a la preparación del esquema. La [asignación de billetes de Salamanca a Miranda](https://github.com/ebotiab/Oniel/issues/698) cambia esos recuentos y tiene su propio control.
