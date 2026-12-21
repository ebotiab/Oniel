# Pravia · diagnóstico del 21 de diciembre de 2026

**Sin acreditar en producción.** En [Pravia](https://oniel.vercel.app/nodo/pravia), la instantánea pública ya contiene la unión de los dos itinerarios en el andén. La API sigue devolviendo la posición y los textos anteriores en la estación y en ambas líneas. En la prueba móvil apareció brevemente el texto corregido. Al terminar la carga se leyó la descripción anterior en móvil y escritorio. Las consultas de línea devolvieron HTTP 200 y en ambos tamaños el visor mostró los dos enlaces sin errores de página ni desbordamiento.

## Cómo contrastarlo

1. Descargar `nodes/pravia`, `lines/ribadeo-pravia` y `lines/pravia-trubia` en [Vercel](https://oniel.vercel.app/data/nodes/pravia.json) con el prefijo `/data/` y la extensión `.json`. Repetir en la [API](https://oniel-api-5e63.onrender.com/api/nodes/pravia) con el prefijo `/api/` sin extensión.
2. Comparar con esos tres archivos de `frontend/public/data` en [9b43552](https://github.com/ebotiab/Oniel/commit/9b435523d73ef8f95492b87b027e84cdbff1b4de) (`prev`) y [ee1ded3](https://github.com/ebotiab/Oniel/commit/ee1ded3ddedc652d35627ea1e18067b9c3928db8) (`actual`). Para el nodo se usa `obj.get('node', obj)`. En cada línea se seleccionan `line`, `nodes` y `segment_features`. El resumen SHA-256 se calcula sobre `json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()`. En [comparacion.json](comparacion.json) `snap` es Vercel y `api` es el servicio dinámico. La comparación completa del JSON estático también coincidió con la revisión nueva.
3. Abrir la ficha en Chromium a 1380 × 875 y con la configuración Pixel 7 de Playwright. Esperar las respuestas de ambas líneas y leer el texto final de la ficha. `final` indica si contiene la descripción anterior y la actual, por ese orden. `cambios` recoge el orden observado mientras cargaba. Los datos se refieren a esta consulta concreta, no a todas las conexiones posibles.

## Siguiente comprobación

El CI de [#731](https://github.com/ebotiab/Oniel/pull/731) pasó y la fusión se produjo a las 08:22 de Madrid. La verificación de la API falló durante la carga por espacio insuficiente. Se mantiene la cobertura anterior en [#686](https://github.com/ebotiab/Oniel/issues/686).

La propuesta [codex/732-anotaciones-y-conexiones](https://github.com/ebotiab/Oniel/commit/9b6d1a83d1ed4a6d6350c05089246a60b93af8d2) de [#732](https://github.com/ebotiab/Oniel/issues/732) evita reescribir filas idénticas. La batería local de servidor pasó 1.356 pruebas entre las 08:39 y las 09:15 de Madrid. Pasaron también cuatro pruebas de visor con API. La recarga aislada conservó las 17 ediciones de horarios y las 51 filas de anotaciones y conexiones sin cambios. Quedan la PR, el CI, el despliegue y la comprobación del nuevo commit en Logfire, ambas superficies públicas, los dos tamaños del visor y la conciliación. La prueba local por sí sola no acredita una recuperación en producción.
