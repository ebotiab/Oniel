# Cuatro despliegues para los pasos por Villallana y Olloniego

El [trabajo de Asturias](https://github.com/ebotiab/Oniel/issues/682#issuecomment-7891154590) se cuenta una vez. Su turno abarca los cuatro despliegues. Todas las horas son del 21 de diciembre de 2026 en Madrid.

| Paso | Hora | Resultado |
|---|---|---|
| [PR #709](https://github.com/ebotiab/Oniel/pull/709) en `codex/682-villallana-padrun-asturias` | 02:00:27 | [Pruebas superadas](https://github.com/ebotiab/Oniel/actions/runs/50704558755) |
| [Fusión b73a24e](https://github.com/ebotiab/Oniel/commit/b73a24e16a4a427de561354b106b0e405a66b616) | 02:11:53 | El visor recibió los nueve ficheros estáticos. La API siguió en la versión anterior. |
| Primer despliegue del servidor | 02:15:51 | El proceso superó el límite de 512 MiB. La comprobación de Logfire terminó con código 2. Ninguna de las siete fuentes nuevas quedó cargada. |
| [PR #714](https://github.com/ebotiab/Oniel/pull/714) en `codex/711-memoria-importacion` | 02:57:19 | [Pruebas superadas](https://github.com/ebotiab/Oniel/actions/runs/50710882525) |
| [Fusión 2d372ca](https://github.com/ebotiab/Oniel/commit/2d372ca16c174258329e904814803925f6046598) | 03:10:50 | La segunda carga superó la fase que había agotado la memoria. |
| Segundo despliegue del servidor | 03:20:59 | Se agotó el almacenamiento al guardar una fila de historial. La comprobación de Logfire devolvió 1. Se revirtió la operación. |
| [PR #718](https://github.com/ebotiab/Oniel/pull/718) en `codex/716-historial-comprobaciones` | 04:06:39 | [Pruebas superadas](https://github.com/ebotiab/Oniel/actions/runs/50718826883) |
| [Fusión 003a7e2](https://github.com/ebotiab/Oniel/commit/003a7e25e530cde539a7de16278da3232682a0e4) | 04:20:19 | Registro conjunto de las comprobaciones sin cambios |
| Tercer despliegue del servidor | 04:31:07 | La carga pasó el historial y agotó el almacenamiento al guardar los pasos. El verificador devolvió 1. |
| [PR #721](https://github.com/ebotiab/Oniel/pull/721) en `codex/720-cabeceras-calendario` | 05:33:15 | [Pruebas superadas](https://github.com/ebotiab/Oniel/actions/runs/50728898704) |
| [Fusión 69c05a7](https://github.com/ebotiab/Oniel/commit/69c05a7a3b54a94b85a727b6a42981e338ed9b4b) | 05:42:13 | Se activó a las 05:53:09. [Logfire](../entregas.tsv) devolvió código 0 a las 05:53:48 para esta versión. Los recuentos, listados y cierres se comprobaron sobre el servidor público. |

## Cabeceras de los trenes

En la prueba de las 17 ediciones se conservaron físicamente 93 pasos y 19 paradas al actualizar dos cabeceras. Las tres variantes fechadas añaden 130 pasos. La base aislada creció 65.536 bytes. La [corrección](https://github.com/ebotiab/Oniel/issues/720#issuecomment-7900678829) conserva las paradas y pasos idénticos de los trenes que cambiaron el primer día de su calendario, con la misma identidad y una referencia a la ejecución nueva. Se comprobaron las altas, las bajas y la reversión de claves repetidas.

## Registro de los horarios

En la recarga aislada de 17 ediciones sin cambios, el historial ocupó 388 bytes en una fila. Las 17 anteriores ocupaban 2.843 bytes en total. Se recuperaron las estadísticas de las 17 ediciones y la base mantuvo el mismo tamaño. En producción quedaron 16 referencias verificadas y una importación con registro propio para 17 ediciones distintas. La comprobación de las referencias no encontró errores. La [comprobación por lote](https://github.com/ebotiab/Oniel/issues/716#issuecomment-7899567056) conserva las estadísticas previas y escribe un registro propio para las filas añadidas, cambiadas o retiradas. Las cifras de tamaño solo corresponden a las filas de la prueba, sin contar los índices ni las páginas libres.

## Memoria en Cloud

En la recarga aislada de las 17 ediciones el pico de memoria residente ha pasado de 454,6 a 354,1 MiB. Antes de leer los horarios quedan 123,5 MiB en memoria, frente a 208,3 MiB. Coinciden los 9.117 registros de horarios y la instantánea completa de #709. La [corrección](https://github.com/ebotiab/Oniel/issues/711#issuecomment-7898497149) libera las geometrías originales de Adif al acabar de construir la red. La transacción sigue abarcando la red y los horarios.

| Versión | Antes de los horarios (KiB) | Máximo residente (KiB) | Duración (s) |
|---|---:|---:|---:|
| #709 | 213276 | 465484 | 161,3 |
| #711 | 126492 | 362616 | 251,4 |

Los máximos corresponden al proceso de importación en Linux, sobre la misma base de pruebas y con las mismas entradas y versión de Python. La carga simultánea de la máquina varió. Estas dos observaciones no permiten estimar una mejora de tiempo ni el margen de memoria del servidor público.
