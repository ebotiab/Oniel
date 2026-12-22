# Espacio para actualizar los horarios

El 22 de diciembre de 2026 la [PR #758](https://github.com/ebotiab/Oniel/pull/758) pasó el CI. El arranque del servidor se detuvo a las 23:20 de Madrid al ejecutar la 0025. La base seguía en la 0024. El [primer ensayo](../arranque-756) disponía de espacio para crear el nuevo índice junto al anterior. En el despliegue no cupieron los dos.

## Ensayo de [#759](https://github.com/ebotiab/Oniel/issues/759) en una base aislada

El 22 de diciembre, a las 23:27 de Madrid, se simuló la falta de espacio en PostgreSQL 17 al intentar la 0025 sobre el esquema 0024. El índice por número de tren era auxiliar. Se comprobó que la consulta por número seguía disponible mientras faltaba ese índice. Se ensayó la reanudación después de una interrupción en cada sustitución. La segunda preparación no tenía cambios pendientes.

Para medir el efecto de los índices con páginas parcialmente ocupadas, en esta copia se reconstruyeron antes del ensayo los árboles de paradas y fechas con factor de llenado 32 y el de pasos con factor 31. Se restableció el valor por defecto antes de la preparación. El cambio liberó **16.719.872 bytes** en el conjunto de los cuatro índices del ensayo. La cifra depende de la distribución de páginas en cada base. Queda fuera de esta medida el espacio de las tablas.

| Paso | Operación | Tiempo en la base de ensayo |
|---|---|---:|
| 0025 | Sustituir el índice por número comercial | 49 ms |
| 0026 | Usar un índice por bloques durante el cambio de paradas | 106 ms |
| 0027 | Restaurar el árbol por parada | 514 ms |
| 0028 | Reconstruir la consulta por fecha y edición | 832 ms |
| 0029 | Reconstruir la consulta por tramo | 3.505 ms |

Se conservaron las 17 ediciones, 35.420 servicios, 424.410 fechas, 329.556 paradas, 681.629 primeros pasos, 3.571 pasos posteriores y 1.119 registros de importación. Los 9.133 registros de [la consulta de horarios](../../horarios_cargados.sql) coincidieron byte por byte antes y después. [Huella del resultado sin comprimir](entrada.sha256).

## Repetición

- Ejecutar `python verificar.py` en este directorio para comprobar las [mediciones](medidas.json). Los tiempos recogen cada migración y el registro de su versión, antes de confirmar la transacción.
- En la [rama del ensayo](https://github.com/ebotiab/Oniel/tree/a83e2f6f198e2c943ebb1e53b158788726a3689a), desde `backend`, ejecutar `uv run pytest tests/test_preparar_esquema.py` con una base de pruebas aislada. El fallo de capacidad se inyecta en la prueba sobre tablas temporales. Las sustituciones se ejecutan en PostgreSQL.
- Para un ensayo de actualización en otra copia aislada, partir de la 0024. Ejecutar [comprobar.sql](comprobar.sql) y la consulta de horarios antes y después de `uv run oniel-data db migrate --before-import`. Comparar las dos exportaciones mediante `cmp`. La actualización normal solo necesita liberar primero el índice auxiliar si falla el intento de mantener los dos índices.
