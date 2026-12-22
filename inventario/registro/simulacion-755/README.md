# Cierres en tramos con pasos acreditados

El [visor público](https://oniel.vercel.app) se comprobó entre 2026-12-22T21:40:32.147000+01:00 y 2026-12-22T21:41:55.693000+01:00 con la [versión 0cc46f2](https://github.com/ebotiab/Oniel/commit/0cc46f29814cddfc3035531a71905bb5905c93d8). La API seguía en [5406a8c](https://github.com/ebotiab/Oniel/commit/5406a8c0e4c55ca7be4611bc5a0b003d36db871e). La [PR #755](https://github.com/ebotiab/Oniel/pull/755) salió de la rama `codex/752-simulacion-pasos-acreditados` el 2026-12-22T21:29:57+01:00 y se fusionó el 2026-12-22T21:40:05+01:00 tras [el CI](https://github.com/ebotiab/Oniel/actions/runs/51162251720). No hay importación de datos en esta entrega.

## Siete casos en escritorio y móvil

- En Conxo, entre las 13:30 y las 19:00, se distinguen los dos pasos confirmados del 11 de diciembre de 2026, el horario parcial del día 14 y los días con horario sin paso confirmado del 23 de diciembre y del 15 de enero de 2027. En estos últimos se conserva la alternativa por Santiago y se omiten los contadores.
- El 11 de diciembre entre Ciudad Real y Puertollano se mantiene el cero de 02:00 a 04:00 entre 130 circulaciones consideradas.
- Se comprueban también la interrupción entre Venta de Cárdenas y Vilches y el paso estimado del AVE 02070 entre Villanueva de Córdoba y Adamuz el 20 de noviembre.

[Visitas y tiempos](simulacion.json). Los 14 casos cargaron sin errores de ejecución, sin respuestas fallidas de la API y sin desbordamientos horizontales. Las rutas conservan sus fechas de consulta. Al incorporar nuevas observaciones puede cambiar el número de pasos acreditados. Las pruebas locales se encuentran en [pasos-acreditados.spec.ts](https://github.com/ebotiab/Oniel/blob/0cc46f29814cddfc3035531a71905bb5905c93d8/frontend/e2e/pasos-acreditados.spec.ts).
