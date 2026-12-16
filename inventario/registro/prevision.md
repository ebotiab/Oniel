# Tiempo de las entregas y alcance de la previsión

## Corte del 16 de diciembre de 2026 a las 19:02 en Madrid

Para el trabajo identificado, si se pueden agrupar las entregas previstas, la estimación provisional es **de 82 a 189 horas naturales**, aproximadamente del **20 al 24 de diciembre** si se mantiene la actividad seguida y se dispone de las fuentes. La confianza es baja. No hay fecha de cierre nacional. Faltan, entre otros datos, horarios reutilizables para Ouigo desde el 13/12. También siguen abiertos el contraste de los regionales autonómicos, los accesos paralelos, los horarios de frontera y la conciliación de la red métrica.

### Muestra

- Las [doce entregas de esta sesión](entregas.tsv) miden desde el inicio registrado hasta la verificación en el visor. #361 llevó 55 minutos, #366 191, #374 44, #372 73, #377 29, #380 23, #382 64, #383 138, #384 38, #387 38, #389 83 y #390 58. La PR #390 se preparó en paralelo. Tardó 6 min 13 s en fusionarse y 15 min 15 s desde su apertura hasta comprobar los rodeos en ambas pantallas. En #389 hubo que repetir el CI por el desglose de trenes en dos tramos de la 010. Se avanzó en los horarios de la R16 y en los ramales de Tarragona durante la espera. En #387 se corrigió el túnel de Girona y el crédito de las líneas con dos trazados de origen. Se adelantaron las comprobaciones de #386 durante las esperas, sin publicar en paralelo. En #384 se corrigió la asignación de ocho refuerzos sin cambiar la geometría. La renovación de horarios completa y la incorporación de líneas requieren otras comprobaciones. El lector de geometría de #383 transcurrió durante los turnos de #360 y #370. No se vuelven a sumar sus pruebas y esperas. La sección internacional de #382 incluye la geometría y los pasos hasta la frontera, sin estaciones comerciales nuevas. Su duración incluye el CI y la comprobación en producción. La revisión de la 050 sigue abierta por separado. La corrección de las pruebas de la clave en #380 transcurrió entera durante el turno de datos de #360. El arranque del inventario y los primeros 59 minutos de #366 se solapan con #361. Se usan 132 minutos de turno para #366. El trabajo de rendimiento de #374 transcurrió dentro de #372, sin sumar otros 44 minutos. El refresco de un solo recorrido en #377 tenía la extracción y la auditoría previa de #357 adelantadas. Su tiempo de turno no se aplica a los desvíos y aperturas que quedan.
- La única línea anterior con reserva y verificación final localizadas es [Pamplona–Altsasu](https://github.com/ebotiab/Oniel/issues/343#issuecomment-7311244186), unos 100 minutos desde las 11:51 a las 13:31 del 1 de diciembre.
- Como control de las esperas, las PR de líneas y enlaces [#315](https://github.com/ebotiab/Oniel/pull/315), [#326](https://github.com/ebotiab/Oniel/pull/326), [#327](https://github.com/ebotiab/Oniel/pull/327), [#332](https://github.com/ebotiab/Oniel/pull/332), [#333](https://github.com/ebotiab/Oniel/pull/333), [#337](https://github.com/ebotiab/Oniel/pull/337), [#339](https://github.com/ebotiab/Oniel/pull/339) y [#346](https://github.com/ebotiab/Oniel/pull/346) tardaron entre 11 y 64 minutos de apertura a fusión. Ese intervalo parcial no se trata como una entrega completa ni se vuelve a sumar. Los tiempos completos ya incluyen las pruebas, las correcciones y reintentos, la espera de despliegue y la comprobación.

### Hipótesis de trabajo

Se comparan los [118 ejes en estudio](revision-10/ejes.tsv) con los identificadores de tramo de la salida independiente `salida/esperado/tramos.tsv`. Los 60 ejes sin coincidencia medida se agrupan según sus tramos, cruces, fronteras y cambios de ancho. Cada fila es una hipótesis de tiempo efectivo de turno. Algunas fichas pueden compartir tarea y una conexión compleja puede exigir más de una entrega.

| Trabajo pendiente | Unidades | Minutos por unidad | Base de cálculo |
|---|---:|---:|---|
| Ramales y accesos con hasta tres tramos | 18 | 55–100 | De una entrega de datos breve a la línea con enlace de #343 |
| Recorridos con 4 a 20 tramos | 25 | 73–132 | Desde el ciclo de #372 al tiempo sin solapamiento de #366 |
| Más de 20 tramos, otros gestores, fronteras, cambios de ancho o geometría pendiente | 16 | 100–264 | Una línea con enlace, hasta dos entregas de la complejidad de #366 |
| Revisiones de lo publicado, por zonas | 9 | 55–132 | Quedan 39 ejes parciales, 3 con coincidencia aún sin acreditar y 16 con toda la longitud ya contrastada |
| Calendarios, desvíos y reaperturas | 3 | 55–132 | #371, #348 y #364 |
| Contraste y carga autonómica adicional | 3 | 100–264 | #367, #375 y #376 |
| Auditoría final y repetición del contraste | 1 | 73–132 | Prueba del conjunto y comprobación de producción |

Se asignan al tercer grupo los ejes 206, 270-fr y 677000 en una misma tarea de frontera, 508, 136, 158, 186, 800, 810, 740, 762, 770, 780, 790, 430-sur, 428 y 240. Ya incluyen las tareas de #362, #365 y #368. La suma de los extremos del cuadro da 5.448 y 11.832 minutos, redondeados hacia fuera a horas. La 050 hasta Llers se ha comprobado con #387 y queda la revisión de los accesos del resto de Cataluña. Se mantiene la previsión de nueve zonas pendientes de terminar. Las verificaciones adicionales que se hacen en paralelo con la entrega siguiente no se suman. El reparto se revisará tras corregir la R16 en #371 y comprobar los ramales de Tarragona. El desglose de Portbou añade un eje al inventario. La previsión ya incluía ambos anchos en #368. Los metros y los porcentajes del mapa no determinan estos plazos.

### Reducción de los tiempos de entrega

Se va a medir el trabajo por corredor. Los accesos y enlaces que sirven a la misma familia de trenes pueden compartir un ciclo de pruebas y publicación. La lectura automática de tramos de Adif ya permite apartar las secuencias dudosas y revisar las restantes con los dos sentidos y los horarios. Las tareas de contraste se adelantan durante el CI y el despliegue. La previsión de arriba es una hipótesis de tiempo restante, pendiente de medir con una primera entrega doble. La reducción estimada aún no es tiempo ganado.

El primer [reparto por corredor](preparacion-1/familias.tsv) organiza los 60 ejes sin coincidencia en 40 grupos. El cuadro de referencia ya agrupaba dos accesos de Portbou. Pasar de 59 a 40 ciclos permitiría evitar 19 repeticiones. La suma anterior a esa agrupación era de 90 a 198 horas. El ensayo conserva todos los demás tiempos de la tabla.

- La mediana de [diez entregas con cambios del servidor](preparacion-1/ciclos.tsv) entre la apertura de la PR y la primera verificación completa del visor es de 19 min 22,5 s. Abarca CI, posibles reintentos, fusión, despliegue, Logfire y visor.
- Como hipótesis inicial para la fase local se toma una sola pasada completa de las pruebas de Python de #370, de 7 min 42 s. Incluyó 928 casos y requirió repetir tres de ellos tras corregirlos. No se descuentan las repeticiones, ni se añaden los tiempos de importación, tipado y otras pruebas que se solapan con esta fase.
- Si se comparten esas dos fases en los 19 ciclos, el ahorro sería de unos 514 minutos. La proyección baja a 4.934–11.318 minutos, redondeados hacia fuera a horas. Si el trabajo local de cada rama no se puede solapar, seguiría siendo necesario reservar hasta dos horas y media de ese ahorro. Si se separan los grupos, se recupera el cálculo por ciclo individual. Sigue pendiente medir cuánto se puede adelantar durante las esperas, sin atribuir de antemano un ahorro adicional.

El primer caso de prueba será [Tortosa y Salou-Port Aventura](https://github.com/ebotiab/Oniel/issues/385), que comparten el corredor de los regionales de Tarragona. Se revisará el intervalo en la siguiente entrega y al terminar esa medición.

El [cálculo de rodeos](https://github.com/ebotiab/Oniel/issues/388#issuecomment-7779176012) mejora el tiempo de una parte de las comprobaciones. Los 1.016 casos requieren 15,439 s de CPU tras la integración de #389. Se compararán pruebas de alcance semejante antes de descontar el tiempo del programa. La PR #390 no cambió datos y las ampliaciones de cobertura requieren además CI del visor e importación.
