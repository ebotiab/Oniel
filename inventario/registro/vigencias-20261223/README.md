# Vigencia y contraste nacional del 23 de diciembre de 2026

El [contraste de producción](../3f1faeb/servicios.json) se hizo entre las 16:24 y las 16:31 de Madrid con la versión `3f1faeba863d2fc9b67125b43df8df9400c95231`. Se consultaron 10.040 variantes de viaje en 597 peticiones y ninguna difiere de la importación separada. Los 1.441 recuentos por tramo del 28 de diciembre coinciden.

| | 72ea51f | 3f1faeb | d4f0dc9 |
|---|---:|---:|---:|
| Recorridos con trazado completo | 814 | 845 | 858 |
| Sin diferencias en la API | 744 | 773 | 786 |
| Con horario vigente comprobado | 713 | 742 | 755 |
| Kilómetros contrastados | 13.361,152 | 13.374,668 | 13.380,514 |

La última columna corresponde al [contraste repetido](../d4f0dc9/servicios.json) de 18:03 a 18:09, tras publicar el enlace de Grisén. Son 10.147 variantes en 603 peticiones y 1.442 recuentos por tramo, sin diferencias. Los trece recorridos que se añaden figuran en la [revisión 144](../revision-144/README.md).

De los 786 terminaron 27 antes del 23 de diciembre y cuatro siguen aplazados por las diferencias de #691. La R16 de #688 sale de los aplazamientos tras su publicación. De los otros 72 con trazado completo, 44 tienen discrepancias, 21 un calendario parcial y siete una incidencia por revisar.

Los 44 con discrepancias dependen de datos que aún faltan.

- 24 van por Pajares. Solo se asigna la vía de Villallana o de Olloniego en los días en que hay posiciones.
- Siete son de la R11. Los dos ficheros de Renfe difieren en minutos, o en el extremo del 15918 (#396). El 30516 y el 30520 son los mismos trenes que el 15816 y el 15820.
- Cuatro van por Montijo y La Isla, sin una sola vía acreditada.
- Tres son de la R15 desde el 7 de enero, con fragmentos que se contradicen.
- Dos van por Conxo y otros dos son el 14123 y el 38123 del 15 de diciembre (#626).
- Dos son los billetes regionales de Miranda los días de transbordo por Haro.

## Billetes de la edición del 23

El comprobador descuenta los números de venta que viajan en otro tren. Hasta ahora solo leía la edición del 19 de diciembre. [plazas-20261223.tsv](../../criterios/plazas-20261223.tsv) repite el cotejo con la del 23. Las 36 parejas se mantienen. Renfe retira el 37121 el 3 de enero y el 37190 del 1 al 3, y los AVLO con los que coincidían siguen circulando.
