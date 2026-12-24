# El objetivo nacional tras contrastar la R11

Corte del 24 de diciembre de 2026 a las 12:49 en Madrid, con la versión `08e3f654da95626d8bb7db3e3f5445f454d9f3d4` en producción. El alcance y las exclusiones son los del [23 de diciembre](../objetivo-20261223/README.md). El cálculo está en [objetivo.json](objetivo.json).

| Red | Km verificados | Km del objetivo | Recorridos con trazado | Vigentes con el horario comprobado |
|---|---:|---:|---:|---:|
| Alta velocidad | 7.274,329 | 7.274,329 | 326 de 326 | 318 de 318 |
| Media Distancia | 12.030,102 | 12.030,102 | 583 de 583 | 523 de 551 |
| Total sin duplicados | 13.388,392 | 13.388,392 | 867 de 867 | 801 de 829 |

La cobertura aún no es completa. Quedan 28 recorridos de Media Distancia con el horario por comprobar en alguna fecha. Eran 40 en el [corte anterior](../objetivo-20261224/README.md).

En los 801 hay cuatro regionales de Asturias con la vía de Villallana por confirmar. Los cuatro de Tortosa pasan el contraste con el fichero de Renfe y no se cuentan, porque el propio fichero está en duda.

## Los 12 que se resuelven

| Recorridos | Cómo |
|---:|---|
| 6 | R11. El [cuadro ordinario](../r11-20261224/README.md) y la circulación real dicen qué fichero vale. Ocho trenes corregidos en la app |
| 2 | Regional Raiano. CP retira 138 trenes de toda su red el 25 de diciembre, entre ellos el 511, que el mismo cuadro da como diario. La leyenda general no contradice el calendario fechado. La app no cambia |
| 2 | TER de Portbou. La duda era del 23 de diciembre, ya pasado. Desde el 24 no hay diferencias |
| 2 | Billetes de Zaragoza a Miranda. Corregidos el 17 y el 18 de diciembre. El 15 y el 16 no se pueden enlazar porque la edición de esos días no trae el Intercity |

Desde este corte, los días ya pasados con diferencias se anotan como «antes de hoy» y no condicionan el estado de un recorrido que sigue en vigor. Solo hay 20 trenes-día así, en cinco recorridos. Uno de ellos sigue pendiente por sus fechas de enero.

## Los 28 que quedan

Ninguno se puede cerrar con lo publicado hoy.

| Recorridos | Qué dato falta |
|---:|---|
| 19 | Euskotren. El horario de 16 laborables de enero, la oferta del 6 de enero y la parada de Arroa hacia Bilbao (#375). La dirección oficial del fichero redirige a un servidor que esta revisión no pudo abrir |
| 4 | Tortosa. Que Renfe corrija en el fichero nacional las horas de L'Aldea. El 23 de diciembre los trenes siguieron unas veces el cuadro y otras el fichero (#691) |
| 3 | R15 desde el 7 de enero. El fichero nacional no trae el 17501 ni el 17050 y el regional da trozos que se contradicen. El cuadro publicado termina el 6 de enero |
| 2 | R11. Saber si el 15918 llega a Cerbère o termina en Portbou el 13, el 14 y del 16 al 21 de enero (#396) |

## Comprobaciones

- **Producción.** El [acta](../08e3f65.json) recoge 147 ficheros idénticos a los de la versión. De las 12:42 a las 12:49 se consultaron [10.892 variantes en 645 peticiones](../08e3f65/servicios.json), sin diferencias, en 833 recorridos y 90.730 trenes-día. Coinciden los 1.443 recuentos por tramo del 28 de diciembre.
- **Continuidad.** Las 93.319 combinaciones de operador, número y día forman un único camino de extremo a extremo.
- **Ediciones del 24 de diciembre.** El fichero nacional de Renfe de la 01:08 solo cambia un tren, el AVE 02173, que deja de circular el 1 de enero. No está cargado todavía. El regional es idéntico. En CP y SNCF no hay cambios que afecten a la red desde hoy.
