# El objetivo nacional tras asignar la vía de los trenes pendientes

Corte del 24 de diciembre de 2026 a las 00:57 en Madrid, con la versión `8cc01a43f796e41241f613ca3b57db489e8c0f0e` en producción. El alcance y las exclusiones son los del [23 de diciembre](../objetivo-20261223/README.md). El cálculo está en [objetivo.json](objetivo.json).

| Red | Km verificados | Km del objetivo | Recorridos con trazado | Vigentes con el horario comprobado |
|---|---:|---:|---:|---:|
| Alta velocidad | 7.274,329 | 7.274,329 | 326 de 326 | 318 de 318 |
| Media Distancia | 12.030,102 | 12.030,102 | 583 de 583 | 511 de 551 |
| Total sin duplicados | 13.388,392 | 13.388,392 | 867 de 867 | 789 de 829 |

Todas las vías del objetivo están dibujadas y contrastadas. La cobertura aún no es completa. Quedan 40 recorridos de Media Distancia con el horario por comprobar en alguna fecha.

## Qué ha cambiado

- Los 7,878 km pendientes. La 132 por Olloniego (3.912 m), el túnel de Villallana (2.803 m) y la 454 de Majarabique (1.163 m) tienen ya sus trenes. La [evidencia](../vias-20261223/README.md) distingue lo observado de lo deducido.
- La Media Distancia suma además 3.912 m porque el 37190 es un billete de los trenes que van por Olloniego.
- Olloniego y el túnel se usan en un sentido, y en alta velocidad también las vías paralelas. `vias_habituales.py` se detiene si otro tren o el sentido contrario aparece en ellas.
- El 17031 deja de contar aparte. Sigue el mismo camino que los demás directos de Badajoz a Cáceres, y por eso el total pasa de 868 a 867.
- Los cuatro recorridos que entran en Mérida sin parar en Montijo ya eran correctos en la app. El comprobador no reconocía el cambio de la 520 a la 026 en La Isla.
- El 14123 y el 38123 del 15 de diciembre (#626) se comparan con la oferta que circuló, que es la que muestra la app.

## Los 40 recorridos por comprobar

En los 789 hay cuatro regionales de Asturias (12100, 12101 y 12102) con el horario comprobado y la vía de Villallana por confirmar. Los cuatro de Tortosa pasan el contraste con el fichero de Renfe, pero siguen aplazados por #691 y no se cuentan entre los comprobados.

| Recorridos | Causa |
|---:|---|
| 19 | Euskotren deja días de enero sin horario (#375) |
| 8 | R11 de Portbou, los dos ficheros de Renfe difieren (#396) |
| 4 | Tortosa, el cuadro de Navidad y el fichero de Renfe difieren (#691) |
| 3 | R15 desde el 7 de enero, fragmentos que se contradicen |
| 2 | Regional Raiano. El fichero de CP quita el 481 y el 482 el 25 de diciembre y su cuadro los da a diario |
| 2 | TER de Portbou de SNCF, el 23 de diciembre |
| 2 | Billetes de Miranda del 15 al 18 de diciembre, por la vía directa en vez del cambiador de Zaragoza |

## Comprobaciones de cierre repetidas

- **Contraste de producción.** El [acta](../8cc01a4.json) recoge 147 ficheros idénticos a los de la versión. De las 00:50 a las 00:57 se consultaron [10.433 variantes en 615 peticiones](../8cc01a4/servicios.json), sin diferencias, en 821 recorridos y 85.674 trenes-día. Coinciden los 1.443 recuentos por tramo del 28 de diciembre.
- **Continuidad.** Las 93.319 combinaciones de operador, número y día forman un único camino de extremo a extremo. El 23 de diciembre quedaban 150 sin ordenar.
- **Visor en producción.** En escritorio y móvil se pasaron las pruebas de buscador, destinos, comparador, rutas, simulación, Majarabique, Olloniego, Villallana, Conxo, Montijo y Huelva. Pasan 107 de 130 y una se omite. Las otras 22 son once pruebas que piden la API en el dominio del visor. Repetidas en escritorio contra el dominio de la API pasan nueve, y las otras dos completan la parte de la API y se detienen al buscar allí la interfaz.
- **Catálogo de Adif.** La V68 sigue siendo la última. El servicio se modificó por última vez el 2 de diciembre.
