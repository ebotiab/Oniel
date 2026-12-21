# Cuatro despliegues para la inversión de Miranda de Ebro

La entrega de [#681](https://github.com/ebotiab/Oniel/issues/681#issuecomment-7890669853) se cuenta una sola vez. Su turno de datos incluye los intentos fallidos y la recuperación. En la tabla se indican las horas de Madrid del 20 y el 21 de diciembre de 2026.

| Paso | Hora | Resultado |
|---|---|---|
| [PR #692](https://github.com/ebotiab/Oniel/pull/692) en `codex/681-inversion-miranda` | 21:28:29 | [CI superado](https://github.com/ebotiab/Oniel/actions/runs/50675969744) |
| [Fusión 3998f5d](https://github.com/ebotiab/Oniel/commit/3998f5da9dfd88295cfd2472e95bb85d5178c343) | 21:39:25 | Recarga interrumpida por el límite de almacenamiento a las 21:50:47 |
| Comprobación estricta de 3998f5d | 21:51:06 | Código 1. Siguió activa la versión de #689 |
| [Recuperación #694](https://github.com/ebotiab/Oniel/issues/694#issuecomment-7894761518) | 21:58:36 | Recálculo completo y escritura de las diferencias |
| [PR #697](https://github.com/ebotiab/Oniel/pull/697) en `codex/694-recarga-parcial-postgresql` | 23:10:10 | [CI superado](https://github.com/ebotiab/Oniel/actions/runs/50686696828) |
| [Fusión a49a806](https://github.com/ebotiab/Oniel/commit/a49a806352d3585e54b1829d24c68cf87a10de17) | 23:23:57 | Límite de almacenamiento al crear la primera tabla temporal. Falló el despliegue a las 23:27:43 |
| Comprobación estricta de a49a806 | 23:28:14 | Código 1. Siguió activa la API de #689 |
| [Recuperación #700](https://github.com/ebotiab/Oniel/issues/700#issuecomment-7895845967) | 23:30:42 | Comparación por columnas sin crear tablas |
| [PR #701](https://github.com/ebotiab/Oniel/pull/701) en `codex/700-recarga-sin-tablas-temporales` | 21 dic. 00:18 | [CI superado](https://github.com/ebotiab/Oniel/actions/runs/50693753677) |
| [Fusión 986fb26](https://github.com/ebotiab/Oniel/commit/986fb264260bba51cbea053273b0fdecb87e916e) | 21 dic. 00:29:07 | La importación alcanzó el límite al registrar las estadísticas |
| Comprobación estricta de 986fb26 | 21 dic. 00:33 | Código 1. Siguió activa la API de #689 |
| [Recuperación #703](https://github.com/ebotiab/Oniel/issues/703#issuecomment-7896813054) | 21 dic. 00:35:46 | Reutilizar estadísticas idénticas y reconstruir cada ejecución |

La [PR #705](https://github.com/ebotiab/Oniel/pull/705) de `codex/703-historial-de-importaciones` incorpora la inversión de #692. En PostgreSQL 17 se repitió la carga de #689, se aplicó el cambio y se compararon los ficheros de la instantánea y los 9.114 registros de horario con #692. Se reconstruyeron las 34 entradas sin diferencias. Las estadísticas de las 17 recargas pasaron de 88.987 a 493 bytes. El tamaño de la base local aumentó en 16.384 bytes. Esta medida corresponde al ensayo. No se compactó la base de producción.

En la [primera ejecución de CI](https://github.com/ebotiab/Oniel/actions/runs/50699105320/attempts/1) quedaron 147 de 148 pruebas móviles superadas al agotarse el tiempo del grupo. La [repetición](https://github.com/ebotiab/Oniel/actions/runs/50699105320/attempts/2) completó las 148. Ambos intentos ocuparon 18 min 42 s entre el inicio y la última comprobación obligatoria. Se ha preparado [#707](https://github.com/ebotiab/Oniel/pull/707) para repartir la carga conservando los mismos límites.

Render marcó la versión como activa a la 01:40:31. La comprobación de Logfire devolvió código 0 a la 01:40:54. Una comprobación independiente de solo lectura recuperó 17 registros de importación correctos para 17 ediciones. Todos enlazan con un registro completo anterior del mismo origen y versión. No hay referencias rotas ni encadenadas. Dieciséis solo guardan la referencia y el restante incluye diferencias.

La [verificación de la entrega](../entregas.tsv) corresponde al [commit 1fcdd79](https://github.com/ebotiab/Oniel/commit/1fcdd79bbdc9d6d295dc65d284a6c5abb075f51b) y conserva por separado los resultados fallidos de 3998f5d, a49a806 y 986fb26.
