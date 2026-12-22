# Qué queda por contrastar en los ejes delimitados

El control de [07d74b7](../07d74b7.json) del 22 de diciembre de 2026 deja **38,702 km de referencia en estudio** en quince intervalos. Hay 30,887 km sin correspondencia y 7,815 km con coincidencia geométrica que no cumplen todos los criterios de verificación. La medida procede del conjunto provisional de 13.400,465 km. **El inventario nacional sigue abierto.** Pueden aparecer recorridos fuera de esos ejes. Una coincidencia en el mapa no acredita que un tren del alcance use ese tramo.

| Referencia | Metros únicos sin verificar | Qué falta contrastar |
|---|---:|---|
| 702, Grisén a Cabañas de Ebro | 5.846 | Trece patrones asignados en ambos sentidos. Las posiciones confirman el uso de la 702. Falta situar las agujas respecto a los andenes durante las obras. [Estudio](../rinf-20261222) y [consulta #310](https://github.com/ebotiab/Oniel/issues/310). |
| 454, salida de Majarabique | 1.163 | Comprobar si el 02384 de Madrid a Huelva utiliza el enlace sin pasar por Los Naranjos. [Consulta #311](https://github.com/ebotiab/Oniel/issues/311). |
| 132, Olloniego | 3.912 | Consta el uso por fecha. Queda por contrastar en qué días y sentidos se elige esta variante frente a El Padrún. [Observaciones](../asturias-20261222). |
| 130, vía I por el túnel de Villallana | 2.803 | Distinguir por tren el túnel del itinerario junto al río. Los dos están dibujados. [Contraste #735](https://github.com/ebotiab/Oniel/issues/735). |
| 416, Moreda | 1.072 | El trazado llega a la estación. Los patrones entre Granada y Almería toman la curva de la 414 sin pasar por el extremo 56100. |
| 420, Las Maravillas a Bobadilla | 3.310 | De ellos, 28 m coinciden junto a Bobadilla. Los regionales revisados pasan por Antequera-Santa Ana. La directa omitiría esa estación. |
| 204, directa de la Hoya de Huesca | 2.296 | Los regionales de Canfranc entran en Huesca. [Comprobación de los dos sentidos](../../README.md#la-entrada-en-huesca-de-los-regionales-de-canfranc). |
| 930, Atocha a San Fernando | 18.300 | Seis secciones por Vallecas sin patrón asignado en este corte. Comprobar cualquier nueva circulación regional por esta alternativa a la línea de contorno. |

Los cuatro últimos casos suman **24,978 km** sin prueba de uso por los servicios estudiados. Se conservan para detectar novedades. Un recuento de cero patrones asignados indica que el [itinerario de referencia](../../criterios/itinerarios.tsv) no atribuye ese paso a un patrón. Pueden existir observaciones de trenes concretos que aún no permitan fijar su recorrido para todas las fechas.

## Cómo repetir la comprobación

Desde `inventario`, tras generar las salidas del [control](../../README.md) para el mismo corte, ejecutar en el entorno de Python del inventario

```sh
PYTHONPATH=. uv run --locked python registro/intervalos-20261222/pruebas.py
PYTHONPATH=. uv run --locked python registro/intervalos-20261222/particion.py salida/07d74b734023 salida/intervalos
```

El programa obtiene la referencia de `criterios/ejes.tsv` y de `salida/esperado/tramos.tsv`. Usa `patrones.json` para los sentidos asignados. Después contrasta las mediciones de `geometría.json` y verifica la suma con el acta de producción. Se detiene ante un tramo ausente o repetido en el cotejo, un intervalo fuera de límites o una suma distinta.

En [pendientes.tsv](07d74b7/pendientes.tsv), las filas con grupo `total` separan los intervalos por todos los extremos de la referencia y de la medición. La normalización de [agujas y plataformas comunes](../../agujas.py) se hace antes de descontar las coincidencias. Una sección acreditada por otro eje se cuenta una sola vez. Las filas de AV y MD mantienen las comprobaciones propias de cada categoría. Sumarlas duplicaría los tramos comunes. Los [metros de cada grupo](07d74b7/metros.json) sirven para comprobar la coincidencia del resultado con la [revisión 129](../revision-129/resumen.json).

El [nuevo control de la PR #749](4d4cfa6/metros.json) conserva los mismos [intervalos](4d4cfa6/pendientes.tsv) y longitudes tras identificar los billetes regionales de Salamanca a Miranda de Ebro.
