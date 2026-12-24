# Cobertura nacional de Oniel

El [seguimiento en directo](https://github.com/ebotiab/Oniel/issues/344) se apoya en este inventario y en las comprobaciones de publicación de [#357](https://github.com/ebotiab/Oniel/issues/357). El corte inicial fue el **16 de diciembre de 2026 a las 10:37:19**, hora de Madrid. La fecha de cada consulta figura en [fuentes.json](fuentes.json). El inventario sigue abierto.

**Tramos compartidos en sentido inverso.** El control de continuidad usa la secuencia de nodos de cada ficha. Si un tramo aparece al revés, exige el identificador compartido, otra línea titular, dos nodos consecutivos y el kilómetro local de cada extremo. Para medir el salto entre tramos se lee en sentido contrario la geometría del titular. El control de duplicados sigue comparando la geometría original, los dos extremos, los atributos y los pasos por operador sin invertirlos.

## Consulta rápida

- [Objetivo nacional](registro/objetivo-20261223/README.md), [último corte](registro/objetivo-20261224/README.md) con los recorridos que faltan y [el motivo de cada línea excluida](criterios/fuera-de-alcance.tsv). Se recalcula con `uv run --locked python alcance.py salida/<versión> --hoy AAAA-MM-DD`.
- [Corredores y secuencia de dependencias](criterios/ejes.tsv), [itinerarios por patrón](criterios/itinerarios.tsv) y [servicios temporalmente afectados](criterios/suspensiones.tsv).
- [Fuentes y condiciones de uso](fuentes.json), [recortes de horarios y actas de producción](registro) e [historial de entregas](registro/entregas.tsv).
- [Patrones por operador, sentido y paradas](registro/inicial/servicios.tsv) y [cruce del catálogo del Ministerio con la red de los gestores](registro/inicial/catálogo.tsv). Un código común facilita la búsqueda. Los extremos de una línea pueden haber cambiado desde la orden ministerial.
- [Correspondencia con el visor](criterios/correspondencias.tsv), [justificación de los ejes revisados](criterios/revisiones.tsv), [códigos de paso](registro/inicial/anclajes.tsv) y [metros por eje](registro/inicial/ejes.tsv).

Las cifras de [partida](registro/inicial/resumen.json) son una medición parcial de lo que ya estaba en el visor. En esa fecha no había un porcentaje nacional. Los ejes en estudio pueden incluir tramos de uso pendiente de confirmar y no representan todo el ámbito.

### Segunda medición del 16 de diciembre

El [resultado anterior](registro/inicial) se conserva. Al aplicar las mismas reglas nuevas al [inicio](registro/revision-2/inicio.json) y a la [siguiente entrega](registro/revision-2/resumen.json) coinciden **7.129,638 km únicos** en las dos publicaciones. El aumento respecto de la primera medición se debe a las comprobaciones adicionales de trazados ya publicados. No se han añadido kilómetros al visor entre ambas versiones.

| Comprobación | Resultado |
|---|---:|
| [Ejes con algún intervalo verificado](registro/revision-2/ejes.tsv) | 54 |
| Alta velocidad, con los tramos convencionales de sus recorridos | 6.050,461 km |
| Media Distancia, incluidos los Avant | 5.630,656 km |
| Coincidencia entre los dos grupos | 4.551,479 km |
| [Patrones de servicio en estudio](registro/revision-2/servicios.tsv) | 942 |
| Con una secuencia de tramos compatible sobre la red del gestor | 909 |
| [Sin resolver](registro/revision-2/por-resolver.tsv) | 33 |
| Con última fecha anterior al corte, al margen de su asignación | 35 |

Los nuevos criterios separan las ofertas por carretera, las prolongaciones, los enlaces duplicados y los regionales de las líneas de Cercanías. Los 942 patrones incluyen 284 de alta velocidad, 599 de Media Distancia, 42 compartidos y 17 de larga distancia aún en estudio. De esos 17, en 13 se ha situado un itinerario convencional y en 4 sigue sin determinarse. Los casos con discrepancia se mantienen para poder revisarlos. Las [coincidencias de horarios](registro/revision-2/coincidencias.tsv) son avisos que requieren cotejo. Los metros de los ejes en estudio incluyen vías en investigación y conexiones sin servicio confirmado. No son el denominador nacional.

Las [correspondencias de estaciones](registro/revision-2/anclajes.tsv) permiten comprobar la secuencia en cada ficha. Las [diferencias](registro/revision-2/diferencias.tsv) señalan 551 paradas o límites sin equivalencia y tres códigos de la aplicación sin patrón esperado. Una referencia de paso, un alias de una estación y una parada comercial tienen significados distintos. Ninguno de estos recuentos equivale al número de estaciones que hay que añadir o retirar.

### Primer contraste de servicios publicados

El [acta de la API anterior al refresco de Renfe](registro/a2f9650/servicios.json) recoge 14 recorridos completos, 12 de Media Distancia convencional y 2 Avant. En el [contraste de los calendarios completos](registro/a2f9650/cotejo-local.tsv) se comprobaron 1.007 combinaciones de número y día para esos patrones. Se consultó en producción [una fecha efectiva de cada una de sus 52 variantes](registro/a2f9650/consultas.tsv). Coincidieron los recuentos por operador de los 506 tramos en el día de referencia, el 11 de diciembre. La API y el visor identificaban la versión `a2f9650`. La entrega anterior solo cambió la publicación de la cobertura y conservó los horarios y las fichas del inicio.

Hay 3.148 identificadores de viaje de la importación anterior con al menos un día sin patrón en las ediciones de referencia del inventario. Incluyen días históricos y cambios de temporada. Los días ajenos al inventario siguen en la [conciliación inversa](registro/a2f9650/contraste-local.json). No se consideran otras tantas circulaciones erróneas.

### Refresco de Renfe

Tras [#366](https://github.com/ebotiab/Oniel/pull/366), el [acta del 16 de diciembre a las 13:54](registro/afa5c16/servicios.json) recoge 25 recorridos completos, 21 de Media Distancia convencional y 4 Avant. Para esos recorridos coinciden las [2.129 combinaciones de número y día](registro/afa5c16/cotejo-local.tsv) de la importación aislada y las [197 variantes consultadas en producción](registro/afa5c16/consultas.tsv). Se verificaron los recuentos por operador de los 506 tramos el 18 de diciembre, día de referencia, y el [cambio de itinerario en la costa](registro/afa5c16/renfe.json) antes, durante y después de las obras. La [distancia contrastada](registro/afa5c16/resumen.json) no cambió.

El [contraste inverso de esta edición](registro/afa5c16/contraste-local.json) conserva 16 identificadores sin patrón y 41 con varias correspondencias. De los 26 candidatos con coincidencia geográfica queda una discrepancia de calendario o de itinerario. Se mantienen pendientes los patrones con fechas anteriores al corte, los de ámbito dudoso y los que aún requieren comprobación geográfica.

### Tercera medición del 16 de diciembre

Se ha aplicado la misma revisión a [la versión de inicio](registro/revision-3/inicio.json) y a [afa5c16](registro/revision-3/resumen.json). La medición sigue dando 7.129,638 km únicos. Cambia la base de [servicios esperados](registro/revision-3/servicios.tsv). De 942 patrones provisionales se pasa a 921, de los que 909 tienen camino y [12 requieren determinarlo](registro/revision-3/por-resolver.tsv). Se mantienen aparte 17 de larga distancia convencional. El detalle de los [calendarios](registro/revision-3/calendarios.json) y las [coincidencias](registro/revision-3/coincidencias.tsv) conserva los motivos de revisión.

- En 123 combinaciones de fragmento y día, el regional de Rodalies reproduce una parte del viaje del fichero nacional. Se comprueba cada tramo contra una sola circulación de la misma fecha, con la misma secuencia y horas de salida y llegada. En la primera parada se compara solo la salida y en la última solo la llegada. Los ocho números revisados están en `SUBSETS`. Si deja de haber una única coincidencia el cálculo se detiene.
- Hay 159 circulaciones de la R11 en las que el GTFS presenta el regreso de Cerbère a Portbou dentro del viaje desde Barcelona. Se separan los dos sentidos en la frontera sin añadir una hora de paso. El [cuadro de la Generalitat](https://rodalies.gencat.cat/web/.content/02_Horaris/horaris/R11.pdf) apoya los retornos comerciales. La numeración pendiente se sigue en [#368](https://github.com/ebotiab/Oniel/issues/368), junto con los dos patrones de TER por vía de ancho estándar.
- El [aviso de Les Borges Blanques](https://rodalies.gencat.cat/web/.content/02_Horaris/horaris/R13R14.pdf) mantiene el transbordo por carretera desde el 28 de julio sin fecha de fin. Se aplica también al fichero regional en las secuencias completas del 24 de diciembre y de enero. El inventario conserva la infraestructura interrumpida y distingue los trenes de enlace. El extremo del horario puede cambiar con la reapertura.
- Se han separado por secuencia las entradas y salidas de Tortosa ([#371](https://github.com/ebotiab/Oniel/issues/371)) y los Intercity que paran en Tarragona ciudad de los que entran en la alta velocidad por Camp de Tarragona. Los dos sentidos de Zaragoza a Salamanca por Pamplona, el enlace de Altsasu, Vitoria y Medina convencional quedan consignados con la larga distancia por contrastar.
- Ocho patrones desviados por Vilafranca siguen sin asignar entre L’Hospitalet y Sants. El catálogo distingue el acceso de la línea 276 y la 250 hacia la línea 200. Las paradas comerciales no permiten escoger uno de los dos. Véase [#365](https://github.com/ebotiab/Oniel/issues/365). Los otros dos pendientes son los refuerzos sin parada intermedia de [#370](https://github.com/ebotiab/Oniel/issues/370).

La [nueva conciliación de horarios](registro/revision-3/contraste-local.json) de la versión afa5c16 reduce de 41 a 28 los identificadores con varias correspondencias y conserva los 16 sin patrón. Las [diferencias de códigos](registro/revision-3/diferencias.tsv) pasan de 551 a 544 paradas o límites sin equivalencia y mantienen los tres códigos de Oniel sin patrón. Los 25 recorridos y 197 variantes de la [comprobación en producción](registro/afa5c16/servicios.json) permanecen iguales. La lista generada `candidatos.json` coincide byte a byte en ambas revisiones, con SHA-256 `54e050da1f005442f63adde10fb0d8a29cdcd6e858b8998b25584e1e38b54f02`.

### Refuerzos Madrid–Ciudad Real del 15 y 16 de diciembre

La [cuarta conciliación](registro/revision-4/resumen.json) identifica la línea convencional de los dos patrones sin paradas intermedias de [#370](https://github.com/ebotiab/Oniel/issues/370). El [plan de refuerzo](https://www.renfe.com/content/dam/renfe-viajeros/home/pat_madrid_puertollano_3dic.pdf) y la [información del operador del día 15](https://grupo.renfe.com/es/es/sala-de-prensa/noticias/2026/12/renfe-restablece-totalidad-servicios-avant-ciudad-real-puertollano) separan el tren convencional y el autobús. Entre Atocha Cercanías y Ciudad Real hay un recorrido convencional continuo de 260,935 km según la referencia de Adif por las líneas 300, 400 y 522. Se comprueba en ambos sentidos, limitado a los ocho números de esos dos días. El enlace por carretera termina en Puertollano y queda fuera del mapa ferroviario.

- Las [observaciones de Renfe](registro/revision-4/observaciones.tsv) sitúan el 35816 entre Aranjuez y Castillejo-Añover y luego entre Villacañas y Quero, y el 35817 entre Manzanares y Alcázar de San Juan en sentido contrario. Cada punto dista menos de un metro del eje de Adif y carece de otra vía candidata en un radio de 10 m. Son posiciones que publica el operador. No prueban por sí solas el paso por cada estación. La consulta y la cabecera de la posición difieren en una hora aproximadamente. Se conservan las dos fechas y se usan los puntos solo para identificar las vías. Las posiciones próximas a más de un tramo se señalan por separado.
- La actualización de viajes del 16 a las 14:29 indica la supresión del 35845. El aviso identifica el viaje, sin fecha de servicio independiente. Se mantiene la oferta programada y la incidencia, sin afirmar que el tren haya circulado o que se suprimieran ambos días.
- Los códigos de Atocha 18000 y 60000 se mantienen separados en la red del gestor y en los horarios. Las fichas publicadas comparten el nodo de viajeros de Atocha. La correspondencia se aplica solo al cotejar paradas. Quedan dos pares de tramos paralelos y 77 m del extremo de Ciudad Real por verificar.
- El servicio de refuerzo figura como Avant. Al contar también sus tramos convencionales en la categoría de alta velocidad, esta pasa a 6.254,945 km. El [punto de partida recalculado](registro/revision-4/inicio.json) y la situación actual coinciden en 7.129,638 km distintos, con 4.755,963 km compartidos. Hay 911 itinerarios identificados de 921 patrones provisionales. Siguen sin asignar diez patrones, ocho por Vilafranca y dos TER en Portbou. Los [resultados con la importación de afa5c16](registro/revision-4/cotejo-local.tsv) distinguen la identificación del recorrido de su cobertura.

### Medición por fracciones de metro

El margen de 40 m se conserva. Al volver a medir con mayor resolución los intervalos dudosos, se acreditan otros 48,886 km del trazado ya publicado. Los [metros de partida](registro/revision-5/inicio.json) y los [de la red posterior a la renovación de Renfe](registro/revision-5/resumen.json) coinciden en 7.178,524 km. Son 6.301,794 km de alta velocidad y 5.667,687 km de Media Distancia, con 4.790,957 km compartidos. El cambio no supone vías nuevas. Se conserva el [detalle de los 54 ejes con algún intervalo contrastado y de los demás en estudio](registro/revision-5/ejes.tsv).

Las paradas de 487 patrones provisionales ya tienen correspondencia en el visor y aún queda alguna sección por verificar. La ausencia de una coincidencia íntegra no prueba por sí sola un error en la vía. Se investigan primero los accesos paralelos a Madrid, los tramos desviados y los extremos de enlace.

### Límite de gestión en Llers y sección internacional

El [Ministerio](https://www.boe.es/buscar/act.php?id=BOE-A-2015-4382) asigna 19,8 km a la I001 en territorio español. [Línea Figueras Perpignan](https://www.lfpperthus.com/infraestructura/la-linea) diferencia esa longitud de los 18,8 km al aire libre. Se toma la primera como referencia en todos los cortes. La geometría de contraste se construye en [pertus.py](pertus.py).

- El límite de Adif corresponde a la dependencia 04313 de la V68. El tramo al aire libre se contrasta con la red de transportes del IGN. En la descarga hay dos diferencias de una millonésima de grado entre extremos consecutivos. Solo se admiten separaciones inferiores a 16 cm entre cabos sin continuidad. La red de transporte termina en las bocas del túnel.
- La capa de conexiones del [Referencial Topogràfic Territorial del ICGC](https://www.icgc.cat/ca/Geoinformacio-i-mapes/Dades-i-productes/Geoinformacio-cartografica/Referencial-Topografic-Territorial) distingue los dos tubos. Los objetos 5423 y 5380 son ferrocarril de alta velocidad en túnel. Se sigue el primero desde la boca oriental hasta su intersección con el límite internacional del IGN. No se cuenta el otro tubo. La cartografía representa el interior como una conexión recta y no permite inferir la curvatura exacta. La referencia de GeoPlateforme en el lado francés no coincide en planta. No se utiliza para prolongar el trazado español.
- Para repetir el recorte de la conexión 5423 en la frontera, ejecutar `uv run --locked python pertus.py --conexion salida/pertus.geojson`.
- Se preservan las cuatro respuestas originales en [el manifiesto](fuentes.json). Obra derivada de IGR-RT 2026 CC-BY 4.0 scne.es y de Límites administrativos 2026 CC-BY 4.0 ign.es. Conexiones subterráneas del Referencial Topogràfic Territorial v1.0, datos de 2024, © Institut Cartogràfic i Geològic de Catalunya, CC BY 4.0. El contraste usa ETRS89 y el huso 30, como el resto del inventario. La posición de la frontera se comprueba con los datos del Estado.

## Cómo repetir el contraste

Se necesita un clon con la historia de los commits de las actas, Git y uv. Desde esta carpeta se ejecutan las pruebas y las dos fases del cálculo.

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m unittest -v
uv run --locked python control.py --solo-esperado
uv run --locked python control.py --acta registro/inicio.json --acta registro/a2f9650.json --acta registro/afa5c16.json
```

El [refresco de Renfe](https://github.com/ebotiab/Oniel/pull/366) ya incorpora el original del 16 de diciembre. Se lee el fichero de la ruta del manifiesto. Si se conservan los mismos originales en otro directorio, se puede indicar con `--originales`. El lector exige las mismas huellas.

El directorio de resultados se elige con `--salida`. Las fechas se interpretan como días de servicio. `--fecha AAAA-MM-DD` cambia el corte para identificar fuentes y patrones caducados. No actualiza los originales ni alarga su vigencia.

### Qué se espera

La primera fase se ejecuta sin leer la API, las fichas, la instantánea ni los filtros de importación de Oniel. Usa los originales de los editores con las huellas fijadas en el manifiesto. En `salida/esperado/` quedan estos resultados.

| Fichero | Qué permite comprobar |
|---|---|
| `tramos.tsv` y `catálogo.tsv` | Tramos del gestor, intervalos en metros, ejes, anchos y correspondencias con la Red Ferroviaria de Interés General. |
| `patrones.json` y `servicios.tsv` | Operador, producto, sentido, paradas ordenadas, fuentes, números, fechas y secuencia de tramos físicos con sentido. La tabla resume el detalle del JSON. |
| `calendarios.json` y `coincidencias.tsv` | Excepciones, grupos de fragmentos, números incompatibles el mismo día, coincidencias de horarios que pueden ser ofertas comerciales del mismo tren. |
| `por-resolver.tsv`, `extremos-comunes.tsv` e `incidencias-de-red.tsv` | Patrones sin asignar, paradas fuera de orden, servicios caducados, alternativas paralelas y problemas de posición. |

El lector expande todas las fechas de cada calendario semanal y aplica las altas y bajas, incluidos fines de semana y días sueltos. Un patrón agrupa operador, categoría y secuencia ordenada de paradas. Los productos de un mismo grupo y recorrido se conservan en su ficha. Los Avant tienen una única ficha en AV y MD. Los Intercity se estudian como grupo IC. Cuando su secuencia de tramos conforme a la regla explícita incorpora una línea de alta velocidad, se atribuyen a ese ámbito, incluido el resto de su recorrido en España. Los demás siguen identificados para el contraste de larga distancia. El código de producto no basta para resolver el itinerario. Un número de tren puede aparecer en varios patrones de parada en distintos días.

El camino de un tren se reconstruye con ejes y reglas explícitas de origen, destino y paradas intermedias. Las reglas sirven en los dos sentidos y pueden distinguir entrada en estación de paso por un baipás. La secuencia incluye los tramos sin parada. Una ruta sin regla, con salto o que no pasa en orden por las paradas queda pendiente. No se asigna automáticamente el camino más corto de la red.

En los ficheros mixtos se clasifica cada servicio y se excluyen autobuses y Cercanías. Se conservan los regionales R11, R13, R14, R15, R16 y R17 y la RL2 de FGC. RG1, RT1, RT2, RL1, RL3 y RL4 se separan por ser servicios de cercanías. Las actas de recorte contienen los recuentos por clase. En el fichero de Rodalies hay 60 registros de la R16 sin suficientes paradas. No se les inventa un destino. En el Raiano de CP el cuadro oficial acredita la llegada a Badajoz que falta en el GTFS. Siguen abiertos el contraste de los TER por Portbou, las equivalencias de otros operadores autonómicos, los horarios de Ouigo posteriores al 12 de diciembre y la determinación de varias rutas en obras.

El [cruce de la R16](r16.py) asocia por número, día, horario y paradas las ofertas de los dos GTFS de Renfe. Entre el 16 de diciembre y el 14 de enero hay 204 fragmentos regionales que pertenecen a los mismos trenes y 120 visitas a L'Aldea entre Ulldecona y Tortosa que solo figuran en el regional. Durante los 41 días de la edición nacional, 18084 y 18189 aportan la prolongación de 18054 y 18055 desde Tortosa a Vinaròs en ambos sentidos. Del 15 al 21, la continuación del 18093 detrás de Tortosa es el 14022. El 35093 sale antes de que llegue el 18093 y conserva un recorrido distinto. Se admite cada desfase de las dos fuentes solo en la estación, el periodo y el sentido de la diferencia observada. Se mantiene la hora del fichero de extremo a extremo donde la ofrece, incluso para la llegada del 18096 a Tortosa a las 21:02 frente a las 20:55 del regional durante las obras.

Las mismas paradas entre Barcelona y Tortosa pueden corresponder al desvío de Vilafranca o a la costa. Se distinguen los recorridos en la clave del patrón, incluso cuando no hay parada comercial que los diferencie. La asignación de los empalmes del desvío queda pendiente de #365. Para Salou-Port Aventura se usan el cuadro de obras y la relación de enlaces de la RT1. Esta última distingue RT2 de Cercanías de la R17 regional, pese a que la ficha web titulada RT2 describe también la creación de la R17.

### Calendario regional de FGC

La [comprobación de la RL2](registro/rl2.json) conserva las dos descargas del 16/12/2026 y sus actas de selección [de las 10:41](registro/recorte-fgc-1041.json) y [de las 16:08](registro/recorte-fgc.json). La segunda edición, publicada a las 13:28, da 3.240 circulaciones en 382 días entre el 15/12/2026 y el 31/12/2027. Los 148 trenes-día en común coinciden con la edición previa, incluidos los segundos y los permisos de parada. La primera edición aporta las 40 circulaciones de los cinco días anteriores que se conservan como histórico. El inventario une las fechas por identificador de viaje tras comprobar la igualdad de recorridos, horas, calendarios comunes y estaciones. Por separado, `uv run --locked python rl2.py --union /ruta/nueva/gtfs_fgc_rl2_2026-12-16.zip` comprueba las tablas de ambos ZIP y produce el extracto de la entrega. En total hay 3.280 circulaciones en 387 días.

`uv run --locked python rl2.py` compara los calendarios. Para cotejar además la secuencia completa de horas de cada tren con los cuatro cuadros de 2026, descargar el [PDF de FGC](https://www.fgc.cat/wp-content/uploads/2026/01/horaris_tarifes_lps.pdf) aparte y pasar `--cuadro /ruta/al/documento.pdf` con `pdftotext` de Poppler disponible. Se comprueba su huella. La primera página reúne ambos sentidos. Cada fila de 18 horas corresponde al recorrido regional y las de siete al trayecto de la RL1. Se compara cada salida al minuto, conservando los segundos en los datos originales. La comparación detecta siete sábados, del 3 de julio al 14 de agosto de 2027, con salida a las 17:14 de Lleida en el GTFS. El cuadro de 2026 no acredita el verano siguiente. En la leyenda y la cabecera de la página 1 se identifican doce paradas facultativas en los dos sentidos. En el GTFS mantienen su hora. Se registra la condición en el [acta](registro/rl2.json) con los códigos de estación de FGC. El seguimiento del calendario de 2027 y de las paradas facultativas continúa en [#381](https://github.com/ebotiab/Oniel/issues/381).

### Qué estaba publicado

En la segunda fase cada acta identifica el commit, la hora, la URL base, la longitud y la huella SHA-256 de los ficheros públicos consultados. El programa comprueba las huellas contra los bytes guardados en Git. También acepta una carpeta capturada con `acta.json` y todos los ficheros. La verificación del despliegue y de la API se documenta por separado en la entrega.

En `salida/<commit>/` se generan las diferencias en ambos sentidos, las equivalencias de estaciones, los recorridos, el contraste geométrico y los errores de integridad. Se comprueba que las fichas tienen una secuencia continua, un único titular por tramo compartido y sumas por operador consistentes. El control devuelve un error ante una divergencia de huellas o de integridad. Los huecos del inventario se registran aunque no den un error de ejecución.

Para contar una porción de vía se exige una revisión del eje, servicio identificado en ambos sentidos o la comprobación específica de la oferta en un solo sentido del Pasillo Verde, y coincidencia con el trazado completo de la ficha señalada. Los tramos de iguales extremos en la red del gestor quedan fuera de lo verificado hasta resolver cada paralelo o una parte de él. La medida usa la longitud del tramo de Adif, repartida proporcionalmente al trazado proyectado en ETRS89 / UTM 30N. El tramo de FGC parte del límite con Adif y se mide sobre su geometría de servicio. La longitud del Pertús del catálogo ministerial no basta para certificar su trazado.

La columna de intervalos de la [revisión](criterios/revisiones.tsv) acota los extremos de las fichas parciales con los códigos de las dependencias del gestor. El signo `-` permite contrastar todo el eje. Unos metros de cercanía a la salida de una estación no habilitan la vía que continúa más allá del extremo revisado.

La comparación divide cada geometría en celdas de hasta 25 m. Se toma una celda entera si la distancia de su punto medio al trazado publicado más la mitad de la longitud geométrica de la celda es de 40 m o menos. Ante una celda dudosa se comprueba la misma cota en 32 partes de menos de 80 cm cada una. Se redondea hacia dentro y se cuentan solo metros completos. La sección y las posiciones inicial y final en metros permiten unir intervalos compartidos. Cada plataforma cuenta una vez en el total, con independencia del número de servicios, sentidos o fichas. Es una cota conservadora. Un hueco puede deberse a un túnel, a la representación de dos vías o a una discrepancia real. No se completa por interpolación. Las distancias por eje no se suman directamente. El mapa por sí solo tampoco acredita los horarios.

En [diez tramos de ocho corredores con iguales extremos](criterios/paralelas.tsv) se contrasta la plataforma del itinerario más allá del ancho y el nombre de la línea. Se fija primero la correspondencia de las dos secciones de Adif, el ancho en la ficha y su línea del visor. En celdas de hasta un metro se toma el punto de esa línea más próximo al centro. La distancia al centro más medio largo de la celda no puede superar los 40 m. Además, el mismo punto de la aplicación tiene que quedar al menos tres metros más lejos de la otra sección de Adif que esa cota. Se redondea hacia dentro y se descuentan extremos, intersecciones y tramos dudosos. El resultado se guarda en `paralelas.json`. Los tres metros son la separación mínima que exige este contraste entre los dos ajustes, sin atribuirles precisión topográfica. La doble vía no interviene en el recuento. Los dos accesos de València tienen referencias distintas y la sección común de los inventarios de Xàtiva y Alacant se suma una vez.

No se extrapola el resultado de las vías de Villaverde o Montijo a todo un corredor. Siguen fuera, entre otros, los accesos 010 y 050 en Atocha y los tramos de la 520 que coinciden en los extremos con la 026 y no tienen ficha de la vía convencional.

### Comprobación de servicios y pasos

El [control de puntos sin parada](pasos_sin_parada.py) conserva en `diferencias.tsv` las ocho referencias revisadas el 21 de diciembre. Comprueba en las dependencias de Adif V68 el estado y la sección, la pertenencia de esa sección a un eje, el identificador de Oniel y todos sus tramos contiguos. Contrasta las paradas de todo el calendario. Una parada incluida en los transbordos se sigue comprobando por separado. Un cambio de dependencia o de trazado devuelve el aviso a la lista sin justificar.

El paso por Villabona, los regionales de Sanabria y la salida de Fuente de Piedra no añaden paradas. Para la línea del Miño se han consultado la [nota de Adif sobre As Gándaras](https://www.adif.es/w/adif-adjudica-la-construcci%C3%B3n-de-una-v%C3%ADa-de-apartado-de-750-metros-de-longitud-en-el-apartadero-de-as-g%C3%A1ndaras-o-porri%C3%B1o-), el [anuncio de las obras de Louredo-Valos](https://www.adif.es/w/adif-impulsa-renovacion-linea-mi%C3%B1o-trabajos-simultaneos-trazado-vigo-redondela-guillarei), el [horario del Celta](https://www.cp.pt/info/documents/d/cp/comboio-celta) y el [transbordo de CP](https://www.cp.pt/info/w/transbordo-celta-2026-2027). La 816 conecta A2220 con A2240. Se conservan en el visor los 858 m entre 22200 y A2240. Se marcan aparte solo si se reconocen la curva, la salida a Tui y la vía hasta la frontera, no hay recuento en el acceso y ningún itinerario esperado pasa por la sección 068140010. La medición nacional no depende de esta clasificación.

Para comprobar un cambio antes de publicarlo se puede sustituir el acta por `--instantanea-local ../frontend/public/data`. Produce `salida/prueba-local` con un valor nulo para el commit. Este resultado no permite certificar el visor publicado.

Se necesitan una base desechable local de PostgreSQL, el código de la publicación y una importación completa de esa versión. La variable `ONIEL_DATABASE_URL` debe apuntar a esa base aislada. El cálculo de lo esperado anterior no depende de la base ni de la API. El ejemplo usa las rutas desde `inventario/`. Hay que sustituir `version` por los 12 primeros caracteres de la revisión contrastada y `acta` por la ruta de su acta.

```sh
(cd ../backend && uv run --locked oniel-data import all --no-snapshot)
psql "$ONIEL_DATABASE_URL" -XAtq -v ON_ERROR_STOP=1 -f horarios_cargados.sql > salida/viajes.jsonl
uv run --locked python contraste_horario.py --mapa "salida/$version" \
  --viajes salida/viajes.jsonl --cobertura ../frontend/public/data/coverage.json \
  --salida salida/local
```

La consulta de solo lectura toma la última edición de cada fuente, incluidas las caducadas. En `salida/local/` quedan el detalle por patrón, las diferencias a la inversa, el resumen con las huellas y las variantes por comprobar. El control compara todos los días, los horarios al segundo y los permisos de subida y bajada. Una fecha dentro de los extremos del calendario puede no tener tren. Los casos con contactos en la frontera sin parada, fuentes contradictorias o prolongaciones sin una secuencia individual completa quedan pendientes. Una coincidencia de calendarios por sí sola tampoco resuelve el trazado.

Cada paso se dirige según el sentido de circulación y se comprueba la continuidad de extremo a extremo, incluso si hay pasos intermedios sin hora. La proximidad al final de una estación puede incluir unos metros del siguiente tramo. Si las referencias forman un árbol sin alternativas, se conserva la cadena única entre las estaciones extremas, comprobando las paradas en orden. Los circuitos y las alternativas paralelas quedan pendientes de revisión. Un tren que apenas toca una línea no acredita su recorrido entero.

El contraste con la API usa el servidor local de pruebas en el puerto 8022 salvo que se indique expresamente la publicación. Se comprueban también los recuentos por operador de cada tramo de la instantánea. Para verificar producción se debe haber comprobado el despliegue según la [guía del proyecto](../docs/despliegue.md). El programa exige que coincidan la versión al comenzar y al terminar, el acta de las fichas y la cobertura completa. La comprobación de cada variante usa una fecha efectiva. Las fechas restantes se contrastan con la importación local de la misma versión. Las consultas y las huellas de respuesta quedan en el registro.

```sh
uv run --locked python verificar_servicio.py --local salida/local \
  --viajes salida/viajes.jsonl --cobertura ../frontend/public/data/coverage.json \
  --produccion --acta "$acta" --salida salida/servicios
```

Para la prueba local se omiten `--produccion` y `--acta`. Los ficheros de una prueba local no se contabilizan como evidencia de producción. El fichero de trabajo `viajes.jsonl` se queda en el directorio ignorado. Solo el resumen, los identificadores, las fechas de contraste y las huellas se guardan en el registro.

## Reutilización

Los originales y derivados mantienen las condiciones de sus editores. [El manifiesto](fuentes.json) da la autoría, la procedencia, la fecha, la licencia y las huellas. Los datos técnicos son © Administrador de infraestructuras ferroviarias. La tabla legal está basada en datos de la [Agencia Estatal Boletín Oficial del Estado](https://www.boe.es/) y la Orden FOM/710/2015 consolidada a 19 de noviembre de 2022. La versión técnica de Adif es V68, octubre de 2026.

Los horarios de Renfe Viajeros y Ferrocarrils de la Generalitat de Catalunya están bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). El recorte de [SNCF Voyageurs](https://transport.data.gouv.fr/datasets/horaires-sncf) se distribuye bajo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). La compilación de Iryo es ajena al operador, con licencia sobre la conversión y horarios de © Iryo. El original de Ouigo procede del Punto de Acceso Nacional. Los avisos y cuadros de simple consulta se citan sin redistribuirlos.

Los dos programas de extracción reciben los originales sin modificar. El primero selecciona rutas, viajes y las tablas asociadas y devuelve un informe como los de `registro/recorte-*.json`. El segundo extrae las tres tablas de la orden.

```sh
uv run --locked python recortar.py rodalies original.zip regionales.zip
uv run --locked python recortar.py fgc original-fgc.zip regionales-fgc.zip
uv run --locked python recortar.py sncf original-sncf.zip internacionales.zip
uv run --locked python ministerio.py orden.html catalogo.tsv
```

### La sección internacional del Pertús

La estimación cartográfica del interior del túnel utiliza el trazado oriental del ICGC y el límite del IGN. La comparación reconoce la referencia de frontera y exige la geometría y los pasos completos. Un acta sin la nueva ficha conserva sus metros pendientes. Se comprueba el horario comercial de la estación contigua de Perpiñán (87374, UIC 87784009), en ambos sentidos, y se usa como referencia temporal exterior para la huella del servicio. No se asigna a la frontera una hora de llegada o de salida. Las consultas de la API cotejan también las restantes paradas francesas y sus condiciones comerciales sin exigir que existan como nodos en el mapa.

El [acta del 16 de diciembre](registro/86c9d67.json) corresponde a la [primera ampliación física](https://github.com/ebotiab/Oniel/pull/382). La [sexta medición](registro/revision-6/resumen.json) pasa de [7.178,524 km](registro/revision-6/inicio.json) a 7.198,324 km, un aumento de 19,8 km. El [contraste de seis fechas](registro/86c9d67/pertus.json) verifica la continuidad de identificadores y horas en los tres tramos a partir de Figueres. La conciliación de la 050 completa sigue en [#379](https://github.com/ebotiab/Oniel/issues/379). Se guardan también las [posiciones de los refuerzos y desvíos de diciembre](registro/revision-6/observaciones.tsv), con la hora de consulta y la del emisor por separado.

## Revisión de La Sagrera y los dos accesos de Portbou

La [séptima medición](registro/revision-7/resumen.json) vuelve a comparar [el mismo punto de partida](registro/revision-7/inicio.json) y la versión de la PR #382. Se contrastan 7.179,508 y 7.199,308 km respectivamente. En ambos cortes se reconocen otros 984 m que el visor ya mostraba. La ampliación publicada sigue siendo de 19,8 km. El [inventario de ejes](registro/revision-7/ejes.tsv) contiene 118, con 1,149 km más de objetivo provisional por el acceso de la vía de ancho estándar de Portbou. Los datos no fijan todavía el denominador nacional.

### La Sagrera

[Adif AV](https://barcelonasagrera.com/wp-content/uploads/2025/03/03-23-Los-trenes-de-alta-velocidad-circulan-desde-este-domingo-por-el-interior-de-la-futura-estacion-de-La-Sagrera-Adif-AV-Adif.pdf) confirmó el paso al interior del lado de Sant Martí de Provençals el 23/03/2025. El [Ministerio](https://barcelonasagrera.com/wp-content/uploads/2026/10/261022-np-cataluna-obras-la-sagrera.pdf) distingue las tres vías en uso de las cinco en pruebas a 22/10/2026. La estación no se añade como parada. La V68 aún sigue el desvío que se veía a cielo abierto. El [ortofotomapa de 2025 del ICGC](originales/icgc-sagrera_2026-12-16.jpg) permite situar la cubierta. Su licencia es CC BY 4.0. El recorte abarca las coordenadas 432348–432948 E y 4585248–4586448 N, EPSG:25831, con un metro por píxel.

[El control del trazado](sagrera.py) coteja cinco cortes de la cubierta con los ejes 1313001772 y 1370889426 de © OpenStreetMap contributors (ODbL 1.0, [atribución](https://www.openstreetmap.org/copyright)), descargados directamente el 16/12. Se toma la vía 1, que discurre por la mitad de Sant Martí y figura en servicio desde la [edición del 23/03/2025](https://www.openstreetmap.org/way/1313001772/history). El contraste se refiere a la posición del recorrido dentro del edificio. La foto aérea no permite medir los carriles bajo la cubierta. Se enlaza la vía 1 con el gestor a menos de tres metros y se divide a la altura de 04320, conservando las longitudes de 6.691 y 12.813 m de Adif. El lector comprueba los empalmes antes de aceptar la sustitución del trazado lateral. Se comparan, por separado, la geometría del inventario y los ficheros de producción, con el margen habitual de 40 m.

Al norte de Girona quedan 835 m por revisar en 120500290. El enlace FFCC_TR170000000445 del IGR-RT del IGN coincide con la geometría de Adif con un margen de 0,5 m. El modelo físico del IGN 1.9 lo identifica como tramo troncal. Es una coincidencia de referencias cartográficas y no acredita una segunda medición del eje bajo tierra.

### Portbou

[El contraste de Portbou](portbou.py) parte de dos relaciones ferroviarias y de las doce relaciones de tren TER de [OpenStreetMap](https://www.openstreetmap.org/copyright) correspondientes a las vías de acceso. Los ficheros conservan las vías, los nodos y la parte local de las relaciones, bajo ODbL 1.0. Las dos referencias se cortan en la intersección con el límite de primer orden del IGN, sin convertirlo en una estación ni atribuirle una hora. La huella horaria esperada de los TER usa la hora de Cerbère como referencia exterior. La R11 sigue pendiente de comprobación.

- En la R11 se toma la dependencia de Portbou 79315 y la frontera C7931. Los 1.198 m de referencia son los del tramo 022700155 de Adif. Se miden 1.146 m en el acceso al andén por la vía de ancho ibérico.
- En los TER se usan 79315 y el identificador de inventario SNCF-portbou. El tramo de la 677000 mide 1.149 m en planta en EPSG:25831, desde el punto de parada 8036345988 hasta el límite del IGN. [SNCF Réseau](https://ressources.data.sncf.com/explore/dataset/fichier-de-formes-des-voies-du-reseau-ferre-national/) distingue las vías UNIQUE y E en el túnel. Sus geometrías de vía terminan cerca de la frontera y la de línea acaba a más de 300 m de la estación. Se conservan las referencias de ancho estándar, velocidad y electrificación del gestor junto a los originales. Las ediciones de estos catálogos corresponden a 2020 y 2022.
- Para evitar confusiones entre los dos itinerarios, separados por pocos metros, la validación rechaza una asignación de la R11 a la 677000 y del TER a la 270. Los 33 viajes del recorte de SNCF, 2.298 trenes-día en ambos sentidos, generan dos patrones de servicio en el tramo español. Se mantienen pendientes la correspondencia con los números de vuelta en la R11 y el contraste de ambos anchos con el visor.

Se han registrado los autores, las descargas, las huellas SHA-256 y las [condiciones de uso de cada original](fuentes.json). Para repetir la comprobación, ejecutar los [pasos de conciliación](#cómo-repetir-el-contraste) con el acta de [86c9d67](registro/86c9d67.json). Los nuevos trazados se obtienen directamente de las fuentes, sin consultar los resultados del visor.

### Preparación de varios accesos de un corredor

Una vez construido el inventario independiente, se puede organizar el trabajo por [familias de trenes y enlaces](criterios/familias.tsv). La secuencia de tramos sale siempre de los criterios de itinerario y de las referencias originales. La medición del visor sirve únicamente para distinguir qué falta contrastar.

```sh
PYTHONPATH=../backend/src uv run --locked python preparacion.py --ejes registro/revision-8/ejes.tsv
```

[El primer ensayo](registro/preparacion-1/resumen.json) distribuye los 60 ejes sin coincidencia en [40 propuestas de trabajo](registro/preparacion-1/familias.tsv). Se cuentan una sola vez dentro de cada grupo los tramos comunes y los trenes que entran y salen por la misma vía, como los regionales que invierten la marcha en Tortosa. Los [resultados por eje](registro/preparacion-1/ensayo-por-eje.json) conservan por separado ambos sentidos. No se deben sumar las filas para obtener kilómetros nacionales.

La prueba llama al lector de tramos del proyecto y coteja los vértices en ambos sentidos, la longitud y los empalmes. Hay 55 lecturas correctas entre los 60 ejes sin coincidencia. Se apartan las referencias de otros gestores y las discontinuidades. Una lectura correcta no acredita un itinerario comercial ni publica una línea. Hay que revisar las paralelas, servicios suspendidos, terminales, pasos sin parada, fuentes de atributos y horarios, y verificar luego el resultado real. La salida avisa si aparecen ejes nuevos sin agrupar o se repiten identificadores.

### Acceso de Villaverde y final de la 522

En la [revisión 8](registro/revision-8/resumen.json) se aplican las mismas referencias en el arranque y en el corte actual. [El control de accesos](accesos.py) comprueba las relaciones 18368327 y 18369030 y las vías de ancho ibérico de la 300 y de la 500. Los extractos de © OpenStreetMap contributors ([ODbL 1.0](https://www.openstreetmap.org/copyright)) conservan las pertenencias y las coordenadas, sin datos de los colaboradores. Quedan anotadas las descargas, versiones y huellas en [fuentes.json](fuentes.json). No se emplean para construir los servicios esperados.

Entre Planetario y Villaverde Bajo hay dos pares de tramos con los mismos extremos. Se comparan con las dos plataformas dibujadas y con la identificación externa de cada vía. La distancia máxima de las 1.001 muestras al eje del mismo número no llega a 10 cm en los cuatro casos. La mediana a la otra línea de OpenStreetMap supera cinco metros y a la otra plataforma de Oniel supera ocho. Los trazados no comparten ningún intervalo de longitud positiva. Los [resultados](registro/revision-8/villaverde.json) distinguen las dos plataformas. Dentro de cada una se cuenta una sola vez la doble vía. Cada sección se mide contra su propia ficha, sin buscar en la paralela un mejor ajuste. Continúa aplicándose el margen de 40 metros sobre la referencia del gestor.

En la 522 se distingue la parada de viajeros de Ciudad Real de la topera sobre la vía [217841988](https://www.openstreetmap.org/way/217841988). La [Federación Castellano Manchega de Amigos del Ferrocarril](https://fcmaf.es/Ferrocarriles/522.htm) publica 164 metros entre ambas según sus puntos kilométricos. El nodo de parada 9421330545 queda a 0,1 m del trazado de Adif. La parte de la polilínea hasta el final mide 157,5 m, y la vía a su propia topera, 173,4 m. La proyección de la parada prorratea los 2.557 m oficiales en 2.394 m de viajeros y 163 m de fondo de vía. La segunda parte se conserva en [el catálogo](registro/revision-8/tramos.tsv) fuera del itinerario comercial. Se corrige el objetivo de los dos cortes en esos 163 m. De ellos había 88 m en el numerador anterior.

En conjunto se acreditan en ambos cortes otros 7.352 m netos que ya estaban en el visor. Al inicio se observan [27 coincidencias en la importación aislada](registro/revision-8/horarios-inicio.json). El [acta pública de horarios de entonces](registro/a2f9650/servicios.json) cubría 14. Los resultados locales adicionales no se presentan como verificados en producción. La verificación de servicios exige en cada tramo el ámbito completo del patrón, incluso cuando es compartido con otro grupo.

### Comprobación del túnel de Girona y el acceso de L'Hospitalet

La [revisión 9](registro/revision-9/resumen.json) cruza con la versión [42ccde5](registro/42ccde5.json) los mismos 118 ejes del inicio. La 050 de Sants a Llers suma 131.355 m de referencia. Los 835 m que quedaban sin acreditar ya coinciden con el trazado publicado. Se mantienen los mismos extremos, el margen de 40 m, los patrones y el [cálculo del punto de partida](registro/revision-9/inicio.json). El [contraste de servicios](registro/42ccde5/servicios.json) añade seis patrones entre ambos controles, hasta 48 con horario comprobado. El recuento geográfico de 53 exige trazado y códigos, y mantiene a la vista las cinco incidencias del [contraste local](registro/42ccde5/cotejo-local.tsv).

Las [observaciones de Renfe](registro/revision-9/observaciones.tsv) del 16 de diciembre permiten seguir el 17050 por Castellbisbal, El Papiol, Molins de Rei y L'Hospitalet hasta Sants. En el enlace de L'Hospitalet las dos ramas quedan inicialmente a menos de 10 m. Las posiciones recibidas a las 17:50, 17:51 y 17:52 se sitúan en 022760200 sin ninguna otra dentro del margen. En la playa de vías vuelve a haber varias candidatas, incluida la de otro ancho. Se conserva la hora de consulta separada del sello de la cabecera y del identificador de la edición de viaje. Se acredita el acceso de este tren este día. El resto de los desvíos requiere contraste propio.

### Preparación de varios corredores a la vez

A partir de la [revisión 9](registro/revision-9/ejes.tsv), el mismo comando de preparación, con `--ejes registro/revision-9/ejes.tsv`, separa los [nodos en orden de marcha](registro/preparacion-2/nodos.tsv), los [pares de paradas en los accesos](registro/preparacion-2/salidas.tsv) y los [trenes que pasan de largo](registro/preparacion-2/sin-parada.tsv). En los 60 ejes sin coincidencia hay 712 apariciones de nodos, 165 pares de paradas de enlace y 58 pares de eje y patrón sin parada. Una estación compartida puede figurar varias veces. Las inversiones se identifican solo entre dos pasos consecutivos por el mismo tramo en sentidos contrarios. Se conservan las secuencias de los patrones y sus excepciones en el inventario de partida.

Para los 48 ejes con lectura de Adif en ambos sentidos y sin coincidencia de extremos con otra vía, se adelanta la [selección de partes del trazado](registro/preparacion-2/partes.json). Son propuestas pendientes de revisar y añadir a las fichas. Ni el sentido de una aguja ni los atributos, los trenes o los kilómetros de producción se dan por buenos con esta operación. Los [12 restantes](registro/preparacion-2/resumen.json) necesitan revisar geometrías, gestores o vías paralelas. El resto de los datos procede de las mismas [fuentes fechadas](fuentes.json) que la revisión 9.

El cotejo de horarios admite más de una pasada solo si coinciden el sentido de cada una, su orden en el tramo y la inversión con parada exigida por el patrón. Se exige un camino único en la red comprobada. Los recuentos se mantienen por tren y día de salida. El lector SQL conserva la comparación anterior a la migración de las pasadas.

## La RL2 y los códigos ajenos a Adif

Los gestores agrupan los andenes por estación. Para la RL2, la parada LE es Lleida-Pirineus (78400). Las otras 17 conservan su código con el prefijo `FGC-`. El cruce con los identificadores de Oniel en `criterios/paradas.tsv` se usa solo en la fase de contraste. Cada estación tiene que quedar a menos de 100 m de su posición en la fuente, sin otro código de Adif, y formar parte de la secuencia que recorre el tren. Los horarios se cotejan por el identificador original del viaje y se verifica aparte su rótulo, que contiene la línea y la hora de salida, también en verano. Se conservan los segundos de las paradas facultativas.


### Regional Raiano, frontera con Portugal

El [GTFS oficial de CP](https://publico.cp.pt/gtfs/gtfs.zip), con condiciones de acceso en la [ficha 176 del IMT](https://nap-portugal.imt-ip.pt/nap/multimodalsupplydetail/176), da las dos rutas, los cuatro trenes, los 364 días y las horas de Elvas, incluidos los segundos. El código 71_37606 de Badajoz figura en el identificador de las rutas. Faltan sus horas en la tabla de paradas. Se contrastan en la primera página de la [Linha do Leste](https://www.cp.pt/info/documents/d/cp/comboios-regionais-linha-leste-badajoz?download=true), vigente desde el 13/12/2026. El 481 y el 485 llegan a Badajoz a las 12:55 y 17:31. El 482 y el 486 salen a las 14:09 y 19:41, en hora peninsular española.

La [página del Raiano](https://www.cp.pt/info/pt/raiano) lleva al mismo cuadro fechado. Su tabla sin fecha mezcla husos y conserva llegadas uno y cinco minutos anteriores. Para el 485 muestra además el paso por Elvas cuatro minutos antes del que confirman el GTFS y el cuadro. Se sigue el cuadro fechado que concuerda con el GTFS en ambos sentidos. La prueba de Badajoz emplea la hora española del cuadro. La de Elvas conserva los segundos del GTFS y transforma cada fecha de Europe/Lisbon a Europe/Madrid. Las dos salidas de Badajoz concuerdan tras esta conversión.

Los [hechos contrastados](criterios/raiano.tsv) se comprueban con `uv run --locked python raiano.py /ruta/gtfs.zip /ruta/horario.pdf`. Se verifican las huellas antes de leer las fuentes y el calendario completo con sus excepciones. [Resultado para las 1.456 circulaciones](registro/raiano.json). Para contrastar los dos sentidos con lo publicado se conserva la parada contigua de Elvas como referencia horaria. La vía que se mide es exclusivamente la de Adif entre 37606 y 37610, tramo 045080010, de 5.322 m. El límite carece de parada y hora contractual.

Se reproduce la selección con `python recorte_cp.py gtfs.zip linha-do-leste.pdf seleccion.zip`. El destino debe ser nuevo. Se contrastan antes las dos huellas, los días de circulación y las horas de ambos lados. Se guardan los cuatro trenes con las dos estaciones contiguas a la frontera y la cabecera de Entroncamento para que la ficha identifique el origen o destino real del tren. Se expresan las horas en el huso de Madrid y se conservan los permisos de subida y bajada. Se omiten las paradas interiores de Portugal. El código 37610 identifica el extremo del tramo en el inventario. No se incorpora a la tabla de paradas de los trenes.

El 17 de diciembre a las 04:09 se ha vuelto a descargar la oferta de CP. Han cambiado `calendar.txt`, `trips.txt` y `stop_times.txt` desde la [comprobación anterior](registro/raiano-2026-12-16.json). El cuadro oficial de Badajoz conserva la misma huella. Al volver a extraer 481, 482, 485 y 486, la [selección actual](registro/raiano.json) coincide byte a byte con la publicada, con 1.456 trenes-día hasta el 11 de diciembre de 2027. El GTFS de CP sigue sin incluir Vigo.

### Comprobaciones de la tarde del 16 de diciembre

- Con `uv run python ediciones_sncf.py sncf-2026-12-16-2209` se comparan los dos recortes del día por fecha, número, producto, ruta, paradas, horas y permisos. [Resultado](registro/sncf-2026-12-16-2209.json). Las dos ediciones cubren del 16 de diciembre al 31 de mayo con 2.952 circulaciones idénticas. Se mantiene el recorte anterior en la aplicación porque también permite consultar el 15 de diciembre.
- El control de posiciones calcula la distancia a la geometría de Adif y recoge todos los ejes a 10 m o menos. Las [observaciones del 17056](registro/desvios-2026-12-16-2228.tsv) a las 22:25, 22:26 y 22:27 de Madrid lo sitúan en 022760200. En L’Hospitalet y dentro de Barcelona-Sants hay otras vías a menos de 10 m. Esas observaciones por sí solas no distinguen el itinerario. La cabecera de posiciones indica aproximadamente una hora menos que la hora de consulta y la cabecera del parte de incidencias. Se conservan las dos horas de origen, sin corregir los ficheros. El paso observado solo permite confirmar ese tren del día 16.

### Cotejo por fecha

Cuando la API incluya la consulta de varias fichas de [#408](https://github.com/ebotiab/Oniel/issues/408), se puede añadir `--por-fecha` a la orden de `verificar_servicio.py`. Es opcional. Mantiene la fecha asignada a cada variante y las compara en el mismo orden, en grupos de hasta 20 trenes por día. La comprobación se detiene ante viajes ausentes, una lista incompleta o un cambio de orden. La huella de cada grupo corresponde al cuerpo de la respuesta y la de cada ficha al objeto JSON compacto en UTF-8.

Las [574 huellas del ensayo local con la RL2](registro/ensayo-408/consultas.tsv) coinciden con las [574 obtenidas por separado de la API](registro/dc74944/consultas.tsv). Para repetir la comparación desde este directorio se pueden omitir las horas de consulta con `diff <(cut -f1-6,8- registro/dc74944/consultas.tsv) <(cut -f1-6,8- registro/ensayo-408/consultas.tsv)` en Bash. [Solicitudes de prueba](registro/ensayo-408/grupos-de-consulta.json).

### La parada de Cádiz y el extremo del tramo 044000350

El [tramo de Adif](https://www.arcgis.com/home/item.html?id=4ec7c0fb3cab42b0b488d65e65eeb7aa) de la línea 400 tiene 4.174 m según el catálogo. Al proyectarlo en EPSG:25830 mide 4.350,6 m en planta. El extremo de la polilínea cae en la nave antigua. En el [recorte del PNOA de máxima actualidad](originales/pnoa-cadiz-400_2026-12-16.jpg), con origen de imagen en la esquina superior izquierda, cae en la columna 153 y la fila 187. La fotografía muestra dos naves separadas. No identifica los carriles bajo cubierta. Ortofoto PNOA máxima actualidad CC-BY 4.0 scne.es, consultada el 16/12/2026.

Las seis posiciones de parada de [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), de la [vía 1](https://www.openstreetmap.org/way/756887179) a la [vía 6](https://www.openstreetmap.org/way/155009855), permiten identificar el otro edificio. En la vía 4 la parada está en (524, 600) y el tope en (408, 454). [La comprobación](accesos.py) exige seis posiciones de tren, ancho ibérico y seis topes más allá, y comprueba la pertenencia de los ejes con referencia de línea. Las seis proyecciones difieren menos de un metro. Se usa la mediana de las progresivas como extremo comercial, antes de leer los documentos de la aplicación. Las vías de andén se cuentan una vez.

Se mantiene la longitud de Adif por prorrateo. Quedan 3.962 m en el itinerario de viajeros y 212 m de la polilínea después de la parada. Se conserva la diferencia en el catálogo bajo `fondo-400`. Quedan fuera de ambos numeradores 35 m que coincidían después del extremo de viajeros. Esta revisión permite contrastar doce patrones de Sevilla-Santa Justa a Cádiz y a la inversa que dependían de este tramo. La comprobación de horarios se hace aparte.

### La 024 entre las líneas de alta velocidad 040 y 010

El [reglamento de Adif Alta Velocidad](https://www.boe.es/buscar/doc.php?id=BOE-A-2025-23895) identifica la conexión para el recorrido sin paso por Madrid. El inventario conserva los 5.665 m de 130240010 como una única plataforma desde B0903 a A6000. Se examinan las paradas consecutivas de Cuenca y Ciudad Real en los dos sentidos y el enlace con las líneas contiguas. Los pasos previstos durante las interrupciones se comprueban por separado. La publicación de la conexión no completa por sí sola el contraste de los ejes de Sevilla y Valencia.

### Puntos de paso sin parada comercial regional

Para reproducir el contraste de #364 se usa la edición mixta de Renfe identificada por su SHA-256 en `fuentes.json` bajo la clave `rodalies`. El fichero también contiene trenes ajenos a Cataluña. Se examina cada servicio, sus excepciones y los permisos de subida o bajada. El mismo control detecta si alguno de los horarios de Oniel, incluso del histórico, tiene parada comercial en estos puntos.

```sh
uv run --locked python referencias.py /ruta/al/mixto.zip > salida/referencias.json
```

Entre el 16/12/2026 y el 14/01/2027, Orduña (13100) tiene 2.280 paradas de C3. El Barrial (10010) y Majadahonda (10007) tienen cada una 1.987 de C7 y 3.965 de C10. No se importan esos horarios. Las vías las utilizan otros trenes. Orduña delimita la vía única y la doble. Los tres tramos de Pozuelo a Las Rozas permiten mantener los atributos individuales y agrupar el corte entre estaciones. Si cambia el fichero, aparece otra línea o se incorpora una nueva parada comercial al conjunto de Oniel, el programa exige revisar el resultado.

### El túnel de Aragó y el andén de Sants

El eje 200-centre de #414 toma los tres tramos de la línea 200 de Adif hasta Barcelona-Estació de França. Los dos intervalos de 022000570 comparten identificador con el itinerario hacia Girona. No se suman dos veces. El ramal de Glòries recorre 022000575 y 022000585, otros 4.070 m según el gestor. Se comprueba aparte la dirección de la bifurcación B7181, que no admite girar directamente de la terminal hacia El Clot.

El origen del 022000570 en el catálogo de Adif no coincide con el lugar de la parada en el andén. Las relaciones [5913127](https://www.openstreetmap.org/relation/5913127) y [6021916](https://www.openstreetmap.org/relation/6021916) de los colaboradores de OpenStreetMap (ODbL 1.0) coinciden en la [parada de la vía 13](https://www.openstreetmap.org/node/1305698373). En el [contraste](cotejo.py) se permite atribuir al andén el extremo publicado desde Vilanova solo cuando ese tramo y el de Passeig de Gràcia alcanzan el punto de parada y se tocan con un error máximo de un metro. Se utiliza exclusivamente la parte entre la proyección del origen oficial y la parada, de menos de 60 m. Se conserva el límite de 40 m respecto al trazado publicado. En la versión anterior las curvas no se tocan y se mantienen sin acreditar los seis metros iniciales. Las pruebas cubren los dos casos y rechazan el uso de la posición de las vías de alta velocidad en lugar de la parada de la vía 13.

### Paso nocturno por L’Hospitalet

El [contraste de los regionales](registro/desvios-2026-12-17-0013.tsv) conserva la hora de consulta, la cabecera del emisor o la época de la posición archivada, y todos los tramos a diez metros. El tren 18096 que salió el 16 de diciembre de València cruza la medianoche. A las 00:09 y 00:10 del día 17 hay varios accesos posibles. A las 00:11 y 00:12 solo aparece la 276 (022760200), a 0,1 m en los dos casos. A las 00:13 vuelven a confluir las vías. El campo de próxima parada no determina el itinerario.

Para los días anteriores se usa también el [archivo de renfe-tracker](https://github.com/EdenRochmanSharabi/renfe-tracker/blob/c8b5cdee115e9f587f3c010facaec4dfb58cac79/README.md) de datos abiertos de Renfe Viajeros (CC BY 4.0). Es una copia de terceros. De cada captura se conserva el campo `f` y las ocho primeras columnas de `tr` del tren estudiado. Las huellas del original y de la selección figuran en [fuentes.json](fuentes.json). La hora del nombre de archivo está en UTC. Se contrasta la época de la columna octava con el horario de salida en Madrid. La 276 queda identificada en el 17050 del 15 y en el 18096 del 15 al pasar la medianoche. La posición del 15032 del 16 a las 13:45 deja otras dos vías a menos de diez metros y no se acepta por sí sola.

`control.py` regenera las observaciones. Para este corte se filtran por los ocho números de `VILAFRANCA` en `posiciones.py`. Ninguna posición extiende el horario ni prueba por sí sola el paso de otro tren u otra fecha.

### Cambios de Renfe del 17 de diciembre

El [contraste de las ediciones del 16 y del 17](registro/ediciones-renfe-2026-12-17.json) comprueba los calendarios, las excepciones y todas las paradas antes de reunir las ofertas solapadas de un tren. Se compara por número y fecha de salida, producto, segundos y permisos de subida y bajada. Se conserva la multiplicidad de los fragmentos. Un cambio de identificador de viaje por sí solo no modifica la comparación. Las 206 altas, 136 bajas y 283 modificaciones son diferencias en la oferta original. Las bajas anteriores al 17 van separadas y se conserva el histórico. El primer y el último día presentes en el ZIP no garantizan una oferta diaria completa entre ellos.

Para repetirlo desde el inventario se usa el ZIP oficial fechado de [#422](https://github.com/ebotiab/Oniel/issues/422) con la huella de la segunda edición del informe.

```sh
uv run --locked python ediciones_renfe.py \
  ../backend/data/raw/renfe/google_transit_av_ld_md_2026-12-16.zip \
  ../backend/data/raw/renfe/google_transit_av_ld_md_2026-12-17.zip \
  --desde 2026-12-17
```

### Contraste conjunto de posiciones del 15 y 16 de diciembre

El [primer contraste](registro/posiciones-15-16/resumen.json) usa los patrones de la revisión 18. Se puede repetir desde esa versión de los criterios, después de ejecutar `control.py`, con `uv run --locked python barrido.py`. Cada revisión posterior puede dar otras discrepancias al cambiar las asignaciones. El informe conserva la huella de los patrones. Las cuatro [copias fechadas y verificadas](originales/posiciones-2026-12-15-16/fuentes.json) son de Renfe Viajeros, CC BY 4.0, mediante el [archivo de renfe-tracker](https://github.com/EdenRochmanSharabi/renfe-tracker/blob/c8b5cdee115e9f587f3c010facaec4dfb58cac79/README.md). Son muestras de terceros cada cinco minutos, comprimidas aquí sin cambiar el contenido. La hora de consulta del archivo se convierte de UTC a Madrid y puede diferir del momento en que el tren comunicó la posición.

Se comprueban 52.214 observaciones únicas. Para el cruce automático se exige el mismo número, fecha del calendario, sentido, origen y destino comerciales de un único patrón de Renfe dentro del ámbito. Se aparta la madrugada antes de las tres porque puede corresponder al día anterior. También se separan las capturas sin itinerario, las que quedan fuera del margen de diez metros y las cercanas a varios tramos del catálogo. El [detalle](registro/posiciones-15-16/por-revisar.tsv) contiene 1.109 puntos sobre una sección distinta de las previstas. Otras 29.407 posiciones caen sobre una sección prevista, sin demostrar que la recorran en toda su longitud.

En el [resumen por tramo](registro/posiciones-15-16/por-tramo.tsv) aparecen 191 secciones que conviene revisar, 46 ausentes de los itinerarios provisionales. Hay 18 de esas 46 con observaciones de al menos dos números diferentes a 100 m o más de ambos extremos, medidos a lo largo del eje. Sirve para priorizar la consulta de esquemas y avisos. Las posiciones pueden ser repetidas, estar ajustadas a un eje o corresponder a un desvío temporal. Ninguna da de alta un tramo ni aporta kilómetros por sí sola.

Un caso es la línea 702. Para el 16 se reconocen seis observaciones de cinco números entre Grisén y Cabañas, tres números en un sentido y dos en el inverso. Es motivo para revisar el itinerario provisional por Casetas de esos trenes. La posición dentro de la 702 no resuelve la ubicación de las agujas respecto a los andenes de [Grisén, #310](https://github.com/ebotiab/Oniel/issues/310).

### Por Vilafranca durante las obras de Castelldefels

En la [revisión 19](registro/revision-19/vilafranca.tsv) se separan la salida del tren y el día en que pasa por L’Hospitalet. Se comparan una a una las 56 circulaciones de los ocho trenes del 15 al 21 de diciembre. Entre Sant Vicenç de Calders y L’Hospitalet coinciden los seis tramos publicados y las doce secciones de la 240, incluidos los 93 m del andén común en Sant Vicenç. Se cuentan una sola vez 70.979 m de la referencia de Adif.

La [relación de pasos observados](criterios/pasos-hospitalet.tsv) atribuye a la 276 los días y sentidos que tienen respaldo. Del 15 al 18 se identificaron doce pasos hacia Sants. El 15032 del 19 y los trenes 15032, 17050, 17056 y 18096 con salida el 20 siguieron esa misma ruta. El 18093 del 20 fue desde Sants hacia L’Hospitalet. Se cuenta una sola vez la sección 022760200 de 3.964 m. En ese corte quedaban 38 de los 56 accesos por comprobar en [#365](https://github.com/ebotiab/Oniel/issues/365). El 18096 cruza la medianoche.

Para los seis viajes con salida el 19 y el 20 se conservan 32 capturas de Renfe. El 17056 del día 20 se comprueba con cuatro posiciones antes de medianoche. Las dos siguientes, del mismo viaje y ya del día 21, confirman el sentido sin imputar otra circulación. Para la salida del 18096 del día 20 hay tres posiciones después de medianoche. El [control de dirección](test_vilafranca.py) contrasta todas con la geometría de Adif. Cada posición está a menos de un metro del eje y no hay otra sección a diez metros. Las tres consultas del 18093 entre las 09:59:05 y las 09:59:53 de Madrid avanzan unos 740 m hacia L’Hospitalet. La cabecera de Renfe lleva una hora menos y el indicador de próxima parada todavía menciona Vilanova. Se usa el plan de transporte para determinar las paradas y la proyección espacial para distinguir los accesos. La hora de consulta no sustituye al horario comercial.

El [archivo de Valfiguer](https://trenes.valfiguer.com/datos) añade 28 posiciones de cuatro llegadas más hacia Sants. El 15032 del día 16 aporta dos puntos que avanzan 128 m. El 17050 y el 17056 del 19 aportan nueve y diez. El 18096 con salida el 19 aporta siete entre las 00:08:44 y las 00:10:29 del día 20. En la consulta del 21 quedaban acreditados 22 accesos y pendientes 34.

Se parte de los [datos archivados](originales/posiciones-hospitalet/fuentes.json) los días 16, 19 y 20 de diciembre. Se conserva la secuencia completa de 5.976 registros de los cuatro números y el desglose por fichero, con las huellas tanto del original como del extracto. Para reproducirlo, descargar los tres archivos en una carpeta con el nombre `AAAAMMDD.csv.gz` y ejecutar `historial_renfe.extraer(carpeta, destino, hospitalet.FICHERO, hospitalet.NUMEROS, hospitalet.DIAS, "2026-12-21")` con dos rutas de tipo `Path`, la segunda nueva. `control.py` coteja el viaje, la fecha de recepción en Madrid, el orden de las horas de cabecera y el avance hacia Sants. Valfiguer marca la corrección del reloj de cabecera. No se aplica una segunda corrección. Cada punto aceptado queda a menos de un metro del eje y a más de diez metros de las otras secciones. Se conservan las observaciones directas de los días ya comprobados sin duplicar la circulación.

Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer).

Otra [extracción de Valfiguer](originales/posiciones-hospitalet-21/fuentes.json), consultada el 22, aporta 41 posiciones de los trenes con salida el 21. El 18093 salió de Sants hacia L’Hospitalet. El 15032, el 17050, el 17056 y el 18096 circularon hacia Sants. El fichero del día 21 está dividido por días UTC. Las cinco posiciones del 18096 corresponden al 22 en Madrid entre las 00:04:16 y las 00:05:16. Renfe cambió el identificador de ese tren al cruzar la medianoche. Las cinco posiciones tienen el nuevo identificador y cuentan para una sola salida del 21. Se conservan ambos relojes y se comprueba cada dirección. Hay 27 de 56 accesos confirmados. Los otros 29 siguen en estudio. Quedan comprobadas las siete salidas del 17050 y las siete del 18096 sin extrapolar a otros trenes.

Para repetir la extracción del archivo UTC del 21 se usa `historial_renfe.extraer(carpeta, destino, hospitalet.FICHERO_21, hospitalet.NUMEROS_21, [hospitalet.DIA_21], "2026-12-22")`. El lector controla la fecha UTC del fichero antes de asignar el día de salida en Madrid. Se aplica la misma atribución y licencia de Renfe Data y Valfiguer.

### Trenes por Haro después de los cortes de 2026

El [aviso de Adif](https://www.adif.es/w/obras-miranda-de-ebro-logrono?redirect=%2Fviajeros%2Favisos) y el [calendario revisado de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/noviembre/autobuses-logronyo-miranda-de-ebro) coinciden en los fines de semana del 21 y 22 de noviembre y del 12 y 13 de diciembre. La [nota inicial](https://grupo.renfe.com/es/es/sala-de-prensa/noticias/2025/11/renfe-programa-300-autobuses-por-obras-entre-logrono-miranda-de-ebro) también mencionaba el 28 y 29 de noviembre.

El [extracto de ocho días](originales/posiciones-haro/fuentes.json) conserva las filas de los trenes 00437 y 00438. El 23 de noviembre y el 14 de diciembre las posiciones recorren en ambos sentidos las secciones 017000080, 017000090 y 017000100 de la línea 700. Las mismas tres secciones se comprueban hacia Miranda el día 28 y hacia Logroño el 29 de noviembre. En los cuatro días de corte no se han encontrado posiciones interiores que contradigan el aviso. La ausencia de posiciones por sí sola no acredita una interrupción.

Desde este directorio, `uv run --locked python haro.py` comprueba el movimiento por los tres tramos y devuelve seis muestras por viaje. Se exige más de un kilómetro y medio hasta cada extremo del tramo y menos de dos metros al eje V68. Las marcas de recepción y de la cabecera se separan como máximo 20 segundos. Los tres identificadores de viaje que comparten posición no se cuentan por separado. Se toma el que lleva un 1 tras el número de tren y la fecha local. Se comparan la primera y la última posición de cada tramo, en orden y en un máximo de 90 minutos. Las muestras prueban el regreso del servicio en esos días, sin fijar una hora de reapertura ni el fin de las obras.

Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer).

### Transbordos por Haro

El programa `uv run python autobuses_haro.py` lee las ediciones oficiales de Renfe de los días 8, 12 y 17 de noviembre. Se cotejan sus huellas, calendarios, excepciones, paradas, horas y trenes de enlace con el [aviso de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/noviembre/autobuses-logronyo-miranda-de-ebro), consultado el 21 de diciembre de 2026. La [comprobación de las posiciones](registro/haro-729/README.md) permite distinguir el fin de semana del 28 y 29 de noviembre.

En las tres ediciones coinciden las 20 ofertas de los días 21 y 22 de noviembre y 12 y 13 de diciembre. Las plazas 37437 y 37438 usan el mismo tren que el 00437 y el 00438 entre Logroño y Zaragoza. Son doce circulaciones de tren sobre los cuatro días una vez excluidos los autobuses. El día 13 se coteja en los ficheros antiguos pero queda fuera del recuento en producción porque la siguiente edición no acredita esos servicios. No se suplen sus horarios con los antiguos ni se añaden al periodo vigente.

Fuente: Renfe Data (data.renfe.com), CC BY 4.0. El registro conserva las horas de los ficheros de cada fecha, incluso cuando difieren de las horas orientativas del anuncio.


### Cambio de edición nacional del 17 de diciembre

La [revisión 20](registro/revision-20/servicios.tsv) se prepara con las dos ediciones de Renfe y los calendarios completos de los demás operadores. El [cotejo de las dos descargas](registro/ediciones-renfe-2026-12-17.json) detecta 625 pares de número y fecha que cambian desde el 17. Para las fechas anteriores se usa la edición del 16. El fichero nuevo conserva solo parte de los días 13 al 16. Sustituir el anterior en esas fechas dejaría fuera 1.598 pares. La regla se aplica al construir la oferta esperada, antes de leer el visor.

El 15639 sale de Cervera a las 19:17. Coinciden los nueve puntos y minutos con el 33541 de la RL3 del [cuadro de Rodalies](https://rodalies.gencat.cat/web/.content/02_Horaris/horaris/RL3RL4.pdf). Se excluye por el servicio que presta. El 15900 de la R11 tiene ahora una oferta nacional. Se evita contar por segunda vez la parte que figura en el fichero regional.

`horarios_cargados.sql` conserva los días originales y los que efectivamente tiene cada viaje tras el relevo. Se cotejan los identificadores de edición, las huellas, la ausencia de solapes, las retiradas y las altas. El contraste de los días anteriores al cambio utiliza el calendario conservado. Para el [control publicado](registro/47d53cc/servicios.json) se contrastan las respuestas de la API con la importación aislada y los recuentos del viernes 15 de enero de 2027. El [control adicional](registro/47d53cc/relevo.json) atraviesa la fecha efectiva de cambio, la frontera de Portbou y los límites de vigencia. La edición de Ouigo acaba el 12 de diciembre.

### El horario de Navidad de la R11

El [aviso de Rodalies](https://rodalies.gencat.cat/ca/detalls/article/12_17_Reduccio_Nadal) enlaza el [cuadro que rige del 22 de diciembre al 6 de enero](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_17_Reduccio_Nadal/R11_2026-A3-a-partir-22-12-26-NADAL.pdf). Consulta del 20 de diciembre de 2026 a las 20:04 de Madrid. SHA-256 del cuadro `001b23f32a04920a8db0352c91e7392a175315fcd992952a9b24f9176f7c5786`. Se cita sin redistribuir el PDF.

Las páginas 2 y 4 excluyen expresamente el 15738 y el 15850 el 25. Para los trenes hacia Barcelona, [la comprobación diaria](navidad_r11.py) compara el origen, las horas, el número y la secuencia de paradas con los ficheros de Renfe. El 15770 sale de Girona a las 6:14 y el 15868 sale de Figueres a las 15:46 en ocho laborables confirmados. Los 15862 y 15866 salen de Portbou a las 12:35 y 14:35 durante quince días cada uno. En Nochebuena ambos ficheros difieren del cuadro en esas cuatro salidas. Se conserva esa discrepancia. Las otras diferencias de calendario, como las del 15784 o el 15738 el 2 de enero, no permiten deducir una baja ni una nueva circulación.

Una segunda publicación con iguales fechas, horas y paradas puede omitir las prohibiciones de subir o bajar en Barcelona. Se conserva la restricción expresa de la oferta nacional y se evita duplicar ese tren. Si se altera una sola hora o parada se vuelve a contrastar. Los enlaces con Francia se comprueban por separado en [la R11 a Cerbère](r11.py).

### La 600 y el ramal de Tortosa en L’Aldea

El [contraste de los andenes](aldea.py) del 21 de diciembre de 2026 revisa la sección de parada de L’Aldea (65402). Se toman por separado la [estación](https://www.openstreetmap.org/node/2056581884) y los puntos de las vías 3, 4 y 5. El IGN los sitúa a menos de un metro de los arcos 632, 1890, 1893 y 1891 de la red de transportes de Tarragona. Las secciones 036000140, 036000145 y 036200010 de Adif terminan en la misma zona.

Las seis relaciones de OpenStreetMap distinguen la R16 de Barcelona a Tortosa y a Ulldecona y los regionales entre València y Tortosa, en ambos sentidos. En estos últimos se recorre dos veces el tramo de andén al invertir la marcha. Las relaciones sirven para cotejar el trazado. Los horarios y permisos de parada se extraen de los calendarios ferroviarios.

Se proyecta el nodo de estación sobre la vía 2 de la descarga de ese día. Los tres puntos de parada quedan dentro de un metro de esa sección longitudinal. Se comprueba que las geometrías que llegan de Ulldecona, Camarles y Campredó coincidan entre sí y queden a menos de medio metro de la referencia. La comprobación de la versión anterior daba 22,99 m de separación. El punto común del mapa no asigna una vía a cada tren ni añade longitud a la red.

### Dos trenes de la R16 en Navidad

El [aviso de Rodalies](https://rodalies.gencat.cat/ca/detalls/article/12_17_Reduccio_Nadal) rige del 22 de diciembre de 2026 al 6 de enero de 2027. El [cuadro de la R16](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_17_Reduccio_Nadal/R16-A3-A-partir-22-16-26-NADAL.pdf) especifica que no sale el 18135 de Barcelona-Estació de França a Tortosa el 24 de diciembre (20:45, página 1, azul) ni el 18120 de Tortosa a Barcelona el 25 (5:44, página 2, amarillo). Se consultó el 20 de diciembre de 2026 a las 20:05:48 de Madrid. La huella SHA-256 es `8123915b1277f77a9ea32775e9a2c12e39038a54b3cc81acc64de530d7c96945`. El cuadro de la Generalitat se cita sin reproducirlo.

[El control de esas dos fechas](navidad_r16.py) se aplica después de cotejar los dos ficheros de Renfe. Ambos mantienen los trenes. Si desaparecen de alguno, o si cambian los extremos o las horas, se exige revisar el aviso. El plan de Castelldefels ya había terminado. El cartel general menciona cambios también el 31 de diciembre y el 1 de enero, pero el cuadro de esta línea solo retira los dos trenes en las fechas señaladas.

### Horas ferroviarias de Sant Vicenç de Calders durante las obras

El [contraste del plan](castelldefels.py) distingue las horas de llegada y de salida en Sant Vicenç de Calders (71600) del 15 al 21 de diciembre, ambos inclusive. Son 24 trenes en cada uno de los siete días. Se comprueban también el sábado y el domingo. Se usa el horario de obras de cada línea y la oferta nacional. El GTFS regional, filtrado por servicio, permite repetir el cotejo del 16 al 21. No cubre el 15. Se mantienen los límites de validez de cada fuente.

Se corrigen doce salidas por día, un minuto más tarde, y ocho llegadas, un minuto antes. El 18054 ya llegaba a las 08:49. Para el 15060, 15062 y 15064 se conserva la llegada publicada en ambos GTFS, un minuto anterior al que indica el cuadro de enlace con el transbordo. Se respetan los permisos de subida y bajada. No se importa el autobús como tren. El día 22 vuelve a comprobarse el horario ordinario.

La [revisión 21](registro/revision-21/servicios.tsv) conserva los 922 patrones de la anterior y 92 con itinerario y códigos completos. Se mantienen 39 horarios al recalcular el [inicio](registro/revision-21/horarios-inicio.json). El [contraste con producción](registro/c9359c0/servicios.json) acredita 83. El [control específico](registro/c9359c0/calders.json) cubre la semana del plan, el 22 y las simulaciones de cierre. Continúa en [#415](https://github.com/ebotiab/Oniel/issues/415) el cotejo de la oferta de Vilanova.

## R16 en Vilanova i la Geltrú

El 18096 pasa dos veces por L’Aldea-Amposta-Tortosa. Tras la segunda visita se solapan las catorce últimas paradas con el 18098, a las mismas horas salvo el ajuste de un minuto de la R16 en Vilanova. En los 24 días compartidos del 22 de diciembre al 14 de enero la llegada es a las 23:01 y la salida a las 23:02. El día 15 se mantiene la salida a las 23:01 del horario nacional. Se respetan los permisos de parada y se cuenta el tren una vez. [Comprobación de fechas, paradas y cortes](registro/64441be/vilanova.json).

La [revisión 22](registro/revision-22/servicios.tsv) agrupa el fragmento y pasa de 922 a 921 patrones, 913 con itinerario identificado. Los completos posteriores al corte pasan de 92 a 91 por la misma razón. El [contraste del inicio](registro/revision-22/horarios-inicio.json) acredita 39 horarios. En [producción](registro/64441be/servicios.json) se verifican 89, seis más que en la revisión anterior. En este grupo quedan dos por contrastar con los avisos de #348. Los cambios del GTFS de CP comprobado a las 04:09 no modifican las [1.456 circulaciones](registro/raiano.json) del Raiano en Badajoz.

## El enlace de Vallecas a Los Gavilanes

La [línea 068](../docs/datos.md#el-enlace-de-perales-del-río) evita la inversión de marcha en Puerta de Atocha. El tramo 120680010 se mide una sola vez con los 5.552 m del catálogo de Adif. En su origen la referencia de Adif arranca unos 80 m antes de la aguja de la plataforma elegida en Oniel. Se comprueba la continuidad sobre el acceso inmediato desde Guadalajara, hacia Madrid, hasta la aguja. La prueba falla si se toma el otro lado del nudo o si los dos trazados no llegan a coincidir.

A las fuentes de Fomento, Renfe y Adif se añade una comprobación histórica. Entre el 18 y el 27 de octubre los [archivos diurnos de posiciones de Renfe](originales/posiciones-perales/fuentes.json) contienen [seis observaciones](registro/perales.tsv) de los AVE 03932 y 03933 a menos de un metro de la curva y a más de diez de cualquier otro tramo del catálogo. Se leen las horas en UTC y se convierten a Madrid, incluido el cambio de hora del día 25. El avance en metros es la proyección sobre la geometría del catálogo, sin escalar a la longitud nominal. Para repetirlo, ejecutar `uv run --locked python perales.py` y comparar la tabla con la archivada.

Las posiciones podrían estar ajustadas previamente a la vía. Solo se toman como indicio para estos dos números en octubre. No acreditan los otros seis números, la reapertura de diciembre ni las horas de paso por las agujas. Los trenes con parada en Atocha se contrastan por separado.

### Entre Vallecas y Los Gavilanes

La [revisión 23](registro/revision-23/resumen.json) incorpora la [curva de Perales](registro/ed059fc/perales.json). A los [7.262,321 km de partida](registro/revision-23/inicio.json) se han añadido 226,808 km únicos. La longitud de referencia de la 068 son 5,552 km. La aplicación mide 5,420 km sobre la geometría cargada. La suma nacional usa siempre la primera referencia. Los tramos compartidos de alta velocidad y Media Distancia ocupan 4.888,354 km.

El [cotejo](registro/ed059fc/servicios.json) contrasta 544 recuentos y 873 variantes en 102 consultas. Los [pasos de octubre](registro/perales.tsv) y la continuidad de los trenes del horario se comprueban por separado. Las horas en el enlace son estimaciones. El restablecimiento de la circulación tras el corte de Urda se sigue en [#348](https://github.com/ebotiab/Oniel/issues/348).

## Desvíos de València durante las obras del canal

Los extremos de la 044 constan en el [reglamento de cánones de Adif AV](https://www.boe.es/buscar/doc.php?id=BOE-A-2026-25162). La geometría V68 queda fuera de las agujas en servicio. [valencia.py](valencia.py) contrasta cinco extractos de © OpenStreetMap contributors, ODbL 1.0, con tres ventanas de la ortofoto de 2025 del Institut Cartogràfic Valencià, CC BY. El vuelo es del 30 de marzo al 24 de mayo. [fuentes.json](fuentes.json) recoge las consultas, los recortes en EPSG 25830 y sus huellas. Se comprueban los anchos y los nodos comunes, el orden de las vías en cortes perpendiculares y las dos agujas del enlace. El túnel de la 040 queda bajo tierra y no se acredita por la ortofoto.

B0323 une la 040 con la 044 y A6422 enlaza la 044 con el escape hacia la vía mixta de la 600. Las dos entradas a la Estació del Nord comparten el código de estación 65000. Se mantienen los dos accesos, por la 300 hacia Xàtiva y por la 600 hacia la Font de Sant Lluís, y se conserva la posición de cada plataforma. Las dos referencias de la 300 a la altura de Xàtiva solo cuentan una vez en la suma nacional.

Para poder comparar el antes y el después se conservan las longitudes de referencia de V68, también en las partes con desvío temporal. La 044 mide 497 m de referencia y unos 145 m sobre el recorrido provisional. La prueba avisa si una revisión del catálogo ya incorpora las agujas actuales. Al repetir la conciliación inicial se acreditan otros 480 m de la 040, 812 de la 600 y 1.017 de la 300 en ambos cortes. La 044 se acredita únicamente a partir de la publicación de la nueva conexión.

## Movimientos y permisos de viaje

El recorrido que puede comprar el viajero puede acabar antes que el movimiento del tren. [programa.py](programa.py) identifica los extremos donde el horario original impide subir y bajar. Guarda una huella de la secuencia con sus permisos y segundos. Se conservan las estaciones intermedias y los límites de obra o de frontera. [control.py](control.py) contrasta por separado la continuidad de estos movimientos. El [cotejo de horarios](contraste_horario.py) comprueba el recorrido ferroviario completo y exige que los extremos comerciales correspondan a la oferta. No suma otro servicio por la parte sin venta.

El 24 de diciembre el 01152 llega a Sants a las 18:19. Una variante sale a las 18:29 y registra Girona a las 19:18 y Figueres a las 19:34 sin subida ni bajada. Ese movimiento no ofrece un destino más. La publicación del horario por sí sola no demuestra la circulación efectiva. [Las pruebas](test_movimientos.py) cubren los cambios de paradas y permisos.

## Transbordos de Jaén y del valle del Guadalquivir

El 17 de diciembre de 2026 se contrastaron los avisos de Renfe con las cinco ediciones de su horario y los pasos comunicados por Adif. La [relación de recorridos](registro/revision-25/servicios.tsv) incluye solo la parte ferroviaria de 928 viajes, descuenta 134 viajes por carretera y reúne 576 ofertas que comparten tren. Las cifras por edición no representan viajeros ni circulaciones de un día. La revisión deja 899 patrones provisionales frente a los 921 anteriores. Los trenes a Barcelona tienen su extremo en Almuradiel. El ramal de Jaén permanece en el mapa sin circulación ferroviaria.

La [lista de tramos suspendidos](criterios/infraestructura-suspendida.tsv) enlaza cada servicio con su referencia y los límites de la infraestructura. Las [paradas afectadas](criterios/paradas-suspendidas.tsv) se contrastan aunque no tengan trenes. El [desglose por intervalo y ámbito](registro/revision-25/suspendidos.tsv) permite revisar los solapes. Se vuelven a calcular el [inicio](registro/revision-25/inicio.json) y la [producción](registro/revision-25/resumen.json) con los mismos ejes. Se conservan 7.264,630 y 7.491,935 km únicos, respectivamente.

La [comprobación en el visor](registro/84aeeda/jaen.json) incluye las dos direcciones y los extremos del transbordo. El [cotejo del horario](registro/84aeeda/servicios.json) contrasta 115 patrones de servicio en 1.116 consultas de viaje, con 15.087 combinaciones de tren y fecha en el periodo. La tabla de [recorridos de partida](registro/revision-25/cotejo-inicio.tsv) permite repetir la comparación.

## Las líneas de Valls y Reus y las lanzaderas de Les Borges

El 17 de diciembre de 2026 se cruzaron las ediciones nacional y catalana de Renfe con el [aviso de La Plana-Picamoixons](https://rodalies.gencat.cat/ca/detalls/article/07_21_PlanaLleida) y el [cuadro de las R13 y R14](https://rodalies.gencat.cat/web/.content/02_Horaris/horaris/R13R14.pdf). El trazado entre Les Borges Blanques y La Plana se cuenta una vez aunque el viajero deba tomar el autobús. Los trenes de los dos lados se miden aparte. La oferta del lado de Lleida cubre quince días de diciembre, del 16 al 31 excepto el 24. Fuera de esas fechas queda pendiente la confirmación del horario.

Para repetir el cruce, `programa.py` llama a `valls.separar` antes de calcular los patrones. Se comprueban el día, el número o su equivalencia documentada, la sucesión de paradas y las horas de cada fragmento. Las diferencias admitidas se acotan por parada y sentido. Se conservan 150 circulaciones independientes de las lanzaderas 33500 a 33509 y se evita contar dos veces 1.370 circulaciones ya cubiertas por la oferta nacional, 240 de la R13, 158 de la R14 y 972 de la R15. La RT1 queda fuera por prestar servicio de cercanías. En `salida/esperado/calendarios.json` se puede repetir el recuento por fuente.

Del lado de Zaragoza quedan por resolver 46 circulaciones de la R15 en enero de 2027. En 22 difieren las horas al oeste de Reus (17505 y 17056). En otras 24 falta la correspondencia nacional del 7 al 14 (17501, 30501 y 30550). Se mantienen por separado hasta comprobarlas.

Tras dividir los calendarios, `recorrido_en_tren` conserva en cada extremo la hora y los permisos del tren. El control registra 492 transbordos en La Plana y 299 en Sant Vicenç de Calders. Un viaje puede tener ambos. Para el 35569 de Reus (33569 en el cuadro regional) la llegada a Torredembarra es a las 23:28 y la salida a las 23:29 los siete días del plan. Los controles rechazan cambios de paradas, equivalencias, fechas u horas que requieran un nuevo cotejo.

### Publicación de las dos salidas de La Plana y el acceso de Reus

La [PR #454](https://github.com/ebotiab/Oniel/pull/454) se verificó el 17 de diciembre en [producción](registro/db8f6f8.json). La [revisión 26](registro/revision-26/resumen.json) contabiliza 7.625,482 km únicos y 398 estaciones en el visor. Se incorporan los 104,685 km de la 200 por Valls, los 20,889 de la 230 y los 7,973 de Reus a la bifurcación de Vila-seca. El [punto de partida](registro/revision-26/inicio.json) se mantiene en 7.264,630 km. En la 210 se comprueba cada brazo con su propia ficha. De otro modo la cercanía de la vía de Tarragona en la bifurcación habría sumado 296 metros en una captura donde aún faltaba el ramal, y el andén de Reus otros 36 en dirección a Móra la Nova.

De los 143 patrones con geografía y códigos completos, [141 concuerdan con los horarios](registro/db8f6f8/servicios.json). Son 16.784 trenes-día en la importación y 1.316 variantes comprobadas en 125 consultas, además de 569 recuentos por tramo. Los dos refuerzos de Avant continúan en revisión. Los transbordos se contrastan con los [puntos temporalmente sin servicio ferroviario](registro/revision-26/suspendidos.tsv). La [prueba de ocho fechas](registro/db8f6f8/valls.json) distingue el hueco del calendario de lanzaderas del cierre de la vía. El [visor](registro/db8f6f8/visor.json) se comprobó en ambas pantallas.

### El túnel de Zaragoza y la 210 entre Miraflores y Reus

[La investigación de #453](https://github.com/ebotiab/Oniel/issues/453) separa 4,974 km de la 200 y 232,872 km de la 210. La primera pasa por Portillo y Goya. La vía de ancho estándar hacia la bifurcación Huesca no tiene parada en esas dos estaciones. Entre Miraflores y Reus se mide la tramificación V68, con el cambio de numeración de los puntos kilométricos en Flix. Los 7,973 km desde Reus a la bifurcación de Vila-seca y la continuación hacia Tarragona ya se contabilizaron.

Para reproducir el contraste, `programa.py` y `valls.py` llaman a [caspe.py](caspe.py) antes de definir los patrones. Se toman las ediciones nacionales del 16 y 17 de diciembre y la de Rodalies del 16. Se cotejan las horas del [cuadro de la R15](https://rodalies.gencat.cat/web/.content/02_Horaris/horaris/R15.pdf), la [recuperación del servicio en Móra](https://rodalies.gencat.cat/es/detalls/article/10_12_Recuperacio_R15) y la [versión de Navidad de 2025](https://rodalies.gencat.cat/web/.content/01_Actualitat/2025/12_12_Nadal/R15_2025_NADAL.pdf). Los enlaces pueden cambiar. [Renfe confirma el desvío de diciembre](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2026/diciembre/modificaciones-trazado-horarias-linea-zaragoza-caspe-barcelona) entre Sant Vicenç y Barcelona, sin transbordo en los trenes de Caspe.

- Los 31 fragmentos de 15032 y 15037 reproducen horas anteriores a la interrupción. En enero hay otras 22 diferencias de 17505 y 17056. Se comprueba cada secuencia antes de descartarla y se conservan las circulaciones con horario respaldado. El 17501 sale de Passeig de Gràcia a las 08:56 del 22 de diciembre al 6 de enero, según el cuadro y el calendario regional.
- En la referencia quedan tres patrones por Quinto del 7 al 14 de enero, dos hacia Aragón y uno en sentido inverso. Suman 24 entradas en el fichero regional sin viaje nacional acreditado. Hay dos versiones incompatibles de una misma salida. Esto no demuestra 24 trenes adicionales. No se asigna a las tres el horario de los días anteriores.
- La revisión reduce de 899 a 892 los patrones provisionales al eliminar versiones de un mismo servicio. Se repite el cálculo del punto de partida con idénticos criterios. La publicación y el cotejo del visor se documentan aparte.

[La PR #456](https://github.com/ebotiab/Oniel/pull/456) quedó verificada en [producción](registro/b627ddd.json) el 17 de diciembre a las 11:29, hora de Madrid. La [instantánea](registro/b627ddd/visor.json) y la API corresponden a la fusión `b627ddd`. Se han comprobado [26 tramos, ocho fechas, cuatro cierres y seis recorridos](registro/b627ddd/caspe.json) en los dos sentidos y los avisos de cobertura parcial en las dos pantallas.

La [revisión 27](registro/revision-27/resumen.json) acredita 7.863,328 km únicos sobre la misma referencia que los 7.264,630 del [punto de partida](registro/revision-27/inicio.json). El túnel aporta 4,974 km. Los 37 m de proximidad al otro lado de Miraflores no se acreditan. La 210 añade 232,872 km y queda contrastada en toda su longitud. De 162 patrones geográficamente completos posteriores al corte inicial o solapados con él, [157 pasan el control de horarios](registro/b627ddd/servicios.json). Se contrastaron 17.241 trenes-día en la base aislada, 1.364 variantes en 127 consultas de fichas y 595 recuentos de paso en producción. Siguen en revisión dos patrones de Avant y tres de la R15. Tres patrones anteriores al corte con recorrido completo quedan fuera del cómputo. El [nuevo fichero regional](https://github.com/ebotiab/Oniel/issues/458) se revisa aparte.

### El corredor de Miraflores a Lleida y el tramo común de Huesca

[La revisión de #455](https://github.com/ebotiab/Oniel/issues/455) sigue la línea 200 por Villanueva de Gállego, Tardienta, Grañén, Sariñena, Monzón y Binéfar. Se comprueban 187.901 m desde Miraflores. En el extremo de Zaragoza, `geometria_de_rama` exige la ficha del corredor para acreditar el tramo 022000280. El túnel entre Delicias y Miraflores no basta. Los 4.974 m del túnel se mantienen en el total una sola vez.

La 070 y la 200 tienen andenes distintos en Tardienta. Los regionales de ancho ibérico pueden seguir hacia Huesca por el tercer carril de la 070. Los AVE llegan a Tardienta por su propia vía. En la revisión del extremo de Huesca se miden 22 m antes sin correspondencia en la geometría del visor. Los criterios son los mismos para ambas fechas de producción. En los horarios se buscan por separado los trenes que terminan en Binéfar y los de Lleida. El [aviso de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2026/junio/renfe-recupera-horarios-habituales-huesca-zaragoza-lleida) se contrasta con los ficheros de los días 16 y 17 de diciembre. Del 17052 y el 17503 no hay confirmación posterior al 6 de enero.

## Relevo regional del 17 de diciembre

A las 11:09, la descarga de [Renfe](https://data.renfe.com/dataset/horarios-cercanias) pasó a cubrir del 17 de diciembre al 15 de enero. [Las dos ediciones](fuentes.json) guardan las huellas de las descargas completas, las de las selecciones de [recortar.py](recortar.py) y el día del relevo. La selección separa por servicio las líneas R11, R13, R14, R15, R16 y R17. Con el mismo criterio que en Media Distancia, la edición del 16 se conserva hasta el día anterior al nuevo calendario. Se declaran aparte los viajes 18059 y 18050, sin dos paradas en el fichero regional.

- En las fechas comunes hay cinco cambios del 18096 y 32 altas de fragmentos. Los cuatro números de la R15 por Quinto (33550, 33554, 33571 y 33575) corresponden a 20 trenes-día en ambas ofertas. Se contrastan paradas y horas antes de descontarlos. Dos altas del 30555 corresponden al 15655 entre Tardienta y Villanueva de Gállego. Las diez restantes son del plan de obras por Vilafranca.
- El [cuadro de la R15](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_05_Castelldefels/R15-A3-a-partir-de-15.12.26-PAT-CASTELLDEFELS.pdf), página 3, confirma las salidas del 33573 en Barcelona-Estació de França a las 9.15 y Passeig de Gràcia a las 9.25. En el recorrido del 18093 se conserva la discrepancia de Camarles y Campredó. Del 17 al 21 el 33558 prolonga al 18096 en L’Aldea. Se mantiene la salida de Barcelona-Sants a las 0.04 del día siguiente que figura en el cuadro y en el fichero de Media Distancia. El regional indica las 0.02.
- El 15 de enero hay 140 registros de dos o más paradas. De ellos, 48 corresponden a la R11, 18 a la R13, seis a la R14, 38 a la R15, 24 a la R16 y seis a la R17. Las diez lanzaderas entre Lleida y Les Borges figuran ese día. Siguen sin calendario el 24 de diciembre y del 1 al 14 de enero. En la R11 se añade un día al contraste de horarios transfronterizos de #396. Siguen abiertas las divergencias de los trenes de Quinto.
- La prueba [test_regionales_17.py](test_regionales_17.py) reproduce los cambios y rechaza los fragmentos que difieren de los dos GTFS de referencia. Los resultados detallados se consultan en `salida/esperado/calendarios.json` después de ejecutar `control.py`.

## El cambio de ancho de Zaragoza-Delicias

Para el [cambiador de Delicias](https://github.com/ebotiab/Oniel/issues/457) se suman 442 m en la línea 060 de Adif (120600010) y 300 m en la 290 (022900010). Al salir de la estación por la 054, el tren se aparta en 04031, cambia de ancho en 70899 y entra en la 200 por A7080 hacia Utebo. Esos accesos a la 054 y la 200 se computan en sus respectivos ejes. La distancia del dibujo de Oniel difiere de la de Adif. En particular, la aguja A7080 está unos 109 m más al oeste en la cartografía de OpenStreetMap.

La prueba `test_los_dos_anchos_del_cambiador_de_zaragoza` recorre las dos secciones en ambos sentidos y contrasta seis observaciones públicas de Renfe del 17 de diciembre con Adif. El 00438 y el 00622 tienen una posición a menos de un metro de cada sección. Para el 00533, en sentido inverso, se conservaron posiciones en la 200 y en la 054. No hay observación dentro del enlace para ese tren. El [control de recorridos](https://github.com/ebotiab/Oniel/issues/457#issuecomment-7804732841) distingue los ocho números con parada en Lleida, Delicias y Tudela de los trenes que cambian de ancho en Plasencia de Jalón.

## La entrada en Huesca de los regionales de Canfranc

Los horarios de Renfe en ambos sentidos incluyen Huesca entre Tardienta y Ayerbe. En el cruce al sur de Huesca hay dos itinerarios. Por la vía directa 022040010 se iría de Ayerbe a Tardienta sin pasar por la estación. El [eje 204](criterios/correspondencias.tsv) enlaza en A7400 con el ramal de la 212 y desde B7801 con la vía mixta de la 070. Se incluye el tramo de la bifurcación a la estación una sola vez en el total, aunque el tren entra y sale por él.

El 17 de diciembre de 2026 se contrastaron diez [posiciones de Renfe](fuentes.json) con las secciones de Adif. El regional 15645 de Canfranc a Zaragoza pasó de la 204 a la 212 a las 08:43 y entró en Huesca por la 070. Tras la parada volvió por la 070 hacia Tardienta. Del 15640 en dirección a Canfranc se observó la entrada y salida por la 070, el paso por la 212 a las 10:05 y después por la 204 hacia Ayerbe. Las horas son de observación en la España peninsular. [La prueba](test_inventario.py) comprueba las secciones en ambos sentidos y deja fuera la vía directa de 2,296 km. La exclusión se revisará si cambia el itinerario.

## Las obras de Teruel y el acceso a la CIM de Zaragoza

El eje 610 del inventario toma los 314,836 km de la 610 de Adif entre la estación de Sagunt y B7081, los 11,313 km de la 214 hasta A7081 y los 700 m de la 284 hasta A7080. Los 12,013 km de acceso a la aguja de la CIM amplían la referencia del 16 de diciembre. Las comparaciones inicial y actual se vuelven a calcular con esa misma delimitación. Delicias – A7080 pertenece a la 200 y Sagunt – València al corredor del Mediterráneo. El cómputo conserva una vez cada intervalo común.

El horario de Renfe de 15/12/2024 conservado por el Ayuntamiento de Longares acredita las paradas comerciales anteriores a las obras. La parada en Sagunt identifica la entrada por la 610 frente a la variante 612. Las treinta paradas del interior y los intervalos entre Sagunt y la CIM se comprueban como suspendidos desde el 17/02/2025 y hasta la última revisión del aviso. La fuente histórica se usa para la identificación del recorrido. Los autobuses del plan alternativo de Renfe quedan fuera del recuento de trenes y de las circulaciones de las vías compartidas.

Revisión de la aguja de Sagunt (#645, 20/12/2026). El intervalo pendiente estaba en la sección 026100150, desde B6722 al lado de los andenes (65200). La 612 comparte la salida y se aparta hacia el sur. La distancia por sí sola distinguía el recorrido entre los metros 78 y 1.200 de la referencia de Adif. Los 78 m iniciales representan unos 55 m de geometría sobre un eje de 853 m. Se mantiene la escala de la sección para el cómputo, con independencia del largo de los arcos del IGN.

Se enlazan los tramos troncales FFCC_TR460000004856 y FFCC_TR460000002861 de IGR-RT. El primero termina en la misma aguja en que nace el FFCC_TR460000003973 de la otra rama. Se comprueban su estado, el ancho de 1.668 mm y el avance en el sentido de cada salida. La punta se proyecta entre los metros 19 y 21 desde B6722. En los primeros 180 m se contrasta cada cuarto de metro del trazado de Oniel con el IGN y con Adif. A los 150 m, los ejes de la 610 y de la 612 ya se separan en más de 28 m. Se comprueba también que el tramo de Oniel llega al extremo de la sección de viajeros. El criterio general de separación sigue en vigor fuera de la aguja. Se acredita una sola vez el paso por la 610.

El [plan de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2026/febrero/pat-zaragoza-teruel-sagunto-y-c5-valencia) se mantiene por carretera. El [documento de restricciones de Adif](https://www.adif.es/documents/20124/0/20262611_07_ADIF_2026_RTC_val.pdf/e2e7089e-1955-ff0f-17da-ca304b6362b6?download=true&version=1.1#page=53), actuación 2021-5-003, prevé el corte entre Cariñena y Caminreal hasta enero de 2027. Se han cotejado ambos avisos el 20/12/2026. La previsión de obra no fija la fecha de retorno de los trenes. Los 326,849 km del eje quedan contrastados y sus servicios siguen suspendidos.

## Pasillo Verde de Madrid y oferta en un solo sentido

La misma excepción se aplica al regional 37071 en el [cambiador de Vilecha](vilecha.py). Allí la alta velocidad acredita la vía en los dos sentidos.

La 910 continúa desde Madrid-Príncipe Pío hasta Atocha Cercanías. Los regionales 17106 y 17100 proceden de Ávila y llegan a Chamartín por las secciones 019100030, 019100016 y 019100006, seguidas de la línea 900. Se identifican por el paso de 10000 a 18000 y después por Recoletos y Nuevos Ministerios. La ficha de Atocha agrupa el código 18000 con el 60000. Los andenes pertenecen a grupos distintos según el ancho de vía.

En las cinco ediciones de [Renfe](https://data.renfe.com/dataset/horarios-de-alta-velocidad-larga-distancia-y-media-distancia) publicadas en Oniel solo hay trenes regionales de Príncipe Pío hacia Atocha. La del 17 de diciembre tiene 24 días de servicio de cada número desde esa fecha. La [comprobación](pasillo.py) exige la secuencia completa, los dos horarios y sus calendarios, las tres secciones de doble vía de ancho ibérico, la continuidad de las geometrías y el paso por Pirámides y Santa Catalina. Un cambio en esos horarios o un tren de vuelta obliga a revisar el criterio. La verificación de la API comprueba, con el mismo despliegue, que el comparador devuelve exactamente los mismos tramos en orden inverso. Las dos consultas se adjuntan a cada acta en `servicios.json`. La prueba del itinerario de vuelta es geográfica y no crea ninguna circulación.

La medición mantiene el umbral de 40 m. De los 7,300 km del eje de [Adif](https://www.arcgis.com/home/item.html?id=4ec7c0fb3cab42b0b488d65e65eeb7aa), coinciden 1.728 m en la primera sección, 2.100 m en la segunda y 1.980 m en la tercera. Quedan fuera 1.492 m en la curva al norte de Pirámides y la entrada a Atocha, pendientes de contrastar con una tercera cartografía. El servicio en un solo sentido se señala en `geometría.json`. Se mantienen separados los patrones de horario y el trazado de la infraestructura.

## Avant entre Calatayud y Zaragoza

La [tabla 161 de Transportes e Ineco](https://cdn.transportes.gob.es/portal-web-drupal/ferroviario/memoria_v-04_comun-2024-09-26.pdf#page=208) identifica la oferta planificada de la EV02 con plazas en trenes comerciales. Consulta del 20 de diciembre de 2026. La revisión de 2024 indica qué números de Avant tienen esa modalidad. Las horas y los días se toman de la edición de Renfe del 19 de diciembre de 2026. El contraste llega al 24 de enero de 2027, incluidas las excepciones. En cada fecha se exigen las dos estaciones, el sentido, la hora de salida de la primera y la de llegada a la segunda. Se comprueba cada tramo contra la edición importada.

De 279 combinaciones de número Avant y fecha, 171 tienen un único AVE coincidente y figuran en la tabla. El 34963 coincide con el 03063 en 18 fechas y con el 03263 en cinco, del 4 al 8 de enero. El inventario mantiene los dos billetes de cada pareja y cuenta un paso por tramo. Los 49 casos con dos AVE simultáneos (34972 y 34993), los 37 del 34962 con salida distinta y los 22 del 34862 sin identificación en esa tabla siguen separados. La coincidencia de minutos por sí sola no acredita que un tren lleve ambas ofertas.

```sh
uv run --locked python plazas.py --viajes "$VIAJES" --salida salida/plazas-20261219.tsv
cmp criterios/plazas-20261219.tsv salida/plazas-20261219.tsv
```

## Valladolid, Venta de Baños, Palencia y Magaz

Los [horarios de Renfe](fuentes.json) permiten comprobar las plazas de Media Distancia que coinciden con otro número. El [estudio de servicios públicos de Transportes](https://cdn.transportes.gob.es/portal-web-drupal/ferroviario/memoria_v-04_comun-2024-09-26.pdf) identifica estos servicios en el corredor. El contraste usa todos los días a partir del 16 de diciembre, incluidos los cambios de calendario y las excepciones. En el origen se coteja la salida, en el destino se coteja la llegada y en cada punto intermedio coinciden tanto la llegada como la salida. Se exige el mismo orden sin saltos.

```sh
uv run --locked python pisuerga.py --originales /ruta/de/descargas --salida salida/esperado/pisuerga.tsv
```

En las ediciones del 16 y el 17 de diciembre se cotejan 298 combinaciones de número y día. Las 40 del 37631 y las 40 del 37632 coinciden con los Intercity 00631 y 00632, de la línea convencional. Las plazas 37167, 37267, 37086 y 37186 se ofrecen en trenes por la línea de alta velocidad, con las mismas paradas de Valladolid, Burgos y Miranda de Ebro. El 37267 tiene dos correspondencias en cada fecha. Los días 24 y 31 de diciembre son 04257 y 04367. En las otras 32 fechas son 04167 y 04267. La comparación conserva las dos. En la oferta de Santander y de Asturias también se identifica el número de larga distancia con horario coincidente. Una coincidencia de horarios por sí sola no acredita una vía.

Las [observaciones de Renfe](fuentes.json) se cruzan con las secciones de Adif mediante [posiciones.py](posiciones.py). Las horas de consulta y de cabecera se conservan separadas porque en el fichero de posiciones difieren en torno a una hora. En los regionales por Palencia se distingue el paso por la 164 de la vía directa Venta de Baños–Magaz. El 17 de diciembre el 18061 se sitúa en la sección 011640006 a las 12:50 y el 18063 en la 011640003 a las 16:12 y en la 011640006 a las 16:15, por hora de consulta. Al volver hacia Valladolid los 18012 y 18014 aparecen sobre la vía directa en una muestra y junto a la bifurcación de Villamuriel 24 segundos después. Se conservan esas muestras en conflicto. No se asigna un segundo paso por Venta de Baños a partir de ese salto. Los horarios sitúan la parada en Palencia entre Magaz y Venta de Baños.

La rama de Burgos por alta velocidad y la de Valladolid a Palencia también sirven a la Media Distancia. Se repite el cálculo del mapa inicial con esa asignación. En Burgos los trenes que usan el cambiador dejan de justificar 800 m de vía convencional como alta velocidad. La revisión de los accesos por León incorpora la línea 180 al estudio. Los tramos comunes se cuentan una vez en el total.

## Horas de paso al cambiar de línea

La comprobación de [#545](https://github.com/ebotiab/Oniel/issues/545) utiliza la misma base aislada que la importación y el índice de su instantánea. Conserva los segundos de entrada y salida de cada tramo. Los horarios de las paradas comerciales siguen siendo los de la edición del operador.

```sh
psql "$ONIEL_DATABASE_URL" -XAtq -v ON_ERROR_STOP=1 -v con_horas=1 -f horarios_cargados.sql > salida/viajes-con-horas.jsonl
uv run python horas_enlaces.py --desde 2026-12-16 --viajes salida/viajes-con-horas.jsonl --indice ../frontend/public/data/index.json --salida salida/cruces
```

Se cuenta una vez cada combinación de edición, viaje y nodo donde se encuentran dos líneas. El control distingue el paso continuo de la parada con llegada y salida coincidentes con el horario. Señala por separado solapes, intervalos sin justificar, sentidos dudosos, pasos sin hora y varias visitas al mismo nodo. El orden de los tramos en el fichero no determina el orden del viaje. Un tiempo estimado de llegada a una bifurcación no equivale a una hora comercial.

`resumen.json` conserva las huellas de la importación y el índice. En `pendientes.json` se pueden consultar los dos tramos, el número y los días afectados. Para rechazar cualquier cruce pendiente, ejecutar el mismo comando con `--exigir-continuidad`. Las incidencias no cambian los recuentos de trenes ni los kilómetros. La revisión de los pasos repetidos y de los cambios de sentido exige contrastar el itinerario y las paradas antes de atribuir una espera o un solape.

## Las dos líneas de Montijo y Guadiana (#540)

[Adif AV, apartado 2.6.2](https://www.adifaltavelocidad.es/documents/34745/49013811/20251201_01_DR_AV_Libro_2025_V1.pdf/6422c44d-7c9a-995f-bef0-02717ee37d1c?t=1779797568472#page=59) describe la doble vía banalizada de la 026 entre La Isla y Montijo y la unión de la 026 con la 520 en San Nicolás. El catálogo V68 distingue tres secciones en cada eje. En OpenStreetMap, el enlace de [La Isla](https://www.openstreetmap.org/way/209324096) y las agujas [al este](https://www.openstreetmap.org/way/1340034051) y [al oeste](https://www.openstreetmap.org/way/1340034052) de Montijo permiten cambiar de itinerario. Las paradas de Montijo y Montijo-El Molino quedan entre los dos últimos enlaces. El [eje de Guadiana](https://www.openstreetmap.org/way/209324073) es el de la 520. El trazado es de los colaboradores de OpenStreetMap, con [licencia ODbL](https://www.openstreetmap.org/copyright).

Para repetir el cruce basta con ejecutar `uv run --locked python montijo.py`. Se usan el catálogo de Adif y [683 originales completos de posiciones de Renfe](originales/posiciones-montijo/fuentes.json) de los días 16 a 18 de diciembre de 2026, con corte de descarga a las 14:20 de Madrid del día 18. La licencia de las posiciones es [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Se almacena la primera captura que aporta cada punto nuevo a las tres ventanas interiores y se comprueba la huella de cada original descomprimido. Se deja fuera el entorno de las agujas. Para rehacer la selección en un directorio de trabajo sin ese archivo de originales se admite `--capturas CARPETA --hasta 2026-12-18T14:20:00+01:00`. Cada fichero `renfe-geo-*.json` o `.json.gz` lleva un `.json.meta` con `url`, `when`, `status` y `sha256`.

Los [puntos](registro/montijo/observaciones.tsv) conservan por separado la fecha de consulta y la que declaró Renfe. En diciembre la diferencia es de 3.599 a 3.622 segundos. No se corrige el reloj ni se deducen tiempos de viaje de estas observaciones. Se cuentan las coordenadas distintas por número y día, aunque el tren tenga varios identificadores comerciales. Cada punto compara las distancias a **los dos ejes**, incluidos los tramos contiguos del mismo eje. Para identificar el más próximo se exigen menos de tres metros hasta él y más de siete hasta el otro. Para octubre se presentan aparte 190 puntos de la [copia histórica](originales/posiciones-perales/fuentes.json).

El [resultado por tren y día](registro/montijo/por-tren.tsv) reúne 693 puntos de diciembre de 17 números. En 427 el trazado más próximo es el de la 520 y en 266 el de la 026. En Guadiana, los 17801, 17803, 17806, 17810 y 18777 aparecen junto a la 520. Los 18330 y 18331 aparecen en la 520 hasta El Molino y junto a la 026 al oeste. El 18770 presenta indicios de un paso por la 520 en Montijo y la 026 a ambos lados. El 17031, sin parada entre Badajoz y Cáceres, necesita comprobar el acceso al baipás. Del 00190 solo se conserva en estas ventanas una posición en Montijo por cada día observado. En diciembre no se obtiene aquí un paso del 17812. Las posiciones pueden estar ajustadas por el emisor a un camino estimado. Por sí solas no acreditan una aguja ni todos los días de un tren. Este control no suma kilómetros ni da por conciliados los horarios.

## Los túneles de Guadarrama y el andén de Valladolid (#609)

La V68 de Adif divide la 080 en C0809. Cerca del hito, el eje del gestor se aparta hasta 51 m de la vía este del IGN. Aplicar solo el umbral general de 40 m dejaba sin confirmar 1.031 m dentro del túnel. [guadarrama.py](guadarrama.py) consulta los cuatro enlaces troncales de ambos tubos en la descarga del IGN del 19 de diciembre de 2026. Comprueba que se unen por parejas, la separación de los tubos y el solape con las secciones 110800020 y 110800030. Entre 1.500 m antes y 2.500 m después de C0809 se proyecta el mismo punto de corte en la vía este. El cotejo admite también esa referencia dentro de la ventana con el mismo límite de 40 m. Se conserva la longitud de cada sección de Adif y cada metro se cuenta una sola vez. Es una comprobación cartográfica de continuidad. No mide la posición real de los túneles bajo la sierra.

### La vía ibérica de Valladolid-Campo Grande

En la línea 100 los tramos desde Viana y hacia Universidad se encuentran en la [parada 5989227950](https://www.openstreetmap.org/node/5989227950). El [control de continuidad](valladolid_100.py) parte de tres relaciones regionales de OpenStreetMap consultadas el 21 de diciembre de 2026. Las tres pasan por las dos vías consecutivas 1284411034 y 1284411035. La poligonal de 371,28 m tiene una cota de separación de 1,143 m respecto de tres arcos del IGN. Se ha incluido el margen entre muestras. Los arcos FFCC_TR470000000447, FFCC_TR470000000403 y FFCC_TR470000000807 proceden de la misma descarga del 19 de diciembre que cubre los andenes de alta velocidad. La consulta del 21 devolvió 503.

En el visor se comparan los dos extremos y el contorno completo de la salida en ambos sentidos. El resultado figura en `control_100` de cada resumen. El salto de 29,079 m anterior se debía a dos referencias laterales de la misma estación. La longitud del inventario sigue siendo la de Adif. El cotejo de las vías no asigna un andén a todos los trenes ni añade una conexión de cambio de ancho. Si falta uno de los tramos, el paso queda sin evaluar.

En Valladolid Campo Grande el extremo de la sección 110800080 queda más al norte que el nodo de viajeros. La geometría del tramo a Las Pajareras sigue junto al andén unos 128 m hasta la proyección del hito. Se contrasta esta parte con el enlace troncal `FFCC_TR470000000270` del IGN y la unión de los dos segmentos del visor, separados 4,65 m en la estación. Se cubren los últimos 94 m de la sección sin sumar otra vía de estación.

Las entradas `ign-080-guadarrama` e `ign-080-valladolid` de [fuentes.json](fuentes.json) guardan las consultas y las huellas de los originales. Datos de IGR-RT 2026 CC BY 4.0 scne.es. En el [modelo físico IGR-RT 1.9 del IGN, tabla 4.2.2, pág. 93](https://www.ign.es/resources/IGR/Transporte/ModeloF%C3%ADsico_IGR-RT_V1_9_publicado.pdf#page=93) el atributo `RailwayLink.fictitious` representa el tipo de tramo. El valor verdadero corresponde a troncal y el falso a playa de vías. El SHA-256 del documento consultado el 19 de diciembre es `2544970cec60b54d89d60c9500a9db8a6a7861271204daaa38491c05ba24cd51`.

Para repetir el contraste, ejecutar `.venv/bin/python -m unittest test_guadarrama` desde este directorio y repetir el control del inicio y del despliegue. Comparar la fila `080-sur` de ambos ficheros `ejes.tsv` y los patrones de parada en las dos fechas. Los 1.125 m ya estaban representados al inicio.

## El cambio de ancho de Majarabique y el acceso a Los Naranjos (#610)

La V68 de Adif sitúa el punto de origen de la 016 en 37803, antes de que su vía se separe de la 010. La 442 termina en B5101, después de que su vía se haya unido a la 400. La 454 sale del mismo cambiador que la 442. Sumar las longitudes de catálogo de los tres ramales contaría como nuevas partes de las tres vías principales. En [el original de OpenStreetMap](fuentes.json) del 19 de diciembre de 2026 se identifican la aguja 2255625112, el cambiador 243997912, el desvío 244072650 y la aguja 2665811209. Los nodos se proyectan sobre las geometrías de Adif. La referencia de cada brazo recortado es la longitud en ETRS89 / UTM 30N.

| Parte exclusiva | Referencia | Tratamiento |
|---|---:|---|
| 016 desde la aguja al cambiador | 679 m | Se retira la zona común con la 010. OSM rotula también este brazo como 442. Adif lo distingue como 016 y es el de ancho estándar. |
| 442 hasta el desvío a San Jerónimo | 162 m | Se cuenta una vez, aunque también dé acceso a la 454. |
| 442 desde ese desvío hasta la aguja de Los Naranjos | 849 m | El enlace acaba en la aguja. Los 334 m hasta B5101 ya se miden en la 400. |
| 454 desde el desvío hacia San Jerónimo | 1.163 m | Lo toman el 02384 y el 02285, según el tiempo de viaje. |

El enlace aporta 1.690 m a la unión de ambas redes. La alta velocidad comparte ahora también 334 m de la 400 que ya se contabilizaban en Media Distancia. La ficha de la app usa su propia distancia a lo largo de la traza, 1,692 km. La comparación conserva la misma referencia en los dos cortes.

Se han revisado las [posiciones de Renfe](originales/posiciones-majarabique/fuentes.json) disponibles hasta las 12:23 de Madrid del 19 de diciembre. Se conserva la primera respuesta completa para cada posición distinta de cada tren en su día. Son 414 puntos de los días 17 a 19. El [cotejo](registro/majarabique/observaciones.tsv) distingue una vía solo si la distancia es menor de 15 m y la siguiente está más de 8 m más lejos. Quedan 97 puntos sin atribuir. En los [19 pasos observados de ocho números](registro/majarabique/por-tren.tsv) hay al menos una posición en la parte exclusiva de la 442 y en 18 hay alguna sobre la 016. Se incluyen pasos de los directos 02164 y 02175. En la edición vigente también se oferta el 02165 a partir del 24 de diciembre. Su paso por Sevilla se contrasta con las paradas y el cambio de ancho.

El 02384 y el 02285 van y vuelven de Huelva sin parar en Santa Justa. Desde el 23 de diciembre se les asigna la 454. Se deduce del [tiempo de viaje](registro/vias-20261223/README.md), porque el enlace no tiene posiciones propias. Hasta entonces quedaban sin itinerario completo en [#311](https://github.com/ebotiab/Oniel/issues/311).

Para repetir la comprobación desde este directorio, ejecutar `.venv/bin/python pasos_majarabique.py`, comparar `salida/majarabique` con `registro/majarabique` y ejecutar `.venv/bin/python -m unittest test_majarabique test_montijo`. El control general contrasta los tramos compartidos y la asignación del enlace por separado de la observación de vehículos.

## El túnel de Torralba y la llegada a Zaragoza por la 200 (#613)

La línea 200 atraviesa la divisoria de Guadalajara y Soria. Las dos vías de la relación de OpenStreetMap sitúan las bocas del túnel en los mismos puntos que Adif, pero dentro omiten parte de la curva. En las vías 219141917 y 138388181 hay una recta de 1,72 km que llega a apartarse 81 m del eje. Las dos piezas del IGN (FFCC_TR190000000333 y FFCC_TR420000000456) siguen la curva de la sección 022000140 de Adif. El cotejo de las tres trazas localiza los 1.309 m sin verificar en la edición anterior del visor.

En Delicias, el punto de viajeros del andén de ancho ibérico está 44 m al oeste de la unión de 022000260 y 022000270. Se comprueba que las fichas de Casetas y Portillo se encuentren en ese andén y que el comienzo de la segunda continúe junto al enlace FFCC_TR500000001913 hasta su unión con FFCC_TR500000001929. El valor de referencia sigue siendo el de Adif. Los metros de la primera ficha que ya estaban comprobados no se vuelven a sumar. La llegada gana 5 m en el contraste.

Los originales del [IGN, IGR-RT](fuentes.json) se descargaron el 19 de diciembre. Se seleccionan los tramos troncales conforme al [modelo físico de marzo de 2026, tabla 4.2.2](https://www.ign.es/resources/IGR/Transporte/ModeloF%C3%ADsico_IGR-RT_V1_9_publicado.pdf#page=93). Se puede repetir la prueba con `.venv/bin/python -m unittest test_torralba` y el contraste general de producción. El control de las paradas de la 200 distingue las obras del Jalón y la circulación entre Casetas y Zaragoza. El uso del enlace de Grisén sigue en [#310](https://github.com/ebotiab/Oniel/issues/310).

## Desde Atocha hasta el Nudo Sur y el paso por Sierra Morena (#615)

En el catálogo V68 las secciones 140100010 y 140100020 de la 010 casi coinciden con 120500004 y 120500006 de la 050. Cada línea mide 2.500 m hasta B6000 y otros 300 hasta C4003. Las dos plataformas aparecen como itinerarios distintos en [criterios/paralelas.tsv](criterios/paralelas.tsv). Los trenes de una línea no acreditan el trazado de la otra.

[atocha.py](atocha.py) reconstruye recorridos independientes desde las toperas de las vías 7 y 5 con las vías y nodos de OpenStreetMap del 19 de diciembre. Comprueba las referencias, la continuidad y una separación mínima de 7 m. Contrasta las salidas con cuatro consultas de la IGR-RT del IGN, tres en Madrid y una en Córdoba. Dentro de la playa de vías, la IGR-RT agrupa los andenes. Por eso se comprueban las cabeceras con sus vías numeradas en OSM y la continuidad en las troncales del IGN al salir de la estación. Se usan las longitudes del catálogo incluso cuando la geometría de contraste procede de las otras fuentes. [Las pruebas](test_atocha.py) rechazan la salida equivocada y una vía discontinua, y descuentan una cabecera incompleta.

En Sierra Morena la curva de la sección 140100130 se contrasta con dos enlaces de la IGR-RT antes de medir la cobertura. Los [originales fechados y las licencias](fuentes.json) permiten repetir ambos controles sin descargar la versión actual de cada servicio. La mejora del cotejo se aplica también al mapa inicial.

## Las directas de la 050 y los accesos 054 y 056 (#616)

[agujas.py](agujas.py) contrasta siete partes del trazado de Adif con los enlaces troncales de la IGR-RT. En el Canal Imperial llegan dos enlaces del IGN a la misma bifurcación. FFCC_TR500000001030 sigue la 054 desde Delicias y FFCC_TR500000001860 va por la 050 directa. Se cotejan por separado. En Lleida se comprueban las dos curvas de acceso de la 056. En los túneles de Lilla y La Riba se comprueban las curvas de la sección 120500178 con los enlaces FFCC_TR430000001070 y FFCC_TR430000000631.

Las [consultas del 19 de diciembre](fuentes.json) reúnen cinco originales del IGN y las ocho agujas de OpenStreetMap con sus 24 vías. La vía que entra en la estación y la que sale se separan de la directa en puntos distintos. El inventario sigue la primera aguja desde cada extremo de la sección común. En el mapa se comprueba que la directa, la vía hacia la estación y el tronco coinciden a menos de un metro en esa aguja. La distancia desde la dependencia de Adif se mide únicamente sobre el trazado publicado.

En cuatro puntos el marcador del catálogo precede al desvío físico. En la escala de la directa hay 77 y 93 m comunes en Zaragoza y 70 y 31 m en Lleida. Para la suma nacional se expresan los metros comunes en la referencia del ramal, que ya los incluye, antes de unir los intervalos. Se descuentan así 271 m de las longitudes sumadas de los seis tramos completos. Esta regla se aplica a la captura inicial, la actual y al objetivo provisional. Los metros por eje siguen expresados en la escala original de cada sección. Las [pruebas](test_agujas.py) comprueban el cálculo parcial, las agujas, la continuidad y la confusión entre la directa y la 054.

## Vías de Albacete por ancho (#618)

Al sur de Albacete, el trazado de la sección 033000186 de la 300 de Adif sigue parte de la vía de ancho estándar. Entre Chinchilla y Bonete ocurre lo contrario en la sección 130420040 de la 042. Para contrastarlas, [albacete.py](albacete.py) reconstruye nueve secciones por las troncales de la IGR-RT. En la bifurcación de Albacete se reconoce por separado el paso elevado de la 042 y el sentido que sigue la traza de Adif. Para los dos sentidos se cuenta una sola plataforma. A cada enlace se le exige el ancho que el IGN publicó para ese identificador. Se comprueba que las piezas enlazan y que la línea del visor corresponde al mismo ancho. Los metros se miden en la escala original de cada sección de Adif. Se mantiene la cota de 40 m en el cotejo.

Las [consultas del 19 de diciembre](fuentes.json) incluyen nueve respuestas GML y el fichero `ign-albacete-anchos`, que conserva las 197 respuestas individuales de ancho nominal del IGN, con el XML original, la URL, la fecha y la huella SHA-256 de cada una. Se aplican las condiciones CC BY 4.0 de IGR-RT 2026, scne.es. En Albacete-Los Llanos, la 042 enlaza en el andén de ancho estándar de la sección anterior. El origen dibujado por Adif para la siguiente queda a 71 m, sobre el lado de la convencional. En Alacant-Terminal la vía 2 de OpenStreetMap, 249579877, termina en la topera 2561669618. El extremo del enlace 1203 del IGN se prolonga 55 m más allá. El cotejo llega a la topera.

La dependencia 03307 de Las Chozas y el PK 407,648 sitúan el puesto en dos puntos distintos del mismo trazado. Se conserva el PK mientras se confirma la posición del puesto. Las [pruebas](test_albacete.py) verifican el ancho, la continuidad, el uso de las longitudes de Adif y el rechazo de la vía vecina.

## De Chamartín al este de Tarancón (#620)

La sección 130400015 de Adif comienza en el andén de Chamartín, 61 m al norte de la parada de la vía 18. Solo se usa esa parte de la 080 cuando los dos trazados llegan al mismo punto. La cuenta conserva el origen de la 040 y la longitud de cada sección en V68.

En Torrejón de Velasco los dos sentidos pasan a distinto nivel sobre la 010. En la sección 130400035, la traza de Adif coincide con la vía occidental. El mapa representa la oriental. [El control de Levante](levante.py) comprueba por separado la continuidad de las dos y su ancho de 1.435 mm. En la sección 130400070, al este de Tarancón, el eje de Adif se aparta hasta 105,5 m de los enlaces troncales del IGN. La comprobación de la 040 usa once enlaces consecutivos entre dos coincidencias con Adif. La plataforma cuenta una sola vez.

Los [originales del IGN](fuentes.json) del 19 de diciembre de 2026 incluyen cinco respuestas GML y las 25 consultas individuales del ancho nominal, con el XML, la dirección de la consulta, la hora y la huella SHA-256. El [cotejo](cotejo.py) exige que el tramo de Oniel cubra la ventana completa del IGN con la misma tolerancia espacial que en los demás tramos. Se redondean los extremos hacia dentro y se mantiene el detalle de los intervalos reconocidos directamente sobre V68. Si falta un extremo o se interrumpe la vía dentro de la ventana, se conserva el resultado parcial de Adif.

## Zaragoza por la aguja del CIM (#622)

La sección 022000250 del catálogo de Adif llega a A7080 desde el CIM (70803). Su extremo toca dos tramos del visor. Esa coincidencia sirve para medir el mapa. Para saber por dónde circula el tren, [el contraste de horarios](contraste_horario.py) comprueba las secciones siguientes y su sentido antes de leer los pasos importados.

Cuando el recorrido continúa por la 022900010 hasta el cambiador (70899), por la 120600010 en sentido decreciente hasta 04031 y por la 120540020 hasta Delicias (04040), queda fuera el acceso ibérico directo. La vuelta requiere el orden y los sentidos opuestos. Se exige que estén presentes los dos tramos del cambiador y la entrada a Delicias, que la estación figure entre las paradas y que el camino restante sea único. Si se usa la sección 022000260 se conserva el acceso ibérico.

Los Intercity 00562 y 00563 enlazan Pamplona y Barcelona por este empalme, con seis fechas cada uno en la edición de Renfe del 19 de diciembre. Las demás ofertas que pasan por la misma aguja se someten al mismo control. Si queda un tramo sin contrastar en otro lugar del recorrido, la oferta sigue pendiente.

## Vía 5 de Alacant-Terminal (#624 y #717)

Entre la aguja de salida y la topera de la vía 5, los trenes que enlazan València con Murcia recorren los mismos 563 m dos veces, una de entrada y otra de salida. Los ejes 300-sur, 330 y 336 usan la misma arista. La inversión de sentido se conserva en las dos direcciones y el inventario geográfico solo mide una vez la plataforma.

[El control del acceso](acceso_alacant.py) coteja con las [consultas del 21 de diciembre](fuentes.json) los enlaces 707, 1271, 1, 934 y 1537 de IGR-RT. Los dos últimos coinciden con la vía de la 330 desde la aguja. El 1 mide 67 m y pertenece a la playa de vías. Su ancho nominal figura sin dato en el IGN. Las nueve vías de [OpenStreetMap](https://www.openstreetmap.org/copyright) indican 1.668 mm y forman una cadena que pasa por el punto de parada 11372360346. Se usan las dos relaciones regionales de València y las dos de la C1 en ambos sentidos para controlar la infraestructura. Ningún horario ni parada exclusiva de cercanías se incorpora por esta comprobación.

Desde B6405 hay 1.898,9 m hasta la aguja en los 2.480,4 m del trazado comprobado del IGN, y 581,5 m de vía común. Al prorratear las longitudes de Adif, se conservan 1.995 de los 2.606 m de 033360055. Los otros 611 m se retiran del objetivo y se rehace el cotejo inicial. La longitud común se mide con los 563 m que le corresponden en 033300055. El tramo entre B6405 y la aguja queda sin tensión confirmada. La posición del fin de catenaria en OpenStreetMap difiere de la cobertura del IGN.

La 300 sur y la 330 usan la misma sección 033300055 de Adif, desde la bifurcación B6406 hasta la estación 60911. El inventario la cuenta una sola vez. La geometría de V68 termina 112,6 m más allá de la topera y se separa del acceso de ancho ibérico. No se usa la vecina 042 de ancho estándar para completar el tramo.

Las [consultas del 19 de diciembre](fuentes.json) guardan los ocho enlaces troncales del IGN, sus ocho respuestas de ancho nominal de 1.668 mm y la [vía 5 de OpenStreetMap](https://www.openstreetmap.org/way/1174628807/history). Se comprueba que la polilínea enlaza con la bifurcación a menos de 10 cm y pasa a menos de 60 cm de la topera 2561669605. Se recorta allí, 53 m antes del final del eje del IGN. La longitud proyectada de 3.787,7 m sirve de control. En los dos cortes se sigue midiendo con los 3.667 m de Adif y el mismo umbral de distancia. En la copia local la separación máxima es de 5,2 m.

### Descargas de OpenStreetMap y comprobación de las dos cabeceras de Alicante

La hora y `origen` identifican la consulta. En los registros con ambas huellas, `sha256_descarga` corresponde al cuerpo de la respuesta y `sha256` al contenido archivado después de descomprimirlo. Para las vías [2](https://www.openstreetmap.org/way/249579877/history) y [5](https://www.openstreetmap.org/way/1174628807/history) de Alacant-Terminal se han vuelto a cotejar los dos originales del 19 de diciembre. Se corrigen la huella de descarga y la ficha que procedían de Atocha.

En las 16 consultas revisadas el 20 de diciembre se omiten `user` y `uid` de cada elemento. Se conserva el resto de la respuesta, incluidas versiones, horas, coordenadas, etiquetas y orden de los nodos. Para reproducir los ficheros, codificar el JSON en UTF-8 con `json.dumps(respuesta, ensure_ascii=False, separators=(",", ":"))` y un salto de línea final. El crédito corresponde a [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. El control de `test_fuentes_osm.py` detecta huellas reutilizadas entre consultas diferentes y verifica ambas vías.

## Gobantes y Álora (#625)

Entre las bocas de Abdalajís se sigue la curva de la sección 140300075 de Adif. El inventario mantiene los 46.425 m del catálogo y el umbral de 40 m para la sección completa. En la copia de partida, la separación de la vía dibujada llegaba a 203 m y quedaban 3.359 m sin acreditar. La referencia de longitud se conserva también al medir esa copia.

[Los dos tubos](test_abdalajis.py) se localizan con los enlaces 282 y 1002 de Málaga del IGN. Los dos tienen un ancho nominal de 1.435 mm. Se comprueba cada uno entre sus propios extremos. La distancia de Hausdorff al arco correspondiente de Adif es de 12,1 y 29,2 m como máximo. Las bocas del camino 174709435 de OpenStreetMap están a menos de un metro de la sección. Las dos vías de la plataforma cuentan una sola vez. Las respuestas GML y las consultas de ancho se conservan en [fuentes.json](fuentes.json).

## El enlace de Altsasu entre la 100 y la 710 (#636)

Los trenes que circulan de Araia a Altsasu-Pueblo por la 712 y los que hacen el recorrido inverso pueden evitar la estación de Altsasu. El catálogo mide la sección 017120010 entre las dependencias B1120 y B8000. Las dos agujas están dentro de ese intervalo. Para comprobar los extremos se toman solo los metros contiguos de la [entrada desde Araia](https://www.openstreetmap.org/node/254353875) y de la [entrada de Altsasu-Pueblo](https://www.openstreetmap.org/node/254353900) que coinciden con la 712. Ambas deben enlazar con el recorrido entre las agujas.

Las [consultas del 20 de diciembre](fuentes.json) permiten reconstruir el eje con doce enlaces troncales del IGN, contrastar el estado y el ancho de 1.668 mm de esos enlaces y seis de los accesos, y comprobar en OpenStreetMap la continuidad de las diez vías que forman el arco y las conexiones de los extremos. Entre agujas se miden 1.891,5 m sobre el terreno proyectado. La referencia de longitud sigue siendo la de Adif, con 1.940 m de dependencia a dependencia.

El inicio de 011000370 comparte 75 m con el inicio de la 712. El final de 017100010 comparte 27 m con el final de la 712. En la escala de la 712 son 76 y 26 m, respectivamente. [El control de solapes](agujas.py) lleva los intervalos parciales a esa escala antes de unirlos en cada categoría, en el total y en el punto de partida. Así se descuentan 102 m del objetivo cuando están presentes los tres tramos completos.

## Príncipe Pío, del Pasillo Verde a Aravaca (#637)

En la cabecera norte de la estación se separan las dos vías principales de la 910. La sección 019100040 de Adif sigue la vía 2 a la salida. Oniel representa la doble vía por la 1. Los dos ejes del IGN quedan separados 41,3 m en la transversal de la estación y vuelven a coincidir 774 m más adelante. Los [ocho enlaces del IGN](fuentes.json) tienen ancho de 1.668 mm y constan en servicio. Se comprueba cada uno de los dos itinerarios con las vías conectadas de OpenStreetMap.

La medición utiliza la vía 1 del IGN solo hasta el punto común de los enlaces 169 y 4060. Son 784 m en la escala de Adif. A partir de ahí se mantiene el trazado de Adif hasta Aravaca. El [control](principe_pio.py) exige que la vía publicada sea la de paso, con continuidad hacia el Pasillo Verde, y que corresponda a la vía 1 desde la estación. Se conservan el umbral general de 40 m y los 6.755 m de referencia hasta Aravaca.

[Renfe](https://www.renfe.com/es/es/cercanias/cercanias-madrid/rodajes/estacion-principe-pio) identifica el andén 4–6 para regionales y el 7 para el tren turístico. Consulta del 20 de diciembre de 2026. Se recorre cada acceso desde las paradas de las vías 4 y 6 hasta las agujas de la 1 y la 2. Son vías interiores que terminan en la estación, a menos de 28 m de las principales en este trayecto. Se cuentan una sola vez en la misma cabecera. La comprobación no atribuye una vía de andén a cada tren. Los regionales que continúan a Atocha se contrastan también en la 910 sur.

## Santa Ana, Quejigares y las dos plataformas entre Tocón y La Chana (#628)

Se mantienen las longitudes del catálogo de Adif AV en las cuatro secciones de la 036. El [contraste](granada.py) comprueba las consultas del IGN sobre el trazado troncal, el estado y el ancho. Las cuatro respuestas de geometría, los 58 pares de consultas de propiedades y las nueve vías de OpenStreetMap se recogen en [fuentes.json](fuentes.json). Los 58 pares incluyen los enlaces en obras. No todos los valores de ancho son nominales. Se aplica el criterio de la [IGR-RT 1.9, tabla 4.2.2](https://www.ign.es/resources/IGR/Transporte/ModeloF%C3%ADsico_IGR-RT_V1_9_publicado.pdf#page=93) para distinguir la troncal de las vías de estación.

- **140360010.** La referencia empieza en el andén de Antequera-Santa Ana antes del punto de parada. Se exige el código 02003 en la 030 y la 036, la correspondencia de los dos segmentos, la continuidad en el andén y la distancia al eje del IGN. Solo se toma de la 030 la llegada desde el inicio de la referencia hasta la parada común.
- **140360050 y 140360060.** Se usa el tubo de Quejigares identificado como operativo. El enlace FFCC_TR180000000367 está en servicio y el 195 figura en construcción. Las bocas del túnel de la vía 209507609 distan menos de 60 cm del eje sur. En el interior la separación supera los 76 m. Al este se sigue la transición de Riofrío a la vía de tres carriles y se vuelve a la referencia de Adif al coincidir los trazados. Para asignar las longitudes se conserva el límite de cada sección en el catálogo, con el cambio de plataforma sobre el itinerario operativo.
- **140360080.** La aguja 2197304225 del paso de vía mixta a estándar precede en unos 60 m al límite del catálogo. Los 388 m siguientes del eje de 1.435 mm coinciden con la vía 209518638 a menos de 2 m. Hacia La Chana se compara la vía de 1.435 mm con la ibérica de la 464. Cerca de la aguja 10958058855 los dos ejes se acercan hasta impedir distinguirlos por distancia. Para acreditar el extremo se exige además que el visor reproduzca la entrada y la salida de esa aguja, vías 974035100 y 530607039, y que los metros pendientes estén dentro del último arco comprobado. El puesto de Íllora divide este tramo sin alterar las paradas.

Las [pruebas](test_granada.py) cubren la identificación del tubo, los empalmes, las transiciones de ancho y los casos en que falta la continuidad. La [adjudicación de la segunda vía del 5 de agosto de 2026](https://www.adif.es/w/adif-av-adjudica-obras-duplicacion-46km-via-lav-antequera-granada) se registra en dos zonas y no añade longitud en servicio.

### El triángulo de Gobantes

Los tramos contiguos a las agujas B0201 y B0105 alcanzan geométricamente los dos accesos a Santa Ana. Para los trenes que usan la 014 el [cotejo de horarios](contraste_horario.py) solo los descarta si el patrón independiente exige la sucesión 140300075, 140140100 y 140360020 en el sentido correcto, o la inversa. Se exige el enlace en el camino comercial, la correspondencia de las paradas en orden y un recorrido sin otra opción. Se rechazan el paso por la estación 02003, los accesos 140300065 y 140360010, la pérdida de un arco y un segundo ciclo. Los [casos de prueba](test_gobantes.py) abarcan ambos sentidos. Este control no cambia la importación.

## La salida de Monforte y el acceso a Murcia

En [#648](https://github.com/ebotiab/Oniel/issues/648) se revisan juntos los ejes 046, 336 y 352 del inventario. Para distinguir las vías, [orihuela.py](orihuela.py) comprueba el ancho y la situación de los arcos del IGN, sus extremos y su correspondencia con los originales fechados de Adif y OpenStreetMap.

- En la bifurcación de Murcia, la V68 representa la vía sur de la 046. El visor sigue la norte. Se acepta el intervalo interior cuando ambas vías van a la misma línea y se las puede seguir de un extremo a otro. La 042 continúa hacia Alicante y queda fuera de ese cómputo. En Callosa se contrasta la curva del túnel con Adif.
- Entre Orihuela y Beniel la V68 superpone parte de la 046 y la 336. Se comprueba cada tramo con la vía de su ancho en la IGR-RT. Se mantienen los metros de referencia del gestor y los dos itinerarios, uno de 1.435 mm y otro de 1.668 mm. Se vuelve a medir con el mismo criterio la versión inicial del mapa, que ya dibujaba la 046. Por eso cambian también los kilómetros acreditados de partida.
- En Murcia del Carmen el acceso de la 354 y la 320 se encuentran dentro de la dependencia 61200. El límite de las dos secciones de Adif está más allá de la topera de ancho estándar. Los metros comunes se reconocen por el trazado del andén desde el punto de viajeros hasta ese límite. La 046 termina en la estación. Se excluyen los arcos que el IGN aún marca en obras. Los trenes que continúan desde Alicante a Cartagena pasan dos veces por el acceso. En el recuento de servicios en un mismo tramo cuentan una vez.

Las [pruebas](test_orihuela.py) comprueban estos límites y la separación de ambos anchos. Para los avisos de horario del 15 de diciembre se conserva la [discrepancia del 14123](https://github.com/ebotiab/Oniel/issues/626).

## Las estaciones y bifurcaciones del Eje Atlántico

[La revisión de #652](https://github.com/ebotiab/Oniel/issues/652) abarca la vía directa de Vigo-Urzáiz a A Coruña, el itinerario desde Redondela y las variantes por Portela y por Padrón. [eje_atlantico.py](eje_atlantico.py) parte de los PK y el trazado de Adif. Comprueba los arcos de la IGR-RT del IGN en servicio, el ancho ibérico, las agujas y la continuidad de las vías de [OpenStreetMap](https://www.openstreetmap.org/copyright). En [fuentes.json](fuentes.json) figuran los originales de cada consulta del 20 de diciembre de 2026.

- **Vigo-Urzáiz.** En la 850 el origen cartográfico queda 148 m más allá del punto de parada 6327458784. Como en otras estaciones término, se conserva esa parte de la sección en el catálogo, fuera del recorrido de viajeros. La relación por Guixar no pasa por la estación subterránea.
- **Pontevedra y Portela.** En dos curvas al norte de Pontevedra-Universidade la polilínea del gestor se desvía de los arcos del IGN. Los extremos del tramo San Amaro–Faxil de la V68 se prolongan unos 400 m a cada lado de las agujas. Se reparten los trazados entre las secciones contiguas y se respetan los 4.081 m y 4.100 m nominales de las dos alternativas. La 824 enlaza directamente las agujas 1985546356 y 5528007112. La 828 utiliza la vía por Portela y el enlace 296849482 de 219 m, que la une a la 824 en Faxil. No sigue por la vía antigua hacia Portas.
- **Distinción de las dos vías.** Para el cuerpo de cada variante se exige al menos tres metros de ventaja sobre la otra. Al converger, esa distancia tiende a cero. Solo se acepta el extremo contiguo a la aguja cuando se ha identificado toda la trayectoria, en orden y en los dos sentidos, incluidas las dos puntas del desvío. Los intervalos que precisan esta comprobación se registran en `geometría.json`. Un hueco interior impide aplicarla.
- **Padrón.** Los dibujos de la 818 y la 824 llegan juntos hasta B2302. Los 219 m desde la aguja 6150637679 pasan a la salida común de la 824 hacia Osebe. Se descuentan de la llegada de Padrón y se mantiene la longitud conjunta de las dos secciones de la 824. Se aplica el mismo reparto a todas las versiones del visor.
- **Túneles.** En los dos accesos a Vilagarcía y en los túneles de Peneda Branca, Viris y Monte de Uceira, entre Ordes y Uxes, se contrastan las bocas con las vías de OpenStreetMap y el trazado intermedio con la V68. El mapa conserva las bocas y usa las curvas del IGN. La vía por Padrón pasa por el túnel al sur de Vilagarcía si se llega desde Pontevedra, pero evita el túnel al norte de esa estación.

## La entrada en Santiago desde Ourense

[El contraste de #654](https://github.com/ebotiab/Oniel/issues/654) sigue la 082 de Ourense a A Grandeira y la 822 hasta Santiago, además de la vía convencional por O Carballiño. [santiago.py](santiago.py) cruza las secciones de la V68 con la IGR-RT del IGN y las vías de [OpenStreetMap](https://www.openstreetmap.org/copyright). En [fuentes.json](fuentes.json) se pueden reproducir las consultas del 20 de diciembre de 2026.

- **Túneles.** Se contrastan las bocas y el trazado interior de A Burata y Outeiro en la 082 y de ocho túneles de la vía convencional por Maside, O Carballiño, O Irixo y Vedra. Se comprueba el ancho y la situación de servicio de los arcos. Las distancias para el cómputo se mantienen en la referencia de Adif.
- **Conxo y Río Sar.** Las agujas 470323194 y 1566507644 identifican los puntos de bifurcación y de reunión en la 842. Las secciones de catálogo terminan a unos 69 y 165 m de ellas. Se asigna a cada brazo solo la parte que le corresponde, incluida la parte común por el lado de Río Sar. Se comprueba la vía 143163375 entre las agujas. El acceso directo a Vigo y la entrada con inversión de marcha en Santiago se distinguen aun cuando el tren no tenga parada intermedia.
- **Estación de Santiago.** La relación de la 822 llega a la aguja 1567271653. Se comprueba su continuación por la vía 4 hasta la proyección del centro de la estación 12768629140. Se contrasta también con el punto de parada 6080824998 en la misma vía. La comprobación de la infraestructura no decide qué tren toma el enlace.
- **Vigo – Barcelona.** En los dos sentidos la inversión en León exige una parada comercial y dos pasos opuestos por el mismo acceso. El cambiador de Zaragoza se acredita por la sucesión de secciones de la 200 y del enlace a la 054. Una celda próxima a la aguja del CIM no acredita la entrada directa por la 200. Las paradas, los permisos, las horas, los tramos y cada paso de vuelta se contrastan por fecha.

## Olmedo, Medina del Campo y Zamora

La [revisión de la 982 y sus enlaces](https://github.com/ebotiab/Oniel/issues/655) usa la longitud de catálogo una vez por plataforma. [El control de los empalmes](olmedo.py) distingue las dos vías de Olmedo, las bocas de Os Casares y los dos anchos de Zamora. Los estados de la IGR-RT se leen por arco. La indicación de desuso de una geometría por sí sola no determina el estado del servicio.

- **Medina AV.** La 982 y el itinerario hacia Salamanca comparten 760 m desde la referencia de la estación hasta la aguja 4934361912. Se dividen los 47.904 m oficiales de la sección sin cambiar su suma. La 190 y la 188 se miden sobre las vías enlazadas entre la aguja, el cambiador 4934361918 y la incorporación 2232327713 a la 120. Los dos brazos miden 461 y 2.953 m. Los extremos de las polilíneas administrativas ocupaban parte de la 982 y de la 120. La corrección descuenta 709 m del total único. En la 120 se trasladan 186 m de una sección a la siguiente al fijar el punto de unión, sin alterar los 24.640 m de ambas.
- **Zamora.** La 820 y la 982 conservan sus salidas distintas de 490 y 475 m. Comparten los 2.405 m de la 982 entre las agujas 6386777927 y 6386828902. En esta plataforma el IGN no da el ancho nominal. Se exige el código de vía mixta de Adif y los dos anchos en cada arco de OpenStreetMap.
- **Valorio.** La vía de ancho ibérico sigue los arcos en servicio hacia Carbajales. Se comprueba que la polilínea V68 aún recorre parte de la alineación que el IGN identifica como en desuso. Solo se contrasta el trazado en servicio y se conserva la longitud oficial entre dependencias.

## Los dos túneles ibéricos de Madrid

La [revisión de Sol y Recoletos](https://github.com/ebotiab/Oniel/issues/658) separa las secciones 033000010 y 039000010 de Adif. La primera mide 8,528 km de catálogo. Los ocho ejes consecutivos de la IGR-RT del IGN en servicio y de ancho ibérico quedan a menos de cinco metros de la geometría de esa sección. Las dos líneas tienen andenes distintos en Nuevos Ministerios. Sol queda como lugar de paso, sin parada comercial de los trenes incluidos.

[Adif, 1 de marzo de 2024, p. 2](https://www.adif.es/o/pdf/prensa?pdf=c5fe8566-75ef-8972-6309-0843e148d386#page=2) sitúa por Sol los servicios de Media y Larga Distancia de ancho ibérico que conectan Chamartín con el sur y Levante. Se distinguen de los regionales con parada en Recoletos. La falta de una parada intermedia por sí sola no determina el camino.

Desde este directorio, `python sol.py` reproduce la selección de [posiciones de Renfe](originales/posiciones-sol/fuentes.json) del 16 al 19 de diciembre. En `salida/sol/posiciones.tsv` hay 112 puntos de 24 números de tren en 57 combinaciones de número y día a menos de 5 m de la 300 y a más de 100 m de la 900. Se deduplica cada coordenada por número y fecha de consulta. La hora de la cabecera figura aparte. Las posiciones pueden ser estimadas y sirven para contrastar el recorrido. Los horarios y la vigencia se comprueban con los calendarios de cada edición.

En el [plan de refuerzo de Renfe](https://www.renfe.com/content/dam/renfe-viajeros/home/pat_madrid_puertollano_3dic.pdf), nota 1 de ambas páginas, se reconoce el 18170 por la salida de Atocha a las 13:11 y la llegada a Ciudad Real a las 15:49. Continúa por carretera hasta Puertollano (16:19). En sentido inverso el autobús sale a las 14:05 y el 17041 lleva a los viajeros desde Ciudad Real (14:35) hasta Atocha (17:23). De la ventana del 15 de diciembre al 24 de enero, solo los días 15 y 16 el GTFS une esos autobuses a los regionales. Desde el [restablecimiento de los Avant](https://grupo.renfe.com/es/es/sala-de-prensa/noticias/2026/12/renfe-restablece-totalidad-servicios-avant-ciudad-real-puertollano) el 17, ambos regionales mantienen Ciudad Real como extremo. Se cotejan en tren los 16 tramos de Chamartín a Ciudad Real por Sol y Alcázar en los dos sentidos durante los 41 días. La comprobación del 20 de diciembre de 2026 reproduce el PDF `refuerzo` de `fuentes.json`. La nueva consulta de la nota de Renfe (`avant-reapertura`) devuelve la misma fecha de restablecimiento, con SHA-256 `fc640545f11d7b82503238b0df3fe700f57461c8ca6ad119ecb4d49c59e8a2c7` del HTML.

## Enlaces del Pasillo Verde con Recoletos y el Henares (#657)

[La comprobación de la travesía de Madrid](travesia_madrid.py) recorre la 910 y la 900 con las geometrías de IGR-RT obtenidas el 20 de diciembre de 2026. Para los trenes 17100 y 17106 se sigue la vía que llega a Atocha desde Príncipe Pío. Hasta la bifurcación de Santa Catalina las dos vías están próximas, pero a la entrada de Atocha hay alrededor de cien metros entre los dos itinerarios. En el enlace se cotejan los aparatos de vía de OpenStreetMap y se cuenta una sola vez la plataforma. Los trenes que salen en el sentido contrario desde Atocha no se prolongan hasta Príncipe Pío.

La referencia de Recoletos termina en la vía 8 de Chamartín. El registro del ancho del arco 114 del IGN no se pudo descargar. Su trazado coincide a menos de cuatro metros con la vía de 1.668 mm de OpenStreetMap. Se contrasta también la llegada por la vía 10, representada en el visor. El inicio de la 200 se localiza en los andenes de ancho ibérico de Chamartín.

La comprobación de los regionales del Henares conserva por separado la 930 por Vallecas y el acceso por la línea de contorno. Los horarios de este corte no acreditan un recorrido ferroviario de Media Distancia por la 930. Se conserva la referencia para poder detectar un cambio de itinerario.

## Qué días se observa el paso por Conxo (#660)

[El contraste de posiciones](conxo.py) emplea los ejes de Adif y los mensajes de Renfe conservados por [Valfiguer](https://trenes.valfiguer.com/datos). Se comprueban los 42 días del 8 de noviembre al 19 de diciembre de 2026. Para cada sentido se exige ver en diez minutos la rama anterior, un punto de la 842 a cinco metros o menos de la línea y a más de cincuenta de las otras vías, y la rama posterior. El tren debe conservar su identificador de emisión. La entrada hacia la estación de Santiago hace incompatible el paso directo. Se cuentan pares distintos de día y número, según la recepción del mensaje en hora peninsular.

`uv run python conxo.py` reproduce la lista de 23 pasos hacia Vigo y 29 hacia Ourense. Las columnas indican fecha, tren, identificador de la emisión, hora anterior, hora del punto interior, hora posterior y distancias en metros a la 842 y a la siguiente sección más cercana. Para el horario se contrasta el número, el día, el sentido y la secuencia completa de paradas. El identificador de la emisión en directo puede diferir del de la edición del GTFS que rige ese día.

Las posiciones pueden ser estimadas. No se asigna a otras fechas el itinerario de los días observados. El 11 y del 15 al 19 de diciembre hay evidencia en ambos sentidos. El 10 de diciembre no se acredita ninguno. El 17 de noviembre se conservan las fuentes que ya documentaban ambos pasos.

El [registro del extracto](originales/posiciones-conxo/fuentes.json) conserva las direcciones, las huellas SHA-256 de los originales comprimidos y las de cada bloque de filas. Para repetir la selección, en un directorio con las descargas nombradas `AAAAMMDD.csv.gz`, se llama a `conxo.extraer(ruta, destino)` con dos objetos `Path` y un destino nuevo. El fichero de trabajo contiene las 23.314 filas íntegras de los dos números, con una sola cabecera. Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer). Consulta del 20 de diciembre de 2026.

## De Recoletos a Pinar de las Rozas por Pitis (#664)

En Chamartín, la vía 100 de la estación tiene topera. El [control de la línea 100](pinar.py) comprueba la vía 10 de ancho ibérico hasta la aguja 10560524312. La vía de andén que utiliza Adif V68 se contrasta con cuatro arcos del IGN. Para medir la salida de los trenes que atraviesan la estación se exige el mismo punto final de la 900 y de inicio de la 100. Se usan las vías de paso de OpenStreetMap hasta que se aproximan a menos de cinco metros del eje de Adif. Son 1.078 m en la escala de la sección 011000010. El resto, hasta Ramón y Cajal, se compara directamente con V68.

En la entrada de Pinar, V68 sigue la vía sur. Entre la separación de las vías y la estación se comprueban dos cadenas continuas del IGN, sus anchos, sus estados y la posición de cada una en OpenStreetMap. Las vías se separan hasta 281 m al cruzar el acceso de Las Rozas. Los primeros 11.650 m de 011000025 siguen medidos contra V68. El arco 5 lleva hasta la bifurcación por el norte y los siguientes hasta la perpendicular al extremo de 011000040 en Pinar. Se conservan por separado los 1.342 y los 1.971 m de las dos secciones de Adif. Se exige además el paso por la aguja 2131478198 de camino a Las Matas, fuera de estos intervalos. En Las Matas, OpenStreetMap identifica el escape 1227678077 de 86 m entre dos agujas. Se comprueba su continuidad al norte de Pinar sobre 3.916 m de las vías generales de la 100 y su coincidencia con el eje de Adif. Este control no añade longitud. Los [casos de prueba](test_pinar.py) excluyen los saltos de vía, las llegadas sin continuación y las salidas por otro andén.

La representación común de las dos vías no identifica la asignación del andén de cada tren. Se mantiene separado el acceso de la 910 desde Príncipe Pío. Compartir una estación con Cercanías no añade sus servicios al inventario.

## De Ávila a Salamanca y La Alamedilla (#665)

En Ávila las referencias de las líneas 100 y 122 de Adif no sitúan el inicio de la sección en el mismo punto. La de la 122 empieza 44 m antes de la dependencia 10400. Desde ella hasta la aguja de Cardeñosa hay 494 m en una escala y 486 m en la otra. Para sumar la red se pasa a la escala de la 100 solo el intervalo compartido, incluidos los 44 m anteriores a la estación. El resto de la 122 conserva su propia medida. Se recalculan tanto el inicio como la red publicada.

Se comprueban las troncales de Adif V68 y la IGR de redes de transporte del IGN con las vías de OpenStreetMap. El [escape de Ávila](https://www.openstreetmap.org/way/400877193) enlaza las dos vías antes de la [aguja de Cardeñosa](https://www.openstreetmap.org/node/2055712107). En Salamanca, la [entrada desde Peñaranda](https://www.openstreetmap.org/way/400830393) se une a la vía procedente de Medina antes de la estación. El [cotejo](salida_avila.py) revisa por separado los anchos, la situación de servicio y la continuidad en las agujas. Los originales llevan fecha, atribución, licencia y huella en [fuentes.json](fuentes.json).

En el GTFS de Renfe de 19 de diciembre de 2026 hay 406 llegadas entre esa fecha y el 24 de enero de 2027. Se reparten entre Príncipe Pío (236), Valladolid (133) y Palencia (37). Las dos últimas paradas solo admiten bajadas. Los regresos parten de Salamanca. El [control de la oferta](alamedilla.py) fija las siete secuencias de paradas de los trece números con las horas, permisos, fechas y excepciones de las ediciones vigentes. Un cambio o una circulación en el otro sentido obliga a repetir la revisión. El verificador consulta en los dos sentidos la vía única de 30100 a 30110. La posibilidad de recorrer la vía no añade un servicio desde La Alamedilla al horario.

## Llamaquique y Gijón-Sanz Crespo (#667)

Las secciones 061300210 y 061300220 de Adif sitúan Llamaquique 47 m al oeste de su propia dependencia 15218. Para localizar los andenes se han cotejado la dependencia, la [ficha de Renfe](https://data.renfe.com/files/estaciones/FichaEstacion15218.pdf) consultada el 20 de diciembre y la parada 30547241 de OpenStreetMap. Las tres posiciones quedan a menos de 2 m entre sí. Los ejes 1039 y 139 del IGN siguen a la cartografía de tramos de Adif, también dentro del túnel. Las dos vías de OSM siguen juntas, a menos de 5,3 m una de otra. Se cotejan en el acceso sur y, al norte, junto al andén de Oviedo. Se revisan los dos tramos del visor que se encuentran en Llamaquique.

En Gijón se conserva la referencia de Adif hasta después de La Calzada. Se comprueba el solape con los arcos 833, 462 y 1365 del IGN, de 1.668 mm y en servicio, y se llega por ellos hasta la parada 3246986211 de OSM. Las vías vecinas del IGN 931 y 2300 figuran como estrechas. En estos dos arcos el dato del ancho en milímetros está vacío. El control impide trasladarles los trenes de ancho ibérico.

Se mantienen los metros de Adif y el mismo margen de cotejo en todo el recorrido. La revisión comprende 112 m antes de Llamaquique, 396 m hacia Oviedo y 373 m en Gijón. Los 881 m pertenecen tanto al eje de la rampa (130) como al de la variante (984). El cálculo de la unión solo los cuenta una vez. No se asigna a un tren concreto una vía de andén. Las diferencias de itinerario por Villallana y Olloniego se estudian por separado.

## Plasencia de Jalón y la salida hacia Grisén (#668 y #310)

El [control](jalon.py) usa las vías de OpenStreetMap y comprueba su correspondencia con los trazados, anchos y estados del IGN antes de cotejar el dibujo de la aplicación. La norma [NAV 7-1-6.0 de Adif, pág. 26](https://www.adif.es/documents/20124/36023047/NAV7160_ED1_FC1.pdf/e23708e1-e2be-93cb-7a7b-06412a1abb5b?t=1730390292464#page=26) distingue las dos vías de la 052. Se conserva la longitud de referencia de Adif AV, 3.822 m para el conjunto de ancho estándar. Los dos brazos se juntan unos 442 m antes del cambiador 70715.

En la 282 se mide desde el cambio de ancho hasta la incorporación física a la 200. Resultan 872 m de vía de ancho ibérico en EPSG 25830, frente a los 1.400 m de catálogo hasta A7070. La parte ya contada en la 200 deja de sumar por segunda vez. Se desplazan los cortes de la 050 y la 200 hasta las respectivas agujas. Se conservan las longitudes totales de las dos líneas. Los [controles](test_jalon.py) recorren el enlace en los dos sentidos.

El recorrido de Madrid a Pamplona y el de Madrid a Logroño se separan de la 200 en Grisén. Las posiciones del [16 de diciembre](registro/posiciones-15-16/por-revisar.tsv) de los trenes 00601, 00605, 00606, 00609 y 00610 caen en la 702, por la que se llega a Cabañas de Ebro. Se añaden los 5.846 m de la 702 al objetivo y se descuentan 528 m de la 282. El cambio neto es de 5.318 m sobre la misma base inicial y actual. Sigue pendiente la posición de la bifurcación en Grisén. La 702 queda sin correspondencia de producción.

## Las tres agujas de Espelúy (#672)

`espeluy.py` coteja el triángulo de las líneas 400, 402 y 404 con la tramificación V68 de Adif, las vías del IGN y los nodos compartidos de OpenStreetMap. Los trenes desde Linares-Baeza acceden al ramal de Jaén por A5030 y A0300, sin pasar por la estación de Espelúy. Desde Andújar pasan por la estación y toman la 402 en A5031. Los dos recorridos comparten el camino desde A0300 hacia Mengíbar.

La 404 tiene 937 m en la longitud de referencia de Adif. El dibujo de la vía mide unos 960 m. Entre las tres fuentes, el desplazamiento de los extremos llega a 24 m. Se conservan las longitudes de Adif en los tres lados y se exige la continuidad en cada fuente. El tramo entre la estación y A5031 solo cuenta en la 400. El aviso de transbordo de Renfe entre Almuradiel y Jaén permite identificar la 404 como tramo sin trenes de viajeros durante el corte. Se conserva el enlace en la cobertura de vía y se excluye el autobús del recuento de trenes.

## El Cortijo, Miranda de Ebro y Bilbao-Abando (#674)

`miranda.py` contrasta V68 con la IGR-RT del IGN y la relación de la 700 en OpenStreetMap. En El Cortijo se exige que el arco de 1.003 m siga la curva del túnel de Adif y coincida con ambas bocas. En Bilbao se comprueba la parada de tren de la vía 3 de Abando. La referencia entre esos puntos sigue siendo la longitud de Adif.

El acceso de Haro a Miranda tiene 535 m hasta la aguja con la línea 100. Desde la aguja hasta 11200 las dos líneas comparten la misma arista de 1.364 m. El [plano A3.3 de Fomento e Ineco](https://cdn.fomento.gob.es/portal-web-drupal/anejo_03_configuracion_funcional_vf_LAV_BV.pdf#page=35), consultado el 20/12/2026, distingue los andenes de viajeros y la salida a Bilbao por el Bayas. La posición que se publica proyectada sobre el eje de Adif no permite identificar la vía de andén.

La rama de viajeros se comprueba con siete vías seguidas de la 700 y cinco arcos operativos del IGN. El IGN deja vacío el ancho del conector de 111 m. En él se contrasta el trazado con las vías de ancho ibérico de OpenStreetMap. El cómputo arranca a la altura de 11200, sin añadir la separación lateral entre grupos de vías. Hasta el reencuentro con V68 hay 1.840 m por el sur frente a los 1.451 m de la geometría anterior. Por diferencia sin redondear se añaden 390 m a la sección de salida y se sustraen 1.441 m de la 700 en la llegada. El objetivo en estudio disminuye 1.051 m. El inicio se recalcula sobre la misma base.

## Regional de Zaragoza a Miranda de Ebro (#676)

El [aviso de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/noviembre/autobuses-logronyo-miranda-de-ebro), consultado el 20/12/2026, identifica el 37437 con el 00437 y el 37438 con el 00438. La edición del día 19 acredita las siete paradas en orden y los horarios útiles de ambos billetes en las 37 fechas por sentido. `plazas.py` controla esos 74 casos. `verificar_servicio.py` exige la misma secuencia y el mismo sentido de paso por los tramos del tren comercial.

Delicias se alcanza por las vías de ancho estándar del Intercity que une Bilbao y Barcelona. Los dos recorridos de Media Distancia utilizan el cambiador de la 060 y comparten la vía con la alta velocidad. La coincidencia no añade kilómetros al total único. Otros regionales entran en la estación por la línea convencional. Las ediciones históricas se conservan por separado.

## Santa Marina, El Chaparral y San Nicolás (#677)

`extremadura.py` comprueba las dos bocas del túnel de Santa Marina y el eje entre ellas con V68, el IGN y la vía 1046547750 de OpenStreetMap. En los primeros 3.274 m la distancia al eje de Adif no llega a 30 cm. En el último lado del IGN llega a 6,20 m. Se conserva la longitud de referencia de la sección de Adif.

En El Chaparral la aguja 8047113244 separa la vía hacia Plasencia de la directa hacia Arroyo de la Herrera. La 530 gana 50 m y las líneas 536 y 534 ceden 50 y 51 m, respectivamente. El arco 100000000738 del IGN aún figura en construcción. La declaración de Adif AV y la circulación documentada en el [enlace de la 534](https://github.com/ebotiab/Oniel/issues/323) acreditan la vía en servicio.

En San Nicolás se sigue la conexión de la 026 a la 520 por las vías 209319222 y 1340595094. El cálculo deja fuera la prolongación en obras. El camino entre la aguja 5481366964 y el límite B3760 se cuenta solo en la 520. El desvío de los trenes que paran en Montijo y la duda sobre el 17031 se controlan por separado en [#607](https://github.com/ebotiab/Oniel/issues/607).

La última aproximación por la 520 antes de la aguja de San Nicolás se acerca a menos de tres metros de la 026. El cotejo por distancia se detiene a 146 m de la aguja. Para aceptar el resto se exige reproducir por separado las dos ramas de acceso de OSM (vías 1072835215 y 1340595094) hasta el nudo 5481366964, con sus sentidos, longitudes y trazados dentro de 10 cm en los archivos detallados. Esta es la tolerancia de la comparación de coordenadas del visor con las del original. La precisión del levantamiento real es distinta. Se conserva el contraste con Adif V68, el IGN y el recuento único después de la aguja.

## Bilbao-Matiko a Pasaia (#679, #375)

Para medir la E1 se toma el sentido hacia Bilbao de la relación 7353812 de OpenStreetMap. El visor usa el otro sentido, salvo el paso de Elgoibar por la vía general. `bilbao_pasaia.py` parte de los dos originales y de 17 consultas de la IGR-RT del IGN. La medida entre las 50 paradas es de 117.904 m en ETRS89 / UTM 30N. La comprobación de la plataforma consta en la revisión de la E1. Las vías paralelas de la misma plataforma cuentan una vez.

`recorte_e1.py` recibe como argumentos el ZIP de entrada y el ZIP por crear. Para repetir la selección, se compara la huella de entrada con `recorte-ets.json`. Es la edición del 19 de diciembre obtenida el 20 a través de Transitous y comprobada de nuevo el 21 a las 00:03 de Madrid. Es una transformación de terceros del horario de Euskotren. El [catálogo del CTB](https://data.ctb.eus/en/dataset/horarios-servicios-euskotren) documenta la licencia CC BY 4.0. El extracto conserva los horarios, días y paradas de los servicios elegidos. Las cabeceras, los motivos y los casos sin resolver se pueden comprobar en `contraste_euskotren.py` y `registro/euskotren-375/`.

Hay 506 viajes interurbanos con 18 patrones y 987 circulaciones en 22 días desde el 19 de diciembre. De la E1 se excluyen 998 viajes de proximidad. La selección ampliada incorpora ocho viajes de tres patrones contrastados por paradas y calendario en [#704](https://github.com/ebotiab/Oniel/issues/704). Los 15 laborables del 4 al 22 de enero carecen de calendario utilizable. En el sentido Bilbao hay diferencias en Arroa-Zestoa que impiden dar por cerrados los horarios. Las fechas incompletas se marcan sin rellenar paradas ni prolongar la vigencia. Se mantienen los 18 patrones fuera de la cifra de horarios verificados hasta resolver las diferencias.

La revisión de [los tres recorridos cortos](https://github.com/ebotiab/Oniel/issues/704) se reproduce con `uv run python cortos_e1.py ida.pdf vuelta.pdf` y los dos cuadros que figuran en [las fuentes de la E1](registro/euskotren-375/fuentes.json). Se utiliza Poppler para leer los PDF publicados por Euskotren. El cuadro de Matiko a Elgoibar recoge la salida de Durango de las 06:09 y el de Pasaia a Matiko la salida de Elgoibar de las 07:19. Coinciden al minuto las 13 salidas de cada relación, incluida la última hora de las 07:58 que la copia expresa como 07:58:59. Comparten la sección de Zaldibar a Ermua entre el Duranguesado y el Bajo Deba. La lanzadera local de Ermua a Eibar aparece en cuadro propio y se excluye.

La copia de Transitous acorta en Durango la salida de Eibar de las 20:41 del 24 y 31 de diciembre. Coinciden incluso los segundos de llegada y de salida en las once paradas hasta Durango con el tren a Matiko de los días 21, 22, 23, 28, 29 y 30. Esta excepción solo figura en la copia. No se asigna al tren un destino en Bilbao en esas dos fechas. `cortos_e1.py` exige los tres sentidos, las fechas exactas y la secuencia completa. La primera selección del día 20 queda en el registro de fuentes y se comprueba que la del 21 la contiene íntegra. El recuento por estación une las dos variantes de andén de Eibar a Matiko.

### La inversión de los Intercity en Miranda de Ebro (#681)

Los 04687 y 04786 paran en Miranda entre Burgos y Haro. La [regla de itinerario](criterios/itinerarios.tsv) une las líneas 100 y 700 en la estación 11200. En ambos sentidos el tren llega desde la aguja de Haro y sale hacia la misma aguja. Se [comprueban](test_miranda.py) dos pasos consecutivos en sentido contrario por los 1.364 m finales de la sección 011000310. La infraestructura se mide una vez. Al cotejar el horario se exigen los dos pasos en su orden y la parada intermedia. Los intervalos de paso en la aguja son estimados.

### Villallana y El Padrún el 19 y el 20 de diciembre

Las 36 capturas de posiciones de Renfe (CC BY 4.0) aportan 22 muestras distintas por el Lena, diez por los dos tramos de la 132 y cuatro contradictorias del 12100. Las del 12100 se conservan para explicar la discrepancia. No se asigna a la variante con esas posiciones. La hora de consulta está en `fuentes.json` y la marca del mensaje en el original. En estas capturas la cabecera figura aproximadamente una hora antes. En todos los casos seleccionados coinciden las dos fechas en Madrid.

En `test_inventario.py` se proyectan los puntos en ETRS89 / UTM 30N y se contrasta la distancia a cada trazado. Una coordenada compartida por dos secciones o por varias ramas cuenta una sola vez. La coincidencia con el eje de Adif es indicio de una posición proyectada. La comprobación de horario de `contraste_horario.py` solo sustituye el itinerario estimado de El Padrún en el sentido, número y fecha observados. No completa por simetría la vuelta ni asigna un tren sin evidencia a la 132.

## Cáceres, Mérida y la doble conexión de Montijo (#684)

Se contrasta el eje de salida de Cáceres de la 026 con la 518 a partir de las agujas y la secuencia de vías de OpenStreetMap. Las posiciones de Renfe de los días 19 y 20 de diciembre distinguen ambas alternativas en ambos sentidos. Son puntos proyectados que confirman esos pasos, sin demostrar la ausencia total de circulación por la 518.

Cuatro patrones pasan por Cáceres, entran en Mérida y vuelven a Aljucén. Las secciones del inventario exigen después los enlaces de La Isla y de ambos extremos de Montijo. Una celda geográfica alcanza a veces también la vía directa. Se exige la cadena de secciones con su sentido y cada tramo del visor antes de descartar las ramas vecinas. El 18770 llega desde Guareña y pasa una sola vez por Aljucén. Los trenes de La Garrovilla y el 17031, en estudio en #607, no se asimilan a estos recorridos. Véanse también [las observaciones de Montijo y Guadiana](registro/montijo/por-tren.tsv).

## Pravia (#686)

Las líneas 740 y 762 de V68 llegan a la dependencia 05325. Su coordenada se sitúa unos 45 m al sureste de la parada del tren. Las relaciones 2063423 y 5363066 de OpenStreetMap recorren en sentidos opuestos la misma cadena de cinco vías. Ambas paran en el nodo 3649543198. El recorrido incluye la conexión transversal y unos 99 m de una vía marcada como apartadero. Se usan porque forman parte del recorrido de viajeros en ambos sentidos, sin añadir las demás vías de la estación ni asignar un andén a cada tren.

`pravia.py` contrasta los dos accesos con ocho arcos de la IGR-RT del IGN mediante muestras cada medio metro como máximo. La tolerancia es de 2 m. Los empalmes con los ejes de Adif se sitúan a menos de un metro de los nodos 11200051986 y 3649544028. Se conservan las longitudes de catálogo de ambas secciones, referidas a la misma dependencia. El itinerario por la 762 se lee al revés al viajar hacia Trubia. La comprobación no incluye los servicios de Cercanías de la estación.

### Cabecera de la 468 en Antequera AV

El [contraste de la vía 11](anden_antequera.py) separa las dos plataformas de la dependencia 02030. Para el regional que pasa por La Verónica se exige la parada 13926894318 de la vía ibérica 958176877. La topera se encuentra unos 62 m más adelante. Ni el centro del edificio ni los andenes de ancho estándar de la 036 marcan el fin del trayecto. Se conserva la longitud de referencia de Adif para la sección 044680020, de 2.300 m. La [prueba de la cabecera](test_anden_antequera.py) comprueba el extremo físico común a llegadas y salidas y rechaza el centro y la topera.

## Dos billetes regionales en el Intercity de Salamanca a Zaragoza (#698)

Las relaciones de servicios comerciales publicadas por Renfe para los días [10 y 12 de noviembre de 2026](https://grupo.renfe.com/content/dam/grupo-renfe/sala-de-prensa/sala-de-prensa/general/pdf-y-otros/Trenes%20Servicios%20Comerciales%2010%20y%2012%20noviembre%202026.pdf) (páginas 12 y 32), [11 de noviembre](https://grupo.renfe.com/content/dam/grupo-renfe/sala-de-prensa/sala-de-prensa/general/pdf-y-otros/Trenes%20Servicios%20Comerciales%2011%20noviembre%202026.pdf) (página 18) y [17 de noviembre](https://grupo.renfe.com/content/dam/grupo-renfe/sala-de-prensa/sala-de-prensa/general/pdf-y-otros/Trenes%2017%20noviembre%20SC.pdf) (página 10) identifican tres números en cada sentido. Las cuatro relaciones se consultaron el 20 de diciembre. Las huelgas de noviembre no determinan el calendario de diciembre y enero.

El [contraste de plazas](plazas.py) identifica los itinerarios por las secuencias de paradas y horas del horario nacional. Del 19 de diciembre al 24 de enero el 37431 de Salamanca a Valladolid y el 37631 de Valladolid a Miranda de Ebro van en el 00631. De regreso el 00632 admite primero el 37632 y luego el 37432. Cada billete tiene 37 fechas. Los dos trayectos admiten distintas condiciones para subir y bajar en Valladolid. Siguen figurando los 148 billetes y fechas y los 74 trenes y fechas. Cada oferta regional abarca 17 tramos. En cada tramo se cuenta una sola vez el paso de la circulación.

La [comprobación de servicios](verificar_servicio.py) exige que todas las paradas, horas y secciones conserven el orden y el sentido del tren que acepta el billete. Para el segundo billete se comprueba que las dos ofertas no tengan en común ningún trayecto entre paradas ni ningún tramo físico. Las fechas y las partes sin billete de Regional conservan sus propios servicios.

## Plazas Avant de Galicia (#710)

Renfe reúne once pares de números en las relaciones de servicios de los días [10 y 12 de noviembre](<https://grupo.renfe.com/content/dam/grupo-renfe/sala-de-prensa/sala-de-prensa/general/pdf-y-otros/Trenes%20Servicios%20Comerciales%2010%20y%2012%20noviembre%202026.pdf>) y [17 de noviembre de 2026](<https://grupo.renfe.com/content/dam/grupo-renfe/sala-de-prensa/sala-de-prensa/general/pdf-y-otros/Trenes%2017%20noviembre%20SC.pdf>), consultadas el 20 de diciembre. Las páginas 6, 7 y 10 de esta última identifican las circulaciones. El horario del 19 de diciembre fija los productos, las fechas, el orden de las paradas, los permisos y las horas. Cuatro números de larga distancia son Avlo en esa edición (04154, 04295, 04334 y 04405). Los otros siete son AVE.

El [contraste de los billetes](criterios/plazas-20261219.tsv) identifica 331 combinaciones de Avant y día. En 303 el billete cubre ocho tramos de Ourense a A Coruña o de regreso. En otras 28 el 34475 recorre los cuatro tramos entre Ourense y Santiago. El 04475 sigue por Pontevedra hacia Vigo. Los 2.536 pasos comunes cuentan una vez y cada billete conserva sus paradas.

Se aplica el [control por servicio y fecha](verificar_servicio.py) a los dos sentidos, incluidas las excepciones. El 34345 comparte tren con el 04345 en 76 fechas, de las que 56 son posteriores al 24 de enero, con la última el 29 de abril. El [cotejo del 21 de diciembre](registro/renfe-20261221-0203) distingue estas circulaciones de la cobertura común de Renfe.

## Madrid y el enlace con Sevilla en Zafra (#712)

El [aviso de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2026/agosto/renfe-restablece-dos-servicios-diarios-zafra-sevilla-septiembre-2026) consultado otra vez el 21 de diciembre de 2026 a las 02:40 de Madrid conserva la huella de `zafra` en [fuentes.json](fuentes.json). La reanudación del 6 de septiembre es para los trenes de Plasencia y Cáceres. La conexión de Madrid con Sevilla sigue incluyendo un tramo por carretera. El aviso se consulta sin redistribuirlo.

Se cotejan la ida y la vuelta del 15 de diciembre al 24 de enero. El extremo ferroviario del 17902 y el 17907 es Zafra (40100). Se comprueba cada opción 35807 y 35902 contra el tren conservado en [programa.py](programa.py). Antes de atribuir el horario al patrón se verifican cada fecha, las 17 paradas, los permisos, los minutos y el sentido de los pasos. La inversión en Plasencia justifica 32 pasos en 31 tramos. El tramo final en la 516 hacia el sur llega al punto 65.190 de la referencia 045160010. Una parada en Sevilla, un recorrido distinto en la 516, una fecha no contrastada u otra incidencia impiden dar por resuelto el transbordo. La vigencia del horario no fija una fecha para el final de las obras.

## Barcelona–Irún por Altsasu (#713)

El [aviso de Renfe de septiembre](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2026/septiembre/renfe-garantiza-movilidad-obras-gipuzkoa) describía el transbordo de los trenes de Barcelona entre Tolosa y San Sebastián. Se ha vuelto a consultar el 21 de diciembre a las 02:40, hora de Madrid. Su huella SHA-256 es `94a5e4b56759e8bd3a24e3d7fd39d84495bdb66e074c02d55a603f2d182080e1`. No se redistribuye la nota. La [comunicación de noviembre](https://grupo.renfe.com/es/es/sala-de-prensa/noticias/2026/11/renfe-amplia-servicios-cercanias-gipuzkoa) sobre Cercanías no pone fecha al cambio de los Intercity. Las 40 salidas del 00530 y las 40 del 00533 del 16 de diciembre al 24 de enero se comprueban en los horarios de Renfe. La estación fronteriza de ambos trenes es 11600. Se validan los dos sentidos, las paradas, los permisos, los minutos y el recorrido antes de resolver la observación.

El comando `uv run python irun.py` analiza las posiciones del 16 al 20 de diciembre con las secciones de Adif V68. Una emisión debe recorrer las secciones 011000410, 415, 425, 430 y 440 en ese orden o al revés, en dos horas como máximo y sin solapes. Se eligen puntos a menos de cinco metros del eje, sin otra sección a ochenta metros. Entre Lezo-Rentería e Irún se exigen tres posiciones distintas como mínimo y un avance de seis kilómetros. Las emisiones de un mismo número y fecha cuentan una vez.

Se observan seis secuencias completas según ese criterio. El 00530 las cumple el 16 y el 17 y el 00533 el 16, el 18, el 19 y el 20. Quedan fuera el 00533 del 17, sin posición en la sección de Irún, y el 00530 del 18 al 20, con mensajes fuera de orden. Los datos se proyectan sobre la vía y no acreditan el andén, el minuto real de llegada ni la circulación efectiva de los días futuros. La consulta del [visor de Renfe](https://tiempo-real.largorecorrido.renfe.com/renfe-visor/trenesConEstacionesLD.json) el 20 de diciembre da 11600 y 71801 en ambos sentidos.

El [registro del extracto](originales/posiciones-irun/fuentes.json) conserva las direcciones y huellas SHA-256 de los cinco CSV comprimidos y de las filas seleccionadas. `irun.extraer(ruta, destino)` recibe un directorio con las descargas nombradas `AAAAMMDD.csv.gz` y una nueva ruta de salida. Se conservan las 24.157 filas completas de estos dos números en el orden de los originales y una sola cabecera. Los días se calculan por hora de recepción en Madrid. Fuente de las posiciones, Renfe Data (data.renfe.com), CC BY 4.0. Normalización de trenes.valfiguer.com (Valfiguer). Consulta del 21 de diciembre de 2026.

## Pamplona y Altsasu en la 710 (#715)

`navarra_710.py` contrasta las paradas con la cartografía ferroviaria del IGN en Navarra y con Adif V68 antes de leer el visor. Se conservan las consultas a [OpenStreetMap](https://www.openstreetmap.org/copyright) y al [servicio WFS del IGN](https://servicios.idee.es/wfs-inspire/transportes?SERVICE=WFS&REQUEST=GetCapabilities) del 21 de diciembre de 2026. Las referencias de kilometraje y los calendarios no cambian.

En Pamplona (80100) la 710 sigue por la vía 1. El control exige continuidad en el punto 6767679659 de la [relación 6842917](https://www.openstreetmap.org/relation/6842917) y del arco 610 del IGN. En Altsasu (11300) la parada de la 710 corresponde al arco 767 y las dos paradas de la 100 están junto al 657. Se contrasta el orden de las vías de la [relación 6843273](https://www.openstreetmap.org/relation/6843273) y la unión de ambas líneas al norte de la estación. El nodo 1189448456 queda a 2,3 m del eje de Adif. No se cuenta una vía adicional por cada andén. La correspondencia entre las fechas de los trenes y sus itinerarios se comprueba por separado. Los nombres comerciales de las relaciones de OpenStreetMap no determinan la oferta actual.

El resultado de `control_navarra` en el resumen separa la diferencia entre los trazados en Pamplona de la distancia entre andenes en Altsasu. También comprueba que la 100 no cambia de eje al pasar por esta última estación. Una diferencia de posición en el dibujo no equivale por sí sola a una longitud de servicio ausente.

## Ouigo desde el 15 de diciembre de 2026

El [contraste de ediciones](registro/horarios-20261222/) compara los calendarios completos y sus excepciones, incluidos los trenes de fin de semana. Se conserva el fichero del 12 de noviembre hasta el 12 de diciembre. La edición del 21 de diciembre aporta 8.963 circulaciones entre el 15 de diciembre y el 8 de agosto de 2027, en 11 rutas y 16 estaciones. La aplicación conserva el hueco del 13 y el 14 como horario no disponible.

El origen declarado es Ouigo España, [conjunto 1515 del PAN](https://nap.transportes.gob.es/ConjuntoDato/Detail/1515). La [copia del 21](registro/horarios-20261222/ouigo_2026-12-21_0920.zip) procede del archivo de terceros de [elguardagujas](https://github.com/elguardagujas/ouigo-gtfs-archive). Las 8.728 circulaciones desde el día 22 coinciden en ambas ediciones. De las anteriores, 33 solo figuran en la primera. Su ausencia en la segunda no acredita una cancelación.

## Portbou en la edición de SNCF del 22 de diciembre de 2026

El horario de SNCF descargado el 22 de diciembre a las 22:31 cubre desde ese día hasta el 31 de mayo. La comparación de [ediciones por fecha y tren](ediciones_sncf.py) con el día 18 deja 2.821 circulaciones idénticas y siete con cambios en Francia. Faltan dos TER el 22 y trece el 23. La [selección de la mañana](registro/sncf-20261222/) conserva las 2.822 coincidencias que había antes de la [retirada del 86979](registro/sncf-20261222-noche/).

El [contraste de las paradas](registro/sncf-20261222/paradas.json) confirma la anulación de las de Portbou y Cerbère del 86985 y el 86994 del 22. El único TER que el fichero mantiene para el 23 es el 86983 de las 13:46 y los [dos avisos de SNCF](registro/sncf-20261223/) lo anulan. La comparación de ediciones conserva el original. En el inventario operativo se descuenta una sola circulación. Por la discrepancia del 86967, los patrones de Portbou quedan pendientes de confirmar, sin afectar a los TGV del Pertús. El 459994 del 22 es un autocar y queda fuera de las circulaciones ferroviarias. El [histórico del día 18](test_ediciones_sncf.py) se comprueba por separado.

## Horario de Renfe del 22 de diciembre de 2026

El [contraste con la edición del 19](registro/renfe-20261222/) separa 96 altas, cinco bajas y 34 cambios. Las altas corresponden a cuatro números de autobús del plan de transporte entre Albacete y Cartagena. Se conserva su clasificación por carretera. Entre el 22 de diciembre y el 24 de enero el GTFS recoge 136 viajes en autobús por Archena. En Navidad y Año Nuevo el 11093 sale de Murcia en lugar de Cartagena. En los otros 134 viajes el plan cubre la relación completa entre Cartagena y Albacete. Las bajas afectan al 37121, al 37190 y al 37221. Los días en los que no figuran se mantienen separados de los trenes de larga distancia con los que comparten recorrido.

En la [R11](navidad_r11.py) el 15862 ya parte a las 12:35. Las excepciones de Navidad del 15866 se contrastan con sus fechas de circulación hasta el 24 de enero. El inventario conserva las ediciones anteriores y aplica el relevo por fecha de servicio.

## Horario de Renfe del 23 de diciembre

El [cotejo con el 22](registro/renfe-20261223/) separa las 210 altas de planes alternativos de las seis diferencias ferroviarias. Se añaden los regionales de Segovia del día de Navidad y se corrige la hora del 14461 en Chilches/Xilxes del 25 al 27. El AVE 02151 del 1 de enero deja de figurar. Se mantienen los pasos de la R13 que aporta el horario regional y las excepciones de Navidad.

### Relevo del GTFS regional del 23 de diciembre

El [contraste de los regionales de Catalunya](registro/regionales-20261223/) abarca del 23 de diciembre al 21 de enero. El inventario conserva hasta el 22 la edición anterior. Se comprueban 50 salidas de la R11 en el periodo de Navidad, incluidas las cuatro de Nochebuena ya confirmadas en el horario regional. Queda abierta la diferencia del 15738 entre el cuadro y el fichero del 23. Se aplican las exclusiones del 25 del cuadro de la Generalitat.

La R13 añade 90 circulaciones entre Lleida y Les Borges Blanques en nueve días. Se mantiene la incertidumbre de las fechas que carecen de oferta y los transbordos por carretera se excluyen del recuento ferroviario. Los siete fragmentos del 30505 de la R15 se cotejan con el 17505. La R16 incorpora 20 segundas visitas a L’Aldea entre el 17 y el 21 de enero. La edición regional ya excluye las dos salidas suprimidas por el cuadro de la R16.

## La vía habitual donde el horario no la dice

El [archivo de posiciones de Renfe de 53 días](registro/vias-20261223/README.md) decide la vía de los trenes de Olloniego, Villallana, Conxo, Montijo y L’Hospitalet. Los apartados siguientes conservan los contrastes anteriores, hechos fecha a fecha.

## Villallana y Olloniego por fecha de servicio

Las [observaciones de Renfe](registro/asturias-20261222/) permiten distinguir 38 pasos. De los 20 adicionales, 15 corresponden a la línea del río y cinco a la de Olloniego. El 19 y el 20, el 37190 comparte con el 04190 la vía del río. Las dos ofertas se conservan y el tren cuenta una vez en cada sección física. Los puntos incompatibles entre sí permanecen en la relación de discrepancias.

## Variantes de Asturias los días 21 y 22 de diciembre

El [contraste de las posiciones archivadas de Renfe](registro/ramales-20261223/) documenta otros 16 pasos. El 21 se ven cinco por Villallana y tres por Olloniego. El 22 se ven seis y dos, respectivamente. Algunos trenes usan ambos ramales. Las plazas del 37190 en el 04190 no suman otro tren. La evidencia es individual para cada fecha y cada paso.

## Observaciones de Conxo desde el 20 de diciembre de 2026

Los [archivos de posiciones](registro/conxo-20261222/) permiten cotejar los dos lados de la bifurcación y el paso por la 842. El 22 se comprueban los dos sentidos con las posiciones del [04515 hacia Vigo](registro/conxo-20261222/directo/) y del [04384 hacia Ourense](registro/conxo-20261222/vuelta/). La excepción de calendario del 20 retira ese tren de la relación de viajes esperados. Una fecha sin posición observada no se interpreta como una supresión.

## Regional Raiano del 22 de diciembre de 2026

El [contraste de CP](registro/cp-20261222/) conserva las horas de las paradas comerciales en Elvas y Badajoz. Las 708 diferencias entre las 1.454 combinaciones de tren y día afectan a la referencia de la frontera. Se conserva la hora publicada en las fechas del 19 al 21. Desde el 22, el paso del 481 y el 482 por el límite se identifica como estimado. El 25 no se acredita un horario para estos dos números. El [corte histórico](criterios/raiano-20261219.tsv) se conserva aparte del [vigente](criterios/raiano.tsv).

## Fin de los desvíos de Castelldefels

El [contraste de los regionales del 22 de diciembre](registro/castelldefels-348/) confirma seis pasos por ambos lados de Castelldefels. Cinco trenes iban hacia Barcelona Estació de França y uno hacia Reus. Las observaciones del 15011 solo prueban el paso al sur de Castelldefels. Esta comprobación fecha la reanudación tras el plan del 15 al 21 de diciembre. Los itinerarios de esos siete días se revisan aparte en [#365](https://github.com/ebotiab/Oniel/issues/365).

## Pasaia, Irun y frontera del Bidasoa (#753)

El [horario de Moveuskadi](registro/moveuskadi-20261222) confirma el viaje 15791310 del sábado 2 de enero de 2027. Sale de Bilbao-Matiko a las 17:52 y llega a Pasaia a las 20:55. A las 20:58 prosigue hasta Hendaia. Se incluye el tramo español por la continuidad del viaje regional. Las demás circulaciones con la etiqueta FCC y un extremo en Lezama quedan fuera del recorte. No se asigna un servicio de vuelta por analogía.

El eje BID comparte Pasaia con la E1. Incorpora nueve paradas hasta Irun Ficoba y termina en el límite del Bidasoa. El [primer contraste](registro/hendaia-20261222) documenta la investigación antes de recibir el horario del Gobierno Vasco. La referencia en dirección a Pasaia suma 13.516 m. El recorrido inverso permite cotejar la plataforma. Los tramos de doble vía se cuentan una vez.

La [edición del 23 de diciembre](registro/e1-20261223/) cubre 24 de los 40 días hasta el 31 de enero. Se conservan la edición de Transitous para los días 19 a 21 y la de Moveuskadi con 440 viajes para el día 22. En las fechas comunes del último recorte se preservan todas las horas y las paradas. El cambio añade 264 circulaciones regionales del 4 al 7 de enero, entre ellas cuatro Durango–Elgoibar de las 06:09. Los datos del 6 de enero requieren confirmación por el festivo. Faltan 16 días de enero. Se mantiene la cobertura parcial de la E1.

Para regenerar el recorte de 473 viajes y 1.116 circulaciones con el original de Open Data Euskadi se ejecuta `uv run python recorte_e1.py originales/euskotren_2026-12-23_0730.zip /tmp/recorte-euskotren-23.zip` con un destino libre y se compara la huella con la entrada `euskotren-20261223` de `fuentes.json`. La edición vigente, la del 24, se repite igual con `originales/euskotren_2026-12-24_1256.zip` y su huella está en `recorte-euskotren.json`. La parada de Arroa la añade `arroa.py` desde el [cuadro de la E1](registro/e1-20261224/README.md). Se pueden repetir los controles desde este directorio con `uv run python -m unittest test_bidasoa test_cortos_e1`. Las pruebas revisan la fecha, la clasificación, las paradas, el límite de la red española y la conservación del calendario anterior.
