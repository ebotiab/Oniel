# El objetivo nacional de alta velocidad y Media Distancia

Corte del 23 de diciembre de 2026 a las 18:36 en Madrid, con la versión `d4f0dc90a622aab973f9737efe0e36c99b630ea2` en producción. El cálculo se repite con [alcance.py](../../alcance.py) y se guarda en [objetivo.json](objetivo.json).

| Red | Verificados | Objetivo | % | Faltan |
|---|---:|---:|---:|---:|
| Alta velocidad | 7.266,451 km | 7.274,329 km | 99,89 | 7,878 km |
| Media Distancia | 12.023,387 km | 12.026,190 km | 99,97 | 2,803 km |
| Total sin duplicados | 13.380,514 km | 13.388,392 km | 99,94 | 7,878 km |

Los kilómetros son los de la tramificación de Adif, Adif AV, FGC y ETS. Un tramo que usan las dos redes cuenta una vez en el total. La cobertura no es completa.

## Qué entra

Entra cada tramo que recorre algún tren de alta velocidad o de Media Distancia en los horarios de Renfe, Ouigo, Iryo, SNCF, CP, FGC y Euskotren desde el 16 de diciembre. Entran también los tramos con el servicio suspendido y con fuente. Y tres vías en las que consta el paso o falta decidirlo.

| Vía pendiente | Metros | Situación |
|---|---:|---|
| 132, Olloniego | 3.912 | Dibujada. Hay 14 pasos acreditados, todos hacia León. |
| 130, vía I por el túnel de Villallana | 2.803 | Dibujada. Ninguna posición la distingue de la vía junto al río. |
| 454, Majarabique | 1.163 | Sin dibujar. La usaría el 02384 hacia Huelva (#311). |

## Qué queda fuera

**Ejes estudiados sin trenes, 24,978 km.** La 930 por Vallecas (18.300 m), la 420 de Las Maravillas a Bobadilla (3.310), la directa de la 204 en Huesca (2.296) y la punta de la 416 en Moreda (1.072). Ningún patrón los recorre. Si uno empieza a usarlos, el programa se detiene.

**El resto de la red de Adif.** Cada tramo sin eje tiene un motivo. Mercancías (447,040 km) y Cercanías (985,363 km) los clasifica el propio gestor en el campo `TIPO_RED`. Los otros 1.095,729 km están en [fuera-de-alcance.tsv](../../criterios/fuera-de-alcance.tsv), línea a línea. Una vía nueva o un cambio de longitud obligan a revisarlo.

| Motivo | Km |
|---|---:|
| Sin servicio de viajeros en los horarios | 867,139 |
| Rodalia entre Lleida y Manresa (RL3 y RL4) | 118,035 |
| Mercancías, aunque Adif las sitúe en otra red | 68,318 |
| Talleres, fábricas y ramales sin viajeros | 21,981 |
| Extremos a los que no llega ningún tren | 13,492 |
| Accesos a cambiadores sin uso | 5,774 |
| Territorio francés | 0,990 |

**Operadores autonómicos.** Se han revisado uno a uno.

- FGC. Entra la RL2 de Lleida a La Pobla de Segur. Las demás líneas son de cercanías, metro o cremallera.
- Euskotren. Entran la E1 y su prolongación al Bidasoa. [Las demás](../euskotren-375/README.md) son locales.
- [SFM en Mallorca](../mallorca-367/README.md) y [FGV](../fgv-376/README.md) quedan fuera. Sus servicios figuran como cercanías, metro o tranvía.
- La red de ancho métrico de Adif aparece como Cercanías en `TIPO_RED`, salvo los corredores de Media Distancia ya cargados.

**La decisión discutible.** Renfe repite la RL3 y la RL4 como «Regional» en su fichero de Media Distancia. La Generalitat, titular del servicio, y el fichero de Cercanías de Renfe las llaman Rodalia. Se sigue al titular. Si se contaran, el objetivo crecería 118,035 km y la cobertura bajaría al 99,07 %.

**Otras comprobaciones.** En el horario de SNCF del 23 de diciembre ningún tren entra en Irún. Doce patrones de Intercity no pisan una línea de alta velocidad y no son de Media Distancia. Entre Murcia y Águilas los Intercity van por carretera y el tren es la C2.

## Recorridos

| | Esperados | Con trazado completo | Siguen circulando el 23 | De ellos, horario comprobado | Horario comprobado, vía por confirmar |
|---|---:|---:|---:|---:|---:|
| Alta velocidad | 326 | 324 | 318 | 296 | 17 |
| Media Distancia | 584 | 577 | 552 | 499 | 8 |
| Total | 868 | 859 | 830 | 755 | 25 |

Son los 898 patrones menos los 18 que terminaron antes del corte y los doce Intercity citados. Los 755 descuentan los cuatro de Tortosa aplazados por #691, que `objetivo.json` incluye en 759.

Los **25 de Asturias** figuraban como discrepancias. Coinciden todos los días, las paradas y las horas. Solo difiere una de dos vías paralelas que el visor dibuja, en Villallana o en El Padrún. El visor ya la presenta como estimada. `contraste_horario.py` los separa ahora y exige que no cambie nada más. El [contraste de producción](../d4f0dc9-1836/servicios.json) de 18:30 a 18:36 los incluye. Coinciden 811 recorridos, 10.342 variantes y 85.331 trenes-día.

El regional 37071 de los sábados pasa por el cambiador de Vilecha hacia Asturias. La alta velocidad acredita esa vía en los dos sentidos y no hay regional de vuelta. [vilecha.py](../../vilecha.py) lo admite como oferta en un sentido.

Los **48 que siguen circulando con trazado completo y sin comprobar** dependen de un dato que falta.

| Recorridos | Causa |
|---:|---|
| 19 | Euskotren deja días de enero sin horario (#375) |
| 8 | R11 de Portbou, los dos ficheros de Renfe difieren (#396) |
| 4 | Tortosa (#691) |
| 4 | Vía por Montijo y La Isla (#607) |
| 3 | R15 desde el 7 de enero, fragmentos que se contradicen |
| 2 | Conxo, la vía se acredita por fecha (#660) |
| 2 | 14123 y 38123, el 15 de diciembre (#626) |
| 2 | Billetes de Miranda en los días de transbordo por Haro |
| 2 | TER de Portbou de SNCF |
| 2 | Regional Raiano, el 25 de diciembre |

## Comprobaciones de cierre repetidas

- **Continuidad.** De 93.319 combinaciones de operador, número y día, 93.169 forman un único camino de extremo a extremo. Las [150 restantes](continuidad-pendientes.tsv) corresponden a #311, #365, #607 y #660. El 21 de diciembre eran 551. De las 1.315 transiciones entre tramos, 1.290 tienen pasos en los dos sentidos. Las otras 25 son ofertas en un sentido ya revisadas en Asturias, el Pasillo Verde, La Alamedilla, Portbou y el Bidasoa.
- **Cercanías.** La importación solo contiene Regional, Avant, AVE, AVLO, Euromed, Intercity, Ouigo, Iryo, TER y TGV. Ningún viaje publicado carece de patrón esperado.
- **Integridad.** Ningún fallo en las fichas de líneas, baipases y enlaces. Los 1.442 recuentos por tramo del 28 de diciembre coinciden.
- **Visor en producción.** Entre las 18:38 y las 18:46 se pasaron en escritorio y móvil, contra https://oniel.vercel.app, las pruebas de buscador, destinos, comparador, rutas y simulación. Pasan 119 de 126 y una se omite. Las otras seis no se pueden ejecutar así. Cuatro piden la API en el dominio del visor. Son dos comprobaciones sin interfaz, y pasan al repetirlas una vez contra el dominio de la API. Las dos de Madrid a Córdoba comprueban el recorrido, los kilómetros y los trenes, y después leen el mapa con una utilidad que solo existe en desarrollo. El CI de la versión pasa ese último paso.
