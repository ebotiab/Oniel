# El objetivo nacional con enero completo en Euskotren

Corte del 24 de diciembre de 2026 a las 13:52 en Madrid, con la versión `563014c9b2a3b75c8efd515ae3d4832b466e0ca3` en producción. El alcance y las exclusiones son los del [23 de diciembre](../objetivo-20261223/README.md). El cálculo está en [objetivo.json](objetivo.json).

| Red | Km verificados | Km del objetivo | Recorridos con trazado | Vigentes con el horario comprobado |
|---|---:|---:|---:|---:|
| Alta velocidad | 7.274,329 | 7.274,329 | 326 de 326 | 318 de 318 |
| Media Distancia | 12.030,102 | 12.030,102 | 586 de 586 | 541 de 550 |
| Total sin duplicados | 13.388,392 | 13.388,392 | 870 de 870 | 819 de 828 |

La cobertura aún no es completa. Quedan 9 recorridos de Media Distancia con el horario por comprobar en alguna fecha. Eran 28 en el [corte anterior](../objetivo-20261224-mediodia/README.md).

Los 19 recorridos de Euskotren se resuelven con la [edición del 24 de diciembre y el cuadro de la E1](../e1-20261224/README.md). Con la parada de Arroa, los trenes hacia Bilbao pasan a otros recorridos. Entran tres nuevos y cuatro sin esa parada dejan de circular antes del 24 de diciembre, así que los de Euskotren en vigor son 18 y el total baja de 829 a 828.

En los 819 hay cuatro regionales de Asturias con la vía de Villallana por confirmar.

## Los 9 que quedan

Ninguno se puede cerrar con lo publicado hoy.

| Recorridos | Qué dato falta |
|---:|---|
| 4 | Tortosa. Que Renfe corrija en el fichero nacional las horas de L'Aldea. El 23 de diciembre los trenes siguieron unas veces el cuadro y otras el fichero (#691) |
| 3 | R15 desde el 7 de enero. El fichero nacional no trae el 17501 ni el 17050 y el regional da trozos que se contradicen. El cuadro publicado termina el 6 de enero |
| 2 | R11. Saber si el 15918 llega a Cerbère o termina en Portbou el 13, el 14 y del 16 al 21 de enero (#396) |

## Comprobaciones

- **Producción.** El [acta](../563014c.json) recoge 147 ficheros idénticos a los de la versión. De las 13:45 a las 13:52 se consultaron [11.736 variantes en 691 peticiones](../563014c/servicios.json), sin diferencias, en 855 recorridos y 93.075 trenes-día. Coinciden los 1.443 recuentos por tramo del 28 de diciembre.
- **Continuidad.** Las 94.341 combinaciones de operador, número y día forman un único camino de extremo a extremo.
- **Visor y API.** Pasan en producción las pruebas de la E1 y de Pasaia a Hendaia, también la simulación de un cierre en Ficoba. Logfire no recoge errores de esta versión.
- **Renfe.** La edición nacional del 24 de diciembre no está cargada. Solo retira el AVE 02173 del 1 de enero.
