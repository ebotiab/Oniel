# Revisión 144, con el enlace de Grisén

Medida del 23 de diciembre de 2026 sobre la versión `d4f0dc90a622aab973f9737efe0e36c99b630ea2`. Aquí están los cuatro ficheros que cambian. Los demás son iguales byte a byte a los de la [revisión 143](../revision-143).

La línea 702 pasa a tener ficha propia y sus 5.846 m quedan contrastados. También cuenta para alta velocidad el trecho de la 200 entre A7070 y Grisén, que ya contaba para Media Distancia. La aguja exacta de Grisén sigue pendiente en [#310](https://github.com/ebotiab/Oniel/issues/310).

| | 3f1faeb | d4f0dc9 |
|---|---:|---:|
| Kilómetros contrastados | 13.374,668 | 13.380,514 |
| Kilómetros por contrastar | 38,702 | 32,856 |
| Recorridos con trazado completo | 845 | 858 |
| Sin diferencias en la API | 773 | 786 |
| Con horario vigente comprobado | 742 | 755 |

Los 13 recorridos nuevos son Intercity de Madrid, Calatayud, Pamplona y Logroño. El [contraste de producción](../d4f0dc9/servicios.json), de 18:03 a 18:09 de Madrid, consultó 10.147 variantes en 603 peticiones y no encontró diferencias. Los 1.442 recuentos por tramo del 28 de diciembre también coinciden. Los otros 72 recorridos completos siguen como en el [contraste anterior](../vigencias-20261223/README.md).
