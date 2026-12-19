# Tiempo de las entregas y alcance de la previsión

## Corte del 19 de diciembre de 2026 a las 03:41 en Madrid

Para el trabajo identificado, si se pueden agrupar las entregas previstas, la estimación provisional es **de 18 a 52 horas naturales**, aproximadamente del **19 al 21 de diciembre** si se mantiene la actividad seguida y se dispone de las fuentes. La confianza es baja. No hay fecha de cierre nacional. Faltan, entre otros datos, horarios reutilizables para Ouigo desde el 13/12. También siguen abiertos el contraste de los regionales autonómicos, los accesos paralelos, los horarios de frontera y la conciliación de la red métrica.

### Muestra

- Las [primeras diecinueve entregas de esta sesión](entregas.tsv) miden desde el inicio registrado hasta la verificación en el visor. #361 llevó 55 minutos, #366 191, #374 44, #372 73, #377 29, #380 23, #382 64, #383 138, #384 38, #387 38, #389 83, #390 58, #392 63, #393 61, #395 135, #397 77, #399 20, #404 14 y #401 113. La exportación en #393 se preparó en paralelo a #371 y #385. Transcurrieron 11 min 03 s hasta la fusión y 19 min 15 s desde la apertura hasta verificar el histórico y los servicios en el visor. En #392 se emplearon 34 min 47 s desde el comienzo del turno de datos a las 18:49:44 hasta la comprobación en el visor. Se había adelantado el cotejo de las dos fuentes de Renfe. La PR #390 se preparó en paralelo. Tardó 6 min 13 s en fusionarse y 15 min 15 s desde su apertura hasta comprobar los rodeos en ambas pantallas. En #389 hubo que repetir el CI por el desglose de trenes en dos tramos de la 010. Se avanzó en los horarios de la R16 y en los ramales de Tarragona durante la espera. En #387 se corrigió el túnel de Girona y el crédito de las líneas con dos trazados de origen. Se adelantaron las comprobaciones de #386 durante las esperas, sin publicar en paralelo. En #384 se corrigió la asignación de ocho refuerzos sin cambiar la geometría. La renovación de horarios completa y la incorporación de líneas requieren otras comprobaciones. El lector de geometría de #383 transcurrió durante los turnos de #360 y #370. No se vuelven a sumar sus pruebas y esperas. La sección internacional de #382 incluye la geometría y los pasos hasta la frontera, sin estaciones comerciales nuevas. Su duración incluye el CI y la comprobación en producción. La revisión de la 050 sigue abierta por separado. La corrección de las pruebas de la clave en #380 transcurrió entera durante el turno de datos de #360. El arranque del inventario y los primeros 59 minutos de #366 se solapan con #361. Se usan 132 minutos de turno para #366. El trabajo de rendimiento de #374 transcurrió dentro de #372, sin sumar otros 44 minutos. El refresco de un solo recorrido en #377 tenía la extracción y la auditoría previa de #357 adelantadas. Su tiempo de turno no se aplica a los desvíos y aperturas que quedan.
- La única línea anterior con reserva y verificación final localizadas es [Pamplona–Altsasu](https://github.com/ebotiab/Oniel/issues/343#issuecomment-7311244186), unos 100 minutos desde las 11:51 a las 13:31 del 1 de diciembre.
- Como control de las esperas, las PR de líneas y enlaces [#315](https://github.com/ebotiab/Oniel/pull/315), [#326](https://github.com/ebotiab/Oniel/pull/326), [#327](https://github.com/ebotiab/Oniel/pull/327), [#332](https://github.com/ebotiab/Oniel/pull/332), [#333](https://github.com/ebotiab/Oniel/pull/333), [#337](https://github.com/ebotiab/Oniel/pull/337), [#339](https://github.com/ebotiab/Oniel/pull/339) y [#346](https://github.com/ebotiab/Oniel/pull/346) tardaron entre 11 y 64 minutos de apertura a fusión. Ese intervalo parcial no se trata como una entrega completa ni se vuelve a sumar. Los tiempos completos ya incluyen las pruebas, las correcciones y reintentos, la espera de despliegue y la comprobación.

### Hipótesis de trabajo

Ejecutar `python3 registro/prevision.py` desde el directorio del inventario. Se cruzan los [ejes sin correspondencia](revision-80/ejes.tsv) y las [familias de recorridos](preparacion-61/familias.tsv). Se comprueba que cada eje pendiente aparezca una sola vez. La suma incluye el proceso de revisión, asignación, preparación, pruebas, CI, despliegue y verificación. Es un intervalo de planificación. No es un intervalo estadístico ni una fecha de cierre garantizada.

| Trabajo pendiente | Unidades | Minutos por unidad | Base de cálculo |
|---|---:|---:|---|
| Ramales y accesos con hasta tres tramos | 4 | 42–135 | Turno de datos y tiempo desde la primera investigación del doble ramal #395 |
| Corredores con 4 a 20 tramos | 3 | 55–135 | Intervalo con repetición de CI de #389 y preparación completa de #395 |
| Más de 20 tramos, otros gestores, fronteras, cambios de ancho o geometría pendiente | 0 | 100–270 | Desde #343 hasta dos trabajos con el tiempo total de #395 |
| Prolongaciones de corredores con parte ya cargada | 1 | 100–270 | Comprobación de enlaces, estaciones y patrones en tramos extensos |
| Revisiones de lo publicado, por zonas | 5 | 42–132 | Mediana de los 76 últimos intervalos de datos y tiempo de #366 sin solapar |
| Calendarios, desvíos y reaperturas | 2 | 42–132 | #348 y #396 |
| Contraste y carga autonómica adicional | 3 | 100–270 | #367, #375 y #376 |
| Auditoría final y repetición del contraste | 1 | 73–132 | Prueba del conjunto y comprobación de producción |

En total son 1.100–3.081 minutos. El cálculo anterior descontaba únicamente las pruebas y la espera hasta el despliegue. Ahora se cuentan trabajos completos por familia y se mide la cadencia con preparación simultánea. No se vuelve a descontar el tiempo de CI, las pruebas o el ahorro del exportador. La parte baja exige una preparación adelantada y que los recorridos afines puedan compartir controles. Para los casos complejos sin muestra nueva se mantiene un mínimo de 100 minutos. En el extremo alto se reservan dos ciclos completos y puede ser necesario dividir algún grupo. Si aparecen servicios, discrepancias o accesos nuevos se recalculará su efecto.

### Entregas compartidas

[La PR #395](https://github.com/ebotiab/Oniel/pull/395) incorpora los dos ramales de Tarragona con validación por separado y un solo despliegue. Desde la primera revisión a las 17:51:35 hasta la comprobación en el visor a las 20:06:44 transcurrieron 135 min 09 s. El turno en exclusiva comenzó a las 19:24:42 y duró 42 min 02 s. Hubo 9 min 15 s desde la apertura hasta la fusión y 11 min 57 s desde la fusión hasta comprobar ambas pantallas. La integración de Vercel no había iniciado el despliegue de ese commit. Se publicó en el mismo proyecto desde la fusión exacta de main y se contrastaron los 62 archivos del visor. Las comprobaciones adicionales de horarios terminaron a las 20:12:15 durante la preparación de Portbou. No se añaden al tiempo del turno.

[Las dos vías fronterizas de Portbou, PR #397](https://github.com/ebotiab/Oniel/pull/397), compartieron integración, pruebas y despliegue. La preparación de la entrega comenzó a las 19:45:48 con las fuentes que ya había recopilado el inventario. El turno de datos comenzó a las 20:07:04 y terminó a las 21:03:16, tras 56 min 12 s de dedicación exclusiva y 77 min 28 s desde la preparación de la entrega. Hubo dos repeticiones de CI. Se verificó el mapa de ambos anchos y los cierres con el histórico de noviembre y el calendario nuevo. En paralelo a la preparación de FGC terminó a las 21:10:34 la repetición ampliada del contraste de 540 variantes. Se registra el sufijo de versión que la importación añade cuando el mismo operador actualiza su fichero el mismo día. Se exigió la misma huella y la igualdad de todos los demás campos de cobertura.

Los [14 ciclos de servidor](preparacion-1/ciclos.tsv) dan una mediana de 19 min 31 s desde la apertura hasta verificar el visor. Los seis intervalos entre entregas de datos (#382, #384, #387, #389, #392, #395 y #397) van de 35 min a 56 min 32 s. La mediana es 40 min 33 s. Se incluyen los reintentos y el despliegue. Se mantienen como referencia para los ramales el turno y la duración completa de #395. Portbou aporta una segunda entrega doble con la documentación de ambos anchos adelantada. No hay muestra suficiente para aplicar este rendimiento a los corredores de vía métrica ni a las redes autonómicas. Se ha adelantado en paralelo la preparación de la RL2 y el contraste del calendario de CP, y se ha incorporado a las pruebas locales la comprobación del encuadre y los totales de red antes del CI. Se recalibrará tras comprobar la RL2 en producción.

Se mantienen pendientes 56 ejes en 38 grupos. Hay 40 ejes con cobertura parcial, dos con coincidencias aún sin acreditar y 20 con la longitud acreditada. Las pruebas sobre recorridos anteriores comprueban también los desvíos, las asignaciones de trenes sin parada intermedia y las fuentes de sus atributos. Los kilómetros del mapa no determinan estos plazos.

El [cálculo de rodeos](https://github.com/ebotiab/Oniel/issues/388#issuecomment-7779176012) mejora el tiempo de una parte de las comprobaciones. Los 1.016 casos requieren 15,439 s de CPU tras la integración de #389. Se compararán pruebas de alcance semejante antes de descontar el tiempo del programa. La PR #390 no cambió datos y las ampliaciones de cobertura requieren además CI del visor e importación.

El [ensayo de exportación en #391](https://github.com/ebotiab/Oniel/issues/391#issuecomment-7780471321) incluye cuatro ejecuciones sobre la misma base, contrastadas con los 2.050 archivos. Se ahorran 60 s de media en cada exportación con la nueva agrupación de consultas. La exportación, las pruebas del servidor y los preparativos de otros corredores se solapan parcialmente. Se medirá la diferencia en la duración del turno antes de descontarla del total. Se cerró #371 y se separaron ocho corredores con accesos paralelos en el inventario.

En el contraste de los horarios de la R16 y la R17 se abre [#394](https://github.com/ebotiab/Oniel/issues/394) por las diferencias entre Renfe y el plan de transporte de Castelldefels en el extremo de Sant Vicenç. Para trabajar con esas fechas se añade una intervención de horario, separada del desvío de los trenes que sí llegan a Barcelona. En los dos ramales se han completado las pruebas de ámbito y trazado. El ensayo local de horarios mantiene seis patrones con diferencias y otros dos con transbordo por revisar.


Las diferencias del 15918 y las horas de otros dos regionales de Portbou se siguen en [#396](https://github.com/ebotiab/Oniel/issues/396). Se incluye una intervención adicional para el contraste pendiente de esos horarios. El [ajuste de encuadre #398](4a1aaa4/encuadre.json) se ha verificado en ambos anchos en el visor el 16 de diciembre a las 21:22. Sus 20 minutos y 23 segundos se solapan con el turno de datos. La separación de los extremos pasa de unos 20 a 222 y 224 píxeles. Se sigue comprobando por separado la clasificación en la leyenda de la vía estándar en #400.

### Reintentos y consultas de horarios

El 16 de diciembre, cuatro preparaciones de PostgreSQL en GitHub fallaron por el límite de descarga de la imagen oficial. En [#404](https://github.com/ebotiab/Oniel/pull/404) se ha comprobado la identidad de la imagen de PostgreSQL 17 en la caché de Google y en Docker Hub. [Los dos trabajos](https://github.com/ebotiab/Oniel/actions/runs/49899773324) finalizaron en 5 min 30 s y 5 min 32 s. Los seis fragmentos del visor y el resto de controles pasaron. En la [nueva ejecución para la RL2](https://github.com/ebotiab/Oniel/actions/runs/49901948519) se ha superado la descarga. Los 14 min 25 s del trabajo de CI forman parte del tiempo de la RL2.

El visor conserva la misma aplicación de #399 y los [64 archivos comprobados](8371cb6.json). Con movimiento reducido las [ocho mediciones](8371cb6/encuadre.json) dan seis consultas de línea por vista. Con la animación normal se han registrado hasta [diez consultas](8371cb6/movimiento.json), algunas para líneas fuera del encuadre final. Se sigue en [#406](https://github.com/ebotiab/Oniel/issues/406).

En la prueba aislada de [#402](https://github.com/ebotiab/Oniel/issues/402) se ha pasado de 518,45 a 0,24 s en un caso que leía pasos con dos ediciones del horario. Coinciden los 2.074 archivos de la instantánea de #399. El efecto depende del momento de la actualización de las estadísticas en PostgreSQL. Se medirá sobre el ciclo completo antes de revisar la estimación.

### Incorporación de FGC

La [RL2](dc74944/rl2.json) llevó 112 min 55 s desde la preparación hasta comprobarla en el visor y 73 min 12 s desde la reserva del turno de datos. Entre la apertura de la PR y la comprobación transcurrieron 48 min 55 s. Hubo dos reintentos por la descarga de PostgreSQL y otro por el recuento de tramos en la prueba del grafo. Se descuenta la 206 del grupo de corredores complejos. La mediana de los 15 ciclos de servidor es 19 min 47 s y la del intervalo entre entregas de datos, 42 min 13 s. Ya se había adelantado el contraste de CP.

El control completo de [574 variantes en 76 fechas](dc74944/consultas.tsv) terminó a las 22:24, durante la reserva de Badajoz. En el ensayo local de [#408](https://github.com/ebotiab/Oniel/issues/408) se han recuperado las mismas fichas en 87 consultas, en grupos de hasta 20 por fecha. No se descuenta esta diferencia del plazo. Antes hay que medir su efecto sobre los siguientes turnos verificados y las esperas que se solapan.

### Ajustes de PostgreSQL y de las fichas

Comprobadas dos entregas más en paralelo al turno de la 508. En [#409](7520e82/visor.json) se emplearon 67 min 41 s desde la preparación hasta verificar el visor y 17 min 35 s desde la apertura. En [#407](cfd14e2/tipos.json) se necesitaron 75 min 40 s desde el arranque. El primer cambio optimiza la actualización de los horarios en PostgreSQL. El segundo corrige la clasificación de las líneas de ancho estándar en el visor. El contraste individual de [574 variantes](7520e82/consultas.tsv) duró 7 min 03 s, de 22:39:51 a 22:46:54, tras una interrupción de la primera ejecución. La mediana de 16 ciclos de servidor es de 19 min 31 s. Los dos trabajos se solapan con la línea de Badajoz y se mantiene el plazo hasta comprobar ésta en la aplicación.

### Contraste por fecha y carga del mapa

La [PR #411](14b354b/visor.json) llevó 35 min 40 s desde la preparación y 15 min 30 s desde la apertura hasta comprobar la aplicación. En 17 ciclos de servidor la mediana es de 19 min 15 s. Entre las 22:51:28 y las 22:52:34 se cotejaron [574 variantes en 87 consultas](14b354b/grupos-de-consulta.json). La lectura anterior necesitó 423 s y la nueva 66 s. Se comprobó que en ambos casos coinciden los identificadores, fechas, días de circulación y huellas de las 574 fichas. También se repitieron [seis consultas individuales](14b354b/controles-individuales.json) sobre el mismo despliegue, en los extremos de las fechas examinadas de Renfe, SNCF y FGC. El ahorro medido de 5 min 57 s por comparación se solapa en parte con las pruebas del visor, el trabajo de otros corredores y el despliegue. Se mantendrá el cálculo por turnos completos.

Para [#410](1ca47c1/encuadre.json) transcurrieron 58 min 25 s desde la preparación, incluidas las pruebas del visor. En Portbou se han medido entre cuatro y seis peticiones de líneas por vista en las dos pantallas, tanto con las animaciones normales como con [movimiento reducido](1ca47c1/reducido.json), frente a un máximo anterior de diez. La segunda serie terminó a las 22:52. Las dos mejoras se han desplegado durante las comprobaciones del Regional Raiano.

### El Regional Raiano

La [entrega de la 508](5d1e5e8/visor.json) en #412 comenzó a las 20:56:33 y ocupó el turno de datos desde las 22:17:25 hasta las 23:02:30. Supone 125 min 57 s desde la primera comprobación, 45 min 05 s de turno y 17 min 19 s desde la apertura de la PR a las 22:45:11. Tras la fusión a las 22:54:23 se comprobó el servidor, la API y el visor en las dos pantallas. El [contraste de 578 variantes](5d1e5e8/servicios.json) en 88 consultas terminó a las 23:03:46, antes de iniciar el siguiente proceso de importación. Las cuatro circulaciones diarias de CP se incorporan en los dos sentidos.

La muestra alcanza 24 entregas. En [18 ciclos de servidor](preparacion-1/ciclos.tsv) la mediana desde la apertura es de 19 min 06,5 s. En ocho intervalos consecutivos entre entregas de datos la mediana pasa a 43 min 48,5 s. El contraste de la 508 deja 54 ejes sin coincidencia en [37 grupos](preparacion-6/familias.tsv). Las líneas 024 y 068 se tratan por separado por requerir evidencias distintas para identificar los trenes que evitan Atocha. Desaparece un grupo complejo y se añade uno breve. Siguen otros 42 ejes que requieren completar o acreditar sus tramos. Los 22 restantes acreditan su longitud según el [inventario de este corte](revision-19/ejes.tsv).

### Enlace de Blancales a Yeles y llegada de los regionales a Cádiz

Los [dos AVE directos](eaf0d20/blancales.json) se han verificado en los dos sentidos en #413. La investigación empezó a las 22:00:10, durante la entrega de Badajoz. El turno de datos duró 37 min 34 s, de 23:03:45 a 23:41:19, incluidos CI, despliegue y [pruebas en las dos pantallas](eaf0d20/visor.json). Desde el inicio son 101 min 09 s, de los cuales 18 min 10 s transcurrieron tras abrir la PR. El contraste completo de [620 variantes por fecha](eaf0d20/servicios.json) terminó a las 23:42:19. Ya se había iniciado el siguiente turno. Los doce patrones de Cádiz se han podido verificar al delimitar el final de la vía de viajeros antes de la nave antigua. Se restan 35 m en el inicio y en el corte actual.

La muestra comprende 25 entregas. En 19 ciclos de servidor la mediana entre apertura y comprobación es de 18 min 58 s. La mediana de los últimos nueve intervalos entre entregas de datos es de 42 min 13 s. La 024 deja 53 ejes sin coincidencia en 36 grupos. Aún se desconoce cuántas entregas necesitarán los accesos complejos y las vías métricas. La búsqueda de un horario vigente de Ouigo continúa aparte. El tiempo de esa espera no tiene fecha conocida.

### Tres referencias de paso en la 700 y la 910

El contraste de #364 empezó el día 16 a las 23:13:41, con la 024 todavía en pruebas. En la [PR #416](https://github.com/ebotiab/Oniel/pull/416) se comprobaron las tres fichas y el cierre Pozuelo – Las Rozas en [las dos pantallas](31178d9/visor.json) a las 00:17:44 del día 17. Son 64 min 03 s desde el inicio y 36 min 17 s desde el turno de datos de las 23:41:27. Los 19 min 34 s desde la apertura de la PR ya están incluidos. El [cotejo de las 620 variantes](31178d9/servicios.json) finalizó a las 00:18:55. La corrección retira las tres paradas comerciales sin eliminar infraestructura. No cambia el kilometraje contrastado.

La muestra pasa a 26 entregas, 20 de ellas con comprobación de servidor. Su mediana de apertura a producción es de 19 min 06,5 s. Los diez intervalos entre entregas de datos dan una mediana de 40 min 32,5 s. Las diferencias de los horarios a partir del 22 de diciembre se han separado en #415, que entra en el cálculo al terminar #364. La 240 y el acceso a Sants en #417 se mantienen en un único grupo en estudio con #365. El trabajo pendiente identificado sigue en 57–157 horas. La revisión de nuevas fuentes y la fecha de disponibilidad de Ouigo quedan abiertas.

### Acceso a Estació de França

La preparación de #414 se inició el 16 a las 23:25:32. El turno de datos empezó el 17 a las 00:17:54. Desde la apertura de [#418](https://github.com/ebotiab/Oniel/pull/418) a las 00:36:10 hasta la fusión a las 00:46:49 transcurrieron 10 min 39 s. El servidor quedó comprobado a las 00:53:18 y [las dos pantallas](1838890/visor.json) a las 00:55:32. La [conciliación de horarios](1838890/servicios.json) acabó a las 00:56:45. El tiempo de trabajo hasta el visor es de 90 min y el del turno de datos de 37 min 38 s. Durante el turno se contrastaron las circulaciones de la línea 240 y se preparó la corrección del comparador tras medianoche.

Se han medido 27 entregas de la sesión. En los 21 ciclos de servidor la mediana entre la apertura y la verificación del visor es de 19 min 15 s. La mediana de los once intervalos de datos es de 38 min 52 s. El grupo de Barcelona por el centro sale del cálculo al acreditar los cuatro tramos del eje. Se mantienen 52 ejes en 35 grupos y las revisiones de los 42 ejes sin acreditar por entero. Sigue sin haber una fecha fiable para el objetivo nacional.

### Comparador al cambiar de día

La [PR #420](https://github.com/ebotiab/Oniel/pull/420) se inició a las 00:45:43 del 17/12 y se abrió a las 00:55:53. La fusión quedó registrada a las 01:07:24 y [la comprobación en producción](b73b7cc/medianoche.json) a las 01:08:40. Se verificaron los dos sentidos y las dos pantallas. Son 22 min 57 s de trabajo y 12 min 47 s desde la apertura. Es la entrega 28 de la sesión. Al ser exclusiva del visor y prepararse a la vez que la 240, se mantienen los 21 ciclos de servidor y los once intervalos de datos. No cambia la proyección.

### Nueva edición de Renfe

A las 01:09 del 17/12 ha cambiado el [fichero de Renfe](https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip). Se añade una intervención sobre horarios en [#422](https://github.com/ebotiab/Oniel/issues/422). Las ediciones del 16 y el 17 difieren en 625 pares de número y día desde el 17 de diciembre. Los cambios de identificador de viaje sin diferencias en número, producto, paradas, segundos ni permisos se cuentan aparte. El contraste del nuevo fichero ya se puede preparar al tiempo que se verifica la 240. Se estima su turno de datos con la misma referencia de 39 a 132 minutos que las otras revisiones de horarios. No se vuelve a sumar la investigación previa. La mejora de rendimiento de [#421](https://github.com/ebotiab/Oniel/issues/421) está en ensayo. Todavía no se descuenta un ahorro de tiempo por ella.

### Por Vilafranca y L’Hospitalet

La [PR #423](https://github.com/ebotiab/Oniel/pull/423) tuvo un turno de datos de 50 min 00 s desde la reserva a las 01:07:48. Desde el primer contraste de la 240 hasta la [comprobación de las dos pantallas](da5a306/visor.json) transcurrieron 115 min 45 s. Desde la apertura fueron 30 min 31 s. Hubo que corregir las comprobaciones del número de fuentes de Sants y de las alternativas del comparador y repetir el CI. En paralelo se contrastaron las dos ediciones de Renfe, los recorridos de #421 y las posiciones de los días 15 y 16. Se cuenta una sola vez el tiempo transcurrido.

Hay 29 entregas verificadas en la sesión, 22 ciclos de servidor y 12 intervalos consecutivos de datos. Han pasado 62 min 16 s entre las verificaciones de #418 y #423. La mediana de esos intervalos queda en 41 minutos al minuto más próximo. Se elimina del trabajo pendiente una familia compleja. Los 3.964 m del acceso por la 276 se incluyen en el estudio, con cinco circulaciones observadas en un sentido. Su verificación se mantiene entre las revisiones de líneas ya publicadas. Quedan 51 ejes sin correspondencia en 34 grupos y 43 con validación parcial o pendiente. Se revisará la previsión tras #422.

### El coste de comparar recorridos

La [PR #424](https://github.com/ebotiab/Oniel/pull/424) se empezó a las 00:59:15 del 17/12 en una copia con la misma red que #423. Se abrió a la 01:58:08 y se fusionó a las 02:07:30. La [comprobación en el visor](5b20cc1/visor.json) finalizó a las 02:16:13. Son 76 min 58 s desde el primer ensayo y 18 min 05 s desde la apertura. Se solapa con el control de Vilafranca y la preparación del nuevo horario de Renfe. Es la entrega 30 de la sesión. Los 23 ciclos de servidor dejan una mediana de 19 min 15 s.

El [ensayo de 91 consultas](5b20cc1/README.md) dio las mismas respuestas con menos exploración de alternativas. En producción se cotejaron [15 consultas](5b20cc1/acotar.json) con la red local. Para medir el efecto sobre el plazo de publicación se esperan nuevos intervalos de datos. El comparador, por sí solo, no incorpora ningún kilómetro ni cambia la proyección. Se conserva la previsión de 55 a 153 horas.

### Relevo de la oferta de Renfe

Se detectó el cambio el 17/12 a las 01:09:09. El turno de #422 empezó a las 01:58:18, la [PR #426](https://github.com/ebotiab/Oniel/pull/426) se abrió a las 02:20:58 y se fusionó a las 02:45:43. La [comprobación del visor](47d53cc/visor.json) terminó a las 02:55:04, 105 min 55 s desde la descarga y 56 min 46 s de turno. De los 34 min 06 s desde la apertura, 24 min 45 s corresponden al CI y la fusión, con una repetición para contrastar las cifras de diciembre y de enero. Los [781 contrastes de horarios](47d53cc/servicios.json) acabaron a las 02:56:28, en paralelo con la preparación de #394.

Hay 31 entregas verificadas, 24 ciclos de servidor con una mediana de 19 min 18,5 s desde la apertura y 13 intervalos consecutivos de datos con mediana de 42 min 13 s. Entre las comprobaciones de #423 y #426 pasaron 57 min 16 s. Quedan cuatro grupos de horarios e incidencias en esta estimación. La proyección para el trabajo identificado es de 53 a 146 horas naturales, del 19 al 23 de diciembre. Confianza baja. La siguiente revisión medirá el efecto de preparar en paralelo #394 y #415. El acceso al relevo de Ouigo sigue sin fecha.

### Encuadre del comparador en el móvil

La [PR #427](https://github.com/ebotiab/Oniel/pull/427) comenzó a la 01:57:48. Se abrió a las 02:48:34, se fusionó a las 02:59:39 y se comprobó en [escritorio y móvil](98137cf/margenes.json) a las 03:05:28. Transcurrieron 67 min 40 s desde el comienzo y 16 min 54 s desde la apertura. Es la entrega 32, simultánea a las pruebas de #394. Se repitió el control al distinguir la vista con panel abierto, en la que la escala se oculta, de la vista con panel plegado, en la que reaparece.

Los dos puntos quedan dentro del mapa y el nombre de Barcelona-Sants cabe en ambas direcciones. La prioridad entre rótulos sigue pendiente en [#429](https://github.com/ebotiab/Oniel/issues/429). En la vista de móvil con el panel abierto, el texto de Camp de Tarragona puede impedir que se dibuje el de Sant Vicenç. Se conserva la previsión de 54 a 148 horas. El cambio solo afecta al visor y no se añade a los intervalos entre entregas de datos.

### Sant Vicenç de Calders, R16 y R17

El trabajo empezó a las 01:51:54. Se reservó el turno a las 02:55:33 y se abrió la [PR #430](https://github.com/ebotiab/Oniel/pull/430) a las 03:16:43, después de repetir la integración. Se fusionó a las 03:28:10. Se comprobó que seguía en Vercel la versión anterior y se lanzó el despliegue de producción del mismo commit de main. La nueva importación terminó a las 03:35:57. Tras el arranque de la nueva API se registró todavía una traza de la versión anterior. Pasó el control estricto de Logfire a las 03:39:11. La [verificación en el visor](c9359c0/visor.json) terminó a las 03:40:06, 23 min 23 s después de abrir la PR y 44 min 33 s después de reservar los datos. El [contraste de 829 variantes](c9359c0/servicios.json) terminó a las 03:41:42.

Van 33 entregas verificadas. Los 25 ciclos de servidor tienen una mediana de 19 min 22 s desde la apertura. La mediana entre entregas de datos es de 43 min 37,5 s en 14 intervalos. Se descuenta un grupo de horarios y se recalculan doce tareas con esa cadencia. Se sigue midiendo el efecto de preparar dos trabajos durante las esperas.

### Sentidos de circulación compartidos

La [PR #431](https://github.com/ebotiab/Oniel/pull/431) se abrió a las 03:32:03 del 17 de diciembre y se fusionó a las 03:41:26. Logfire dio el visto bueno a las 03:49:30. El [contraste de giros](e7da567/giros.json) en el visor terminó a las 03:51:35, 19 min 32 s desde la apertura y 50 min 27 s desde el inicio. A las 03:53:20 terminó la conciliación de 829 variantes con la API. Es la entrega 34, con una mediana de 19 min 27 s en 26 ciclos de servidor. Se preparó en paralelo con el trabajo de horarios y se mantiene la misma previsión hasta medir la entrega de Vilanova.

### Rótulos de origen y destino

En el [comparador](1e84a6a/margenes.json) se comprobaron seis recorridos en escritorio y móvil con el horario del 15 de enero, incluida la rotación de la pantalla. La [PR #432](https://github.com/ebotiab/Oniel/pull/432) se abrió a las 03:46:25 y se fusionó a las 03:55:55. La publicación quedó comprobada a las 03:58:11. Son 11 min 46 s desde la apertura y 52 min 31 s desde el inicio. Es la entrega 35 y la novena específica del visor o de las pruebas sin cambios de servidor. No se añade a la serie de turnos de datos.

### Vilanova y la vuelta por L’Aldea

El análisis empezó a las 02:22:38 y el turno de datos a las 03:41:42. La [PR #434](https://github.com/ebotiab/Oniel/pull/434) se abrió a las 04:04:13 y se fusionó a las 04:14:05. Logfire validó la versión a las 04:21:36 y a las 04:24:10 se terminaron las [pruebas de escritorio y móvil](64441be/visor.json). La [conciliación de la API](64441be/servicios.json) terminó a las 04:25:22. El turno tardó 42 min 28 s hasta el visor, incluidos los 19 min 57 s desde la apertura. En total transcurrieron 2 h 1 min 32 s desde el primer contraste, que se solapó con otros turnos. Son 36 entregas. La mediana de 27 ciclos de servidor es de 19 min 32 s y la de 15 intervalos de datos de 44 min 04 s. Se descuenta la revisión de #415. La mejora del tiempo de lectura en #433 aún no se descuenta. Se medirá la entrega completa de #329.

### Catálogos compartidos al importar la red

En la [PR #437](https://github.com/ebotiab/Oniel/pull/437) el seguimiento empezó el 17/12 a las 03:54:25, la apertura fue a las 04:23:18 y la fusión a las 04:29:50. Logfire verificó la versión a las 04:37:01. Se repitió la captura tras interrumpirse la primera. Se comprobaron las [dos pantallas](9002e26/visor.json) a las 04:40:00 y la [API](9002e26/servicios.json) a las 04:40:43, con las mismas 873 variantes y 543 recuentos por tramo. Son 45 min 35 s de trabajo, de los que 16 min 42 s corresponden a apertura, CI, despliegue y comprobación del visor. Se solapan con #415 y #329. La muestra incluye 37 entregas, con mediana de 19 min 27 s en 28 ciclos de servidor.

Duraciones agregadas en segundos del servicio de producción, con los mismos datos y 67 fichas de red. Dos ejecuciones, una de cada versión.

| Versión | Red | Once ficheros de horarios | Importación total |
|---|---:|---:|---:|
| [64441be](https://github.com/ebotiab/Oniel/commit/64441be750185348fd76f70c42895d806fe876a5) | 78,35 | 309,82 | 397,24 |
| [9002e26](https://github.com/ebotiab/Oniel/commit/9002e26e5f2a90d16d32b1a48b5014a9caeb7ad4) | 46,42 | 323,31 | 379,32 |

La red se cargó 31,93 s antes. El ahorro observado en el total fue de 17,92 s, un 4,5 %. Cambió también el tiempo de lectura de los horarios. Se mantiene la previsión hasta contar con una entrega completa de datos en estas condiciones.

### La curva de Perales y los accesos de Atocha

La [PR #438](https://github.com/ebotiab/Oniel/pull/438) se abrió a las 04:50:39 y se fusionó a las 05:19:58 del 17/12. Entre la preparación y la comprobación en ambas pantallas transcurrieron 2 h 50 min 51 s. El turno de datos comenzó a las 04:25:23 y ocupó 65 min 54 s. Se repitió el CI dos veces al revisar las pruebas de la lista de líneas y el resaltado de la curva junto a los dos baipases. Se repitió la consulta de los trenes directos en el visor al tardar más de cinco segundos en aparecer una de las respuestas. El [contraste](ed059fc/servicios.json) terminó a las 05:31:04 y la [comprobación en el móvil](ed059fc/visor.json) a las 05:31:17. Son 40 min 38 s desde la apertura.

Se cuentan 38 entregas de la sesión, 29 ciclos de servidor con una mediana de 19 min 32 s y 16 intervalos con una mediana de 44 min 33 s. Los 50 ejes sin correspondencia se distribuyen en 33 grupos. Queda un grupo corto menos y sube un minuto la base de las revisiones y los horarios. En paralelo se han cotejado la 044, las tres reglas de paso por Atocha de #440 y los movimientos sin venta de #439. El ahorro de estas comprobaciones previas se medirá al publicarlas.

### Retirada de correspondencias antiguas

La [PR #442](https://github.com/ebotiab/Oniel/pull/442) para #436 se preparó en paralelo a los accesos de València. El 17/12 pasaron 1 h 16 min 22 s desde que empezó la preparación hasta [verificar el visor](bc7c80e/visor.json) y 15 min 21 s desde la apertura. El [contraste de 873 variantes](bc7c80e/servicios.json) terminó a las 05:48:39. Son 39 entregas y 30 ciclos de servidor, con una mediana de 19 min 27 s desde la apertura de la PR hasta la comprobación en las dos pantallas. La previsión de datos se mantiene hasta la próxima entrega.

En la misma red de 68 objetos y once ficheros de horarios, la carga completa pasó de 389,13 a 373,22 s. La parte de red pasó de 50,48 a 47,99 s y la de horarios de 328,48 a 316,48 s. Son dos ejecuciones y su diferencia no se puede atribuir a la limpieza de códigos. En la base de prueba quedan 664 en vez de 666 correspondencias y la exportación conserva íntegros los 2.202 archivos.

### Tramos de menos de medio kilómetro

La [PR #443](https://github.com/ebotiab/Oniel/pull/443) para #441 se abrió el 17/12 a las 05:38:20. Se fusionó a las 05:49:39. Se probaron los [ocho tramos](d6f4494/metros.json) y se abrieron los de 34 y 87 m desde el esquema. Se repitió la prueba dejando que se completaran las consultas al cambiar de pantalla. Se conservan las cancelaciones del navegador en el [registro de las dos pantallas](d6f4494/visor.json). Las ocho respuestas de servicios e histórico de esos tramos devolvieron 200. La última comprobación terminó a las 05:53:55. Son 42 min 43 s de trabajo, incluidos 15 min 35 s desde la apertura de la PR. Es la entrega 40 y no ocupa el turno de datos.

### València, el enlace de Jesús

La [PR #447](https://github.com/ebotiab/Oniel/pull/447) incorpora los dos accesos a Joaquín Sorolla y distingue la llegada al Nord. Se empezó a las 04:02:25. El turno de datos empezó a las 05:31:22, la PR se abrió a las 06:06:31 y se fusionó a las 06:16:29. La [comprobación del visor](a72381d/visor.json) terminó a las 06:25:28. Se emplearon 143 min 03 s desde el inicio, 54 min 06 s de turno y 18 min 57 s desde la apertura. En ese turno se publicaron también #442 y #443. Solo se cuenta el tiempo transcurrido una vez.

Son 41 entregas verificadas. La mediana de 31 ciclos desde la apertura es de 19 min 22 s. La de 17 intervalos entre entregas de datos es de 45 min 02 s. Quedan 49 ejes sin correspondencia en 32 familias. Las revisiones por zona incluyen la entrada desde Levante a Atocha (#440), los Avant de la 010 (#444) y los trayectos por carretera de los trenes de Jaén (#445). Se reserva un control separado para las demás incidencias de #348 y otro para los regionales de #396. Durante la espera se han comparado las bases de prueba de las dos primeras revisiones. Se descuentan de la previsión al comprobar cada publicación.

### Torrejón y la entrada de Atocha

La [PR #449](https://github.com/ebotiab/Oniel/pull/449) se abrió a las 06:36:02 tras empezar el estudio a las 05:06:05 y el turno de datos a las 06:27:03. La [primera ejecución](https://github.com/ebotiab/Oniel/actions/runs/49984975869) detectó un cambio en el tramo con más trenes de los que tienen alternativa. La [segunda](https://github.com/ebotiab/Oniel/actions/runs/49986923305) terminó bien. La fusión fue a las 07:00:12 y la [verificación en el visor](a314b36/visor.json) a las 07:09:39.

Se cuentan 123 min 34 s desde el inicio y 42 min 36 s de turno, de los que 24 min 10 s corresponden a la PR abierta y 9 min 27 s al despliegue y su comprobación. El segundo intento está incluido. La mediana de 32 ciclos desde la apertura es de 19 min 27 s. En 18 intervalos entre entregas de datos, la mediana es de 44 min 36 s. Son 42 entregas verificadas.

Se descuenta la comprobación de los accesos desde Levante. Dentro de las revisiones de lo publicado se contrasta también el uso comercial de las paradas (#439 y #448). Durante el turno se han comprobado las fichas en dos pantallas y las 140 pruebas con API de #448. El ensayo de #444 permite comprobar el efecto de los Avant ordinarios y la reapertura de la 010. Estas pruebas no se suman al tiempo ya transcurrido ni se cuentan como publicación. La muestra sigue incluyendo pocas intervenciones de vía métrica y redes autonómicas.

### Extremos de las paradas comerciales

La [PR #450](https://github.com/ebotiab/Oniel/pull/450) se abrió a las 07:18:07 tras empezar el estudio a las 06:26:16 y el turno de datos a las 07:11:15. El [CI](https://github.com/ebotiab/Oniel/actions/runs/49990785382) terminó bien en el primer intento. La fusión fue a las 07:29:24 y la [verificación en el visor](c17679e/visor.json) a las 07:40:14.

Se cuentan 73 min 58 s desde el inicio y 28 min 59 s de turno, de los que 11 min 17 s corresponden a la PR abierta y 10 min 50 s al despliegue y su comprobación. La mediana de 33 ciclos desde la apertura es de 19 min 32 s. En 19 intervalos entre entregas de datos, la mediana es de 44 min 11 s. Son 43 entregas verificadas.

Se descuenta la revisión comercial de los trayectos de Girona y Figueres, incluida la comprobación de los dos movimientos históricos de Ouigo (#439 y #448). Durante el turno de datos terminaron las 1.003 pruebas de servidor y las 142 de integración de #444. Se cotejaron 1.371 entradas originales de cinco ediciones de Renfe para #445. El tiempo adelantado se mide cuando se publique cada cambio. El cierre sigue condicionado a la disponibilidad de los horarios de Ouigo y a identificar todos los recorridos, especialmente los autonómicos y los de vía métrica.

### Avant por Urda

La [PR #451](https://github.com/ebotiab/Oniel/pull/451) se abrió a las 07:48:28 tras empezar la investigación a las 05:41:02 y el turno de datos a las 07:42:05. El [primer CI](https://github.com/ebotiab/Oniel/actions/runs/49995140510) señaló que las pruebas de las zonas contaban aún una interrupción en la 010. Tras comprobar la lista y los accesos de la zona en la nube pasó el [segundo CI](https://github.com/ebotiab/Oniel/actions/runs/49996490645). La fusión fue a las 08:09:46 y la [comprobación del visor](abd0d1f/visor.json) a las 08:18:43.

Se cuentan 157 min 41 s desde el inicio de las comprobaciones y 36 min 38 s del turno, incluidos 21 min 18 s con la PR abierta y 8 min 57 s de despliegue y comprobación. La mediana de 34 ciclos desde la apertura es de 19 min 33 s. En 20 intervalos entre entregas de datos la mediana es de 44 min 08 s. Son 44 entregas verificadas.

Se descuenta la revisión de los Avant de Puertollano en Andalucía y Castilla-La Mancha. Continúan #348 y #396. Mientras se ejecutaba el CI se contrastaron en paralelo los servicios de Jaén (#445) y se identificaron los horarios para las líneas de Valls y Reus (#446). No se ha deducido el tiempo de preparación de estas tareas antes de verificar su resultado. Sin horarios reutilizables de Ouigo, el cierre sigue sin fecha.

### Transbordos de Jaén y Linares-Baeza

La [PR #452](https://github.com/ebotiab/Oniel/pull/452) se abrió a las 08:24:37. La investigación empezó a las 05:58:02 y el turno de datos a las 08:20:15. El [primer CI](https://github.com/ebotiab/Oniel/actions/runs/50000457917) detectó que el ejemplo de solo bajada de Jerez se apoyaba en una oferta combinada que comparte tren. Se comprobaron ambos permisos con los regionales de La Llosa y pasó el [segundo CI](https://github.com/ebotiab/Oniel/actions/runs/50001962884). La fusión fue a las 08:43:26 y la [comprobación del visor](84aeeda/visor.json) a las 08:54:15.

Han transcurrido 176 min 13 s desde la primera consulta y 34 min 00 s desde el inicio del turno. Se incluyen 18 min 49 s de PR abierta y 10 min 49 s hasta verificar el despliegue. La mediana de 35 ciclos de servidor desde la apertura es de 19 min 34 s. En 21 intervalos consecutivos entre entregas de datos la mediana es de 44 min 04 s. Se han verificado 45 entregas.

Se descuenta la revisión de las circulaciones afectadas por los transbordos de Andalucía. La preparación de las tres líneas de #446 se ha solapado con las comprobaciones de #445. Hasta verificar el visor no se descuenta del tiempo restante. La renovación del calendario de Ouigo sigue sin fecha confirmada.

### Los dos caminos desde La Plana y el acceso de Reus a Vila-seca

La [PR #454](https://github.com/ebotiab/Oniel/pull/454) se abrió a las 10:01:00. La investigación empezó a las 06:03:10 y el turno de datos a las 08:56:13. La [primera ejecución](https://github.com/ebotiab/Oniel/actions/runs/50015918643) detectó pruebas que aún contaban con los trenes del 15 de enero y las rutas anteriores. Tras contrastar los nuevos recuentos pasaron las pruebas de las dos pantallas y el [segundo CI](https://github.com/ebotiab/Oniel/actions/runs/50018132429). La fusión fue a las 10:22:51 y la [comprobación del visor](db8f6f8/visor.json) a las 10:33:29.

Se midieron 270 min 19 s desde el inicio de la investigación y 97 min 16 s de turno, con 21 min 51 s de integración y 10 min 38 s hasta verificar el despliegue. La mediana de 36 ciclos desde la apertura es de 19 min 40 s. En 22 intervalos consecutivos entre entregas de datos la mediana es de 44 min 08 s. Hay 46 entregas verificadas.

La 200 por Valls y la 230 salen juntas de las familias sin correspondencia. Quedan 47 ejes en 31 grupos. La estimación anterior incluía los ejes parciales en la revisión por zonas. El trabajo de Caspe demuestra que esa previsión se quedaba corta. En la 210 ya se contaban los tramos de Tarragona a Sant Vicenç, aunque faltaba el trayecto entre Reus y Zaragoza. Se añaden 7 turnos de ampliación sobre los ejes donde faltan 30 km o más de correspondencia. En Asturias se agrupan la 130 y la 984 para contrastar sus tramos comunes una sola vez. También se prevén la 100, la 400, la 410, la 520, la 200 al este de San Fernando y la 210. Es una clasificación del trabajo, no una medición de lo que falta en el mapa. Las diferencias menores y las pruebas sobre lo existente continúan agrupadas por zonas. La disponibilidad del horario de Ouigo y el cierre del inventario siguen condicionando el plazo total.

### El túnel de Zaragoza y el eje de Caspe

Desde las 08:29:06 hasta la [verificación en el visor](b627ddd/visor.json) a las 11:29:02 transcurrieron 179 min 56 s. El turno de datos empezó a las 10:34:12 y duró 54 min 50 s. La [PR #456](https://github.com/ebotiab/Oniel/pull/456) se abrió a las 11:04:07 y se fusionó a las 11:16:37. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50027247562) y la fusión llevaron 12 min 30 s. El despliegue y su verificación ocuparon 12 min 25 s.

Van 47 entregas verificadas. La mediana desde la apertura de la PR es de 19 min 47 s en 37 ciclos de servidor. Entre entregas de datos hubo 23 intervalos con una mediana de 44 min 11 s. Quedan 46 ejes sin correspondencia en 30 grupos de trabajo y 7 ampliaciones de ejes con una parte ya contrastada. La 210 queda cubierta hasta Reus desde Miraflores. En la 200 se comprueba primero el túnel. La continuación desde Miraflores hasta Lleida por Monzón continúa en las ampliaciones de ejes parciales. El horario completo de enero y la publicación de Ouigo siguen sin fecha confirmada.

### La vía convencional por Monzón y el enlace con Huesca

Desde las 10:33:08 hasta la [verificación en el visor](5f2c399/visor.json) a las 13:01:47 transcurrieron 148 min 39 s. El turno de datos empezó a las 11:29:23 y duró 92 min 24 s. La [PR #459](https://github.com/ebotiab/Oniel/pull/459) se abrió a las 11:36:35 y se fusionó a las 11:58:33. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50034935451) y la fusión llevaron 21 min 58 s. El despliegue y su verificación ocuparon 63 min 14 s. El primer [CI](https://github.com/ebotiab/Oniel/actions/runs/50033150552) detectó que los recorridos por Caspe y Monzón desplazaban la vuelta por Atocha fuera de las doce primeras opciones. Se conservó la comprobación de Atocha al limitar los cambios de línea y se añadieron los dos rodeos. El tiempo incluye los dos ciclos, la investigación del 503 y la [corrección del cierre](https://github.com/ebotiab/Oniel/pull/462). El primer despliegue pasó Logfire y se comprobó el mapa el 17 a las 12:21. Al simular un cierre se superaban 30 segundos. Se repitió la prueba en las dos pantallas tras la segunda fusión. Se incluyen ambos tiempos individuales y un único intervalo de datos para no sumar periodos solapados. La preparación previa y las pruebas en paralelo permitieron abrir la PR a los 7 min 12 s de tomar el turno de datos. Para la de Caspe hicieron falta 29 min 55 s. La diferencia de 22 min 43 s se refiere a ese intervalo y no a toda la investigación de cada corredor.

Van 49 entregas verificadas. La mediana desde la apertura de la PR es de 19 min 47 s en 39 ciclos de servidor. Entre entregas de datos hubo 24 intervalos con una mediana de 44 min 36 s. Quedan 46 ejes sin correspondencia en 30 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. Al comprobar el tramo entre Miraflores y Lleida se retira la ampliación de la 200 por Aragón de las pendientes. El calendario de Les Borges entra en el siguiente turno. El final de la revisión de Ouigo depende de la publicación de horarios reutilizables.

### Calendario regional de Renfe del 17 de diciembre

Desde las 11:12:41 hasta la [verificación en el visor](2386e00/visor.json) a las 13:34:53 transcurrieron 142 min 12 s. El turno de datos empezó a las 13:02:11 y duró 32 min 42 s. La [PR #465](https://github.com/ebotiab/Oniel/pull/465) se abrió a las 13:12:46 y se fusionó a las 13:23:46. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50050053341) y la fusión llevaron 11 min 00 s. El despliegue y su verificación ocuparon 11 min 07 s. Con las pruebas de la selección y del calendario adelantadas, la PR se abrió 10 min 35 s después de recibir el turno. Durante ese tiempo se volvió a importar la red mientras se comprobaban las entradas del cambiador de Delicias y Canfranc.

Van 50 entregas verificadas. La mediana desde la apertura de la PR es de 19 min 50 s en 40 ciclos de servidor. Entre entregas de datos hubo 25 intervalos con una mediana de 44 min 11 s. Quedan 46 ejes sin correspondencia en 30 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. Las dos comprobaciones de horarios e incidencias se mantienen abiertas para la renovación de Ouigo y el contraste de interrupciones. El número de grupos no cambia con el relevo regional.

### Cambiador de Zaragoza-Delicias

Desde las 11:06:31 hasta la [verificación en el visor](cc4cc89/visor.json) a las 14:22:00 transcurrieron 195 min 29 s. El turno de datos empezó a las 13:34:53 y duró 47 min 07 s. La [PR #468](https://github.com/ebotiab/Oniel/pull/468) se abrió a las 13:58:46 y se fusionó a las 14:11:11. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50058388232) y la fusión llevaron 12 min 25 s. El despliegue y su verificación ocuparon 10 min 49 s. La cartografía y los pasos de tren se prepararon mientras se verificaban la R13 y la R15. La importación final se hizo después de integrar la búsqueda de alternativas de #466.

Van 52 entregas verificadas. La mediana desde la apertura de la PR es de 19 min 50 s en 42 ciclos de servidor. Entre entregas de datos hubo 26 intervalos con una mediana de 44 min 36 s. Quedan 45 ejes sin correspondencia en 30 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. La correspondencia de los dos anchos en Delicias no resuelve la salida de Plasencia de Jalón. La revisión de Grisén sigue abierta.

### Huesca–Canfranc

Desde las 12:02:20 hasta la [verificación en el visor](585ac7e/visor.json) a las 14:58:44 transcurrieron 176 min 24 s. El turno de datos empezó a las 14:22:00 y duró 36 min 44 s. La [PR #470](https://github.com/ebotiab/Oniel/pull/470) se abrió a las 14:26:38 y se fusionó a las 14:46:36. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50063648057) y la fusión llevaron 19 min 58 s. El despliegue y su verificación ocuparon 12 min 08 s. En el ensayo paralelo se verificaron las dos pasadas de cada tren en la entrada a Huesca. La integración partió del cambiador verificado en #468.

Van 53 entregas verificadas. La mediana desde la apertura de la PR es de 19 min 52 s en 43 ciclos de servidor. Entre entregas de datos hubo 27 intervalos con una mediana de 44 min 11 s. Quedan 44 ejes sin correspondencia en 30 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. La bifurcación de Hoya de Huesca da entrada al ramal sin duplicar la longitud de la vía mixta compartida. El enlace directo de la 204 sin paso por Huesca queda fuera de estos regionales.

### Zaragoza–Teruel–Sagunt

Desde las 13:09:00 hasta la [verificación en el visor](c8326cc/visor.json) a las 16:12:04 transcurrieron 183 min 04 s. El turno de datos empezó a las 14:58:44 y duró 73 min 20 s. La [PR #475](https://github.com/ebotiab/Oniel/pull/475) se abrió a las 15:27:19 y se fusionó a las 16:00:42. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50080591852) y la fusión llevaron 33 min 23 s. El despliegue y su verificación ocuparon 11 min 22 s. El ensayo paralelo comprobó las cinco ediciones de Renfe y la inversión de marcha en Sagunt. La verificación del servidor se solapa con las mejoras de exportación de #472 y del mapa de #471.

Van 56 entregas verificadas. La mediana desde la apertura de la PR es de 19 min 57 s en 45 ciclos de servidor. Entre entregas de datos hubo 28 intervalos con una mediana de 44 min 36 s. Quedan 43 ejes sin correspondencia en 29 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. Se incorpora el eje suspendido y el acceso de la 214 y la 284. Los 78 m contiguos a la variante de Sagunt que no se distinguen con el mismo margen quedan pendientes.

### Pasillo Verde de Madrid

Desde las 14:21:54 hasta la [verificación en el visor](5fe1d55/visor.json) a las 16:54:30 transcurrieron 152 min 36 s. El turno de datos empezó a las 16:12:04 y duró 42 min 26 s. La [PR #477](https://github.com/ebotiab/Oniel/pull/477) se abrió a las 16:20:21 y se fusionó a las 16:43:05. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50090009643) y la fusión llevaron 22 min 44 s. El despliegue y su verificación ocuparon 11 min 25 s. Se ensayó la línea de Segovia mientras se comprobaban los enlaces de Madrid. La primera pasada de CI reveló que había que conservar el texto de Chamartín y cotejar ahora dos distancias en Príncipe Pío.

Van 57 entregas verificadas. La mediana desde la apertura de la PR es de 20 min 33 s en 46 ciclos de servidor. Entre entregas de datos hubo 29 intervalos con una mediana de 44 min 11 s. Quedan 42 ejes sin correspondencia en 28 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. Los regionales de Ávila a Chamartín circulan hacia Atocha. La doble vía se comprueba en los dos sentidos en el comparador. Quedan fuera 1.492 metros en las curvas de Pirámides y Atocha.

### Villalba – Segovia por Cercedilla

Desde las 15:13:36 hasta la [verificación en el visor](fed3cbd/visor.json) a las 17:29:49 transcurrieron 136 min 13 s. El turno de datos empezó a las 16:54:30 y duró 35 min 19 s. La [PR #479](https://github.com/ebotiab/Oniel/pull/479) se abrió a las 17:06:05 y se fusionó a las 17:16:49. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50096201579) y la fusión llevaron 10 min 44 s. El despliegue y su verificación ocuparon 13 min 00 s. Durante el ensayo se preparó la línea del Jalón y se separaron los autobuses de sus cinco ediciones. La apertura de la PR de Segovia se repitió por errores de GitHub.

Van 58 entregas verificadas. La mediana desde la apertura de la PR es de 21 min 09 s en 47 ciclos de servidor. Entre entregas de datos hubo 30 intervalos con una mediana de 44 min 08 s. Quedan 41 ejes sin correspondencia en 27 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. La línea 110 acredita 62,674 km en el eje de Adif. Los regionales 17121 y 17136 empiezan o terminan en Cercedilla. Se comprueba cada tramo sin sumar dos veces los regionales que pasan por Villalba.

### Guadalajara – Casetas por el valle del Jalón

Desde las 16:41:12 hasta la [verificación en el visor](81d4fec/visor.json) a las 18:08:38 transcurrieron 87 min 26 s. El turno de datos empezó a las 17:29:49 y duró 38 min 49 s. La [PR #481](https://github.com/ebotiab/Oniel/pull/481) se abrió a las 17:35:47 y se fusionó a las 17:58:16. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50105359448) y la fusión llevaron 22 min 29 s. El despliegue y su verificación ocuparon 10 min 22 s. Se prepararon en paralelo los accesos del Henares y el ramal de Soria. Se comprobaron los cambios en el grafo de recorridos al unir Madrid y Zaragoza por la vía convencional.

Van 59 entregas verificadas. La mediana desde la apertura de la PR es de 21 min 10 s en 48 ciclos de servidor. Entre entregas de datos hubo 31 intervalos con una mediana de 44 min 04 s. Quedan 41 ejes sin correspondencia en 27 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. La convencional por Calatayud acredita otros 267,666 km. Los 90 m de Casetas reconocidos al separar el criterio de alta velocidad del de Media Distancia se computan también en el punto de partida. Quedan fuera 1,309 km con diferencias de trazado y los autobuses del plan alternativo.

### Madrid – Guadalajara por Alcalá de Henares

Desde las 17:17:01 hasta la [verificación en el visor](d768230/visor.json) a las 18:47:34 transcurrieron 90 min 33 s. El turno de datos empezó a las 18:08:38 y duró 38 min 56 s. La [PR #486](https://github.com/ebotiab/Oniel/pull/486) se abrió a las 18:14:45 y se fusionó a las 18:36:01. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50111240716) y la fusión llevaron 21 min 16 s. El despliegue y su verificación ocuparon 11 min 33 s. Se preparó el acceso a Soria con la continuidad por el Henares y el Jalón. Se contrastaron a la vez los pasos de los regionales del norte por Venta de Baños, Magaz y Palencia.

Van 60 entregas verificadas. La mediana desde la apertura de la PR es de 21 min 12 s en 49 ciclos de servidor. Entre entregas de datos hubo 32 intervalos con una mediana de 43 min 15 s. Quedan 40 ejes sin correspondencia en 27 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. La vía de contorno y el Henares acreditan 54,433 km más. La parada de Alcalá corresponde a los regionales suspendidos. Los servicios de Cercanías que siguen circulando quedan fuera del recuento.

### Torralba – Soria por Almazán

Desde las 16:15:47 hasta la [verificación en el visor](141a05b/visor.json) a las 19:17:16 transcurrieron 181 min 29 s. El turno de datos empezó a las 18:47:34 y duró 29 min 42 s. La [PR #487](https://github.com/ebotiab/Oniel/pull/487) se abrió a las 18:55:44 y se fusionó a las 19:07:04. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50119698947) y la fusión llevaron 11 min 20 s. El despliegue y su verificación ocuparon 10 min 12 s. La preparación de Valladolid–Burgos permitió separar el recorrido directo del que pasa por Palencia y distinguir la línea de alta velocidad.

Van 61 entregas verificadas. La mediana desde la apertura de la PR es de 21 min 22 s en 50 ciclos de servidor. Entre entregas de datos hubo 33 intervalos con una mediana de 42 min 26 s. Quedan 39 ejes sin correspondencia en 26 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. Se incorporan 92,704 km de Media Distancia. El plan de transporte por carretera de Madrid a Soria no aporta horarios ferroviarios.

### Valladolid – Burgos, Venta de Baños – Palencia y ramal de Magaz

Desde las 17:42:24 hasta la [verificación en el visor](885bd50/visor.json) a las 20:12:10 transcurrieron 149 min 46 s. El turno de datos empezó a las 19:17:16 y duró 54 min 54 s. La [PR #490](https://github.com/ebotiab/Oniel/pull/490) se abrió a las 19:24:50 y se fusionó a las 19:58:45. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50130063809) y la fusión llevaron 33 min 55 s. El despliegue y su verificación ocuparon 13 min 25 s. Se han preparado en paralelo el extremo de la línea 160 y el cotejo de la 130 con las estaciones entre Palencia y León.

Van 62 entregas verificadas. La mediana desde la apertura de la PR es de 21 min 32 s en 51 ciclos de servidor. Entre entregas de datos hubo 34 intervalos con una mediana de 43 min 15 s. Quedan 38 ejes sin correspondencia en 25 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Se añaden 144,588 km sobre la medición de #487. Las vías convencionales y la alta velocidad tienen ahora recorridos y patrones separados. La base nacional se recalcula a 7.265,032 km tras identificar 65 m de uso regional en Valladolid. La revisión de los servicios del norte incluye los Avant que ya usan la alta velocidad y descuenta 800 m de vía convencional junto al cambiador de Burgos para los Alvia 00621 y 00622.

### Acceso al andén de Santander

Desde las 19:07:11 hasta la [verificación en el visor](9363fb5/visor.json) a las 20:41:58 transcurrieron 94 min 47 s. El turno de datos empezó a las 20:12:10 y duró 29 min 48 s. La [PR #491](https://github.com/ebotiab/Oniel/pull/491) se abrió a las 20:18:44 y se fusionó a las 20:30:21. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50136537562) y la fusión llevaron 11 min 37 s. El despliegue y su verificación ocuparon 11 min 37 s. En paralelo se ha cotejado la vía convencional de Palencia a León con las paradas de las cinco ediciones de Renfe.

Van 63 entregas verificadas. La mediana desde la apertura de la PR es de 21 min 50 s en 52 ciclos de servidor. Entre entregas de datos hubo 35 intervalos con una mediana de 42 min 26 s. Quedan 38 ejes sin correspondencia en 25 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. La línea de Palencia alcanza el andén de ancho ibérico de Santander. Se recuperan 366 m sobre el eje 160. La geometría de la ficha se prolonga 398 m según el trazado de OpenStreetMap.

### Palencia–León por Sahagún

Desde las 19:08:14 hasta la [verificación en el visor](c67309e/visor.json) a las 21:23:52 transcurrieron 135 min 38 s. El turno de datos empezó a las 20:41:58 y duró 41 min 54 s. La [PR #492](https://github.com/ebotiab/Oniel/pull/492) se abrió a las 20:50:45 y se fusionó a las 21:13:06. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50144759036) y la fusión llevaron 22 min 21 s. El despliegue y su verificación ocuparon 10 min 46 s. En paralelo se ha comprobado el acceso de los trenes que cambian de ancho en Villamuriel.

Van 64 entregas verificadas. La mediana desde la apertura de la PR es de 22 min 07 s en 53 ciclos de servidor. Entre entregas de datos hubo 36 intervalos con una mediana de 42 min 20 s. Quedan 38 ejes sin correspondencia en 25 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. La vía convencional entre Palencia y León se distingue de la de alta velocidad por la secuencia de paradas. Aporta 122,645 km sobre la 130, incluidos 37 m que se reconocen ya en la referencia inicial de León.

### Cambiador de Villamuriel y enlace de Soto de Cerrato

Desde las 17:42:41 hasta la [verificación en el visor](cfaaf8b/visor.json) a las 22:03:37 transcurrieron 260 min 56 s. El turno de datos empezó a las 21:23:52 y duró 39 min 45 s. La [PR #493](https://github.com/ebotiab/Oniel/pull/493) se abrió a las 21:30:32 y se fusionó a las 21:52:43. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50152680792) y la fusión llevaron 22 min 11 s. El despliegue y su verificación ocuparon 10 min 54 s. En paralelo se ha revisado el acceso de los trenes que cambian de ancho en Burgos.

Van 65 entregas verificadas. La mediana desde la apertura de la PR es de 22 min 07 s en 54 ciclos de servidor. Entre entregas de datos hubo 37 intervalos con una mediana de 42 min 13 s. Quedan 38 ejes sin correspondencia en 25 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Hay 1,765 km adicionales entre el acceso de alta velocidad y la vía ibérica. Al revisar las agujas del enlace de Soto de Cerrato se reconocen otros 4,388 km que ya figuraban en el trazado de partida. La comparación se recalcula sobre la nueva referencia.

### Cambiador de Burgos

Desde las 18:09:31 hasta la [verificación en el visor](f303e7d/visor.json) a las 22:32:16 transcurrieron 262 min 45 s. El turno de datos empezó a las 22:03:37 y duró 28 min 39 s. La [PR #495](https://github.com/ebotiab/Oniel/pull/495) se abrió a las 22:10:20 y se fusionó a las 22:21:17. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50158435946) y la fusión llevaron 10 min 57 s. El despliegue y su verificación ocuparon 10 min 59 s. En paralelo se han examinado las conexiones con la vía de Ponferrada y los dos cambiadores de León.

Van 66 entregas verificadas. La mediana desde la apertura de la PR es de 22 min 07 s en 55 ciclos de servidor. Entre entregas de datos hubo 38 intervalos con una mediana de 42 min 04 s. Quedan 37 ejes sin correspondencia en 24 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Se han añadido 699 m en la conexión entre el andén de alta velocidad de Burgos y la vía ibérica. Los trenes que vienen por la convencional de Valladolid conservan su recorrido directo a Miranda de Ebro.

### Actualización de SNCF en Portbou

Desde las 22:12:04 hasta la [verificación en el visor](bc289fd/visor.json) a las 23:44:43 transcurrieron 92 min 39 s. El turno de datos empezó a las 22:32:16 y duró 72 min 27 s. La [PR #498](https://github.com/ebotiab/Oniel/pull/498) se abrió a las 23:07:54 y se fusionó a las 23:33:17. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50169371570) y la fusión llevaron 25 min 23 s. El despliegue y su verificación ocuparon 11 min 26 s. En paralelo se han preparado los accesos de León y se ha delimitado el tramo entre Villabona y Avilés. Tras una interrupción de la sesión se repitieron las pruebas locales de la API y el servidor.

Van 67 entregas verificadas. La mediana desde la apertura de la PR es de 22 min 07 s en 56 ciclos de servidor. Entre entregas de datos hubo 39 intervalos con una mediana de 42 min 13 s. Quedan 37 ejes sin correspondencia en 24 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Se ha contrastado el calendario ferroviario de la K8 y la alta velocidad en el Pertús. El 18 de diciembre se excluyen dos autocares en Portbou. Se conserva el día 18 como referencia de la red al preferir las fechas sin ausencias regionales conocidas en Aragón.

### Vilecha, Clasificación y Quintana-Raneros

Desde las 18:09:48 hasta la [verificación en el visor](4249aad/visor.json) a las 00:46:45 transcurrieron 396 min 57 s. El turno de datos empezó a las 23:44:43 y duró 62 min 02 s. La [PR #500](https://github.com/ebotiab/Oniel/pull/500) se abrió a las 23:53:34 y se fusionó a las 00:31:36. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50181999995) y la fusión llevaron 38 min 02 s. El despliegue y su verificación ocuparon 15 min 09 s. Se preparó a la vez el acceso a Avilés desde Villabona de Asturias.

Van 68 entregas verificadas. La mediana desde la apertura de la PR es de 22 min 07 s en 57 ciclos de servidor. Entre entregas de datos hubo 40 intervalos con una mediana de 42 min 20 s. Quedan 34 ejes sin correspondencia en 23 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. La revisión del acceso de León descuenta 37 m en la medida de partida y corrige la llegada por la 800. Se verifican 8,644 km adicionales, manteniendo una sola vez el acceso a los andenes. Al resolver los desvíos se descartan antes los caminos que obligarían a volver por el mismo nudo. En el ensayo de 3.913 búsquedas del trazado de León el tiempo pasó de 89,4 a 5,9 segundos, con salida idéntica.

### Villabona de Asturias – Avilés

Desde las 21:54:50 hasta la [verificación en el visor](86c6141/visor.json) a las 01:28:56 transcurrieron 214 min 06 s. El turno de datos empezó a las 00:46:45 y duró 42 min 11 s. La [PR #503](https://github.com/ebotiab/Oniel/pull/503) se abrió a las 00:54:24 y se fusionó a las 01:15:15. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50187429651) y la fusión llevaron 20 min 51 s. El despliegue y su verificación ocuparon 13 min 41 s. Se cotejó en paralelo la 800 hacia Ponferrada.

Van 69 entregas verificadas. La mediana desde la apertura de la PR es de 22 min 40 s en 58 ciclos de servidor. Entre entregas de datos hubo 41 intervalos con una mediana de 42 min 13 s. Quedan 33 ejes sin correspondencia en 22 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. El ramal añade 17,448 km comprobados tras descontar los 252 m de la entrada compartida en Villabona. Se comprobó qué trenes admiten viajeros entre Oviedo y Avilés y qué trenes siguen por Asturias sin atender ese trayecto local.

### Quintana-Raneros – Ponferrada por Astorga

Desde las 23:01:35 hasta la [verificación en el visor](d2c8c52/visor.json) a las 02:05:03 transcurrieron 183 min 28 s. El turno de datos empezó a las 01:28:56 y duró 36 min 07 s. La [PR #507](https://github.com/ebotiab/Oniel/pull/507) se abrió a las 01:38:49 y se fusionó a las 01:51:40. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50194217187) y la fusión llevaron 12 min 51 s. El despliegue y su verificación ocuparon 13 min 23 s. Se cotejó en paralelo el recorrido de Ponferrada a Ourense y la salida hacia Lugo.

Van 71 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 14 s en 59 ciclos de servidor. Entre entregas de datos hubo 42 intervalos con una mediana de 42 min 12 s. Quedan 33 ejes sin correspondencia en 22 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. La 800 añade 118,465 km comprobados de Quintana-Raneros a Ponferrada. Se han contrastado los trece tramos de la 800 por Astorga y el paso del lazo de Brañuelas en sentidos opuestos.

### De Ponferrada a Ourense por Monforte

Desde las 23:37:31 hasta la [verificación en el visor](83ee6b4/visor.json) a las 02:43:02 transcurrieron 185 min 31 s. El turno de datos empezó a las 02:05:03 y duró 37 min 59 s. La [PR #509](https://github.com/ebotiab/Oniel/pull/509) se abrió a las 02:15:34 y se fusionó a las 02:28:17. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50199604729) y la fusión llevaron 12 min 43 s. El despliegue y su verificación ocuparon 14 min 45 s. Se estudiaron en paralelo Lugo y la inversión de marcha de Betanzos-Infesta.

Van 72 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 14 s en 60 ciclos de servidor. Entre entregas de datos hubo 43 intervalos con una mediana de 42 min 11 s. Quedan 32 ejes sin correspondencia en 22 grupos de trabajo y 6 ampliaciones de ejes con una parte ya contrastada. La 800 y la 810 añaden 156,101 km comprobados por el valle del Sil. La 800 y la 810 se encuentran en Monforte. El visor distingue la inversión de los trenes que recorren el valle del Sil y los pasos por el Miño hacia Ourense.

### De Monforte de Lemos a A Coruña por Lugo

Desde las 00:08:44 hasta la [verificación en el visor](cf289ec/visor.json) a las 03:18:18 transcurrieron 189 min 34 s. El turno de datos empezó a las 02:43:02 y duró 35 min 16 s. La [PR #511](https://github.com/ebotiab/Oniel/pull/511) se abrió a las 02:51:40 y se fusionó a las 03:03:18. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50204655883) y la fusión llevaron 11 min 38 s. El despliegue y su verificación ocuparon 15 min 00 s. En paralelo se estudió el ramal de Ferrol y la actualización de Renfe del día 18.

Van 73 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 14 s en 61 ciclos de servidor. Entre entregas de datos hubo 44 intervalos con una mediana de 42 min 02 s. Quedan 32 ejes sin correspondencia en 22 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. La vía hasta A Coruña añade 187,768 km. El inventario descuenta en A Coruña 229 m de referencia que rebasan las dos toperas. Se han contrastado las circulaciones por Sarria y Lugo, los trenes sin parada entre Betanzos-Infesta y A Coruña y las inversiones de marcha en A Coruña.

### De Betanzos-Infesta a Ferrol

Desde las 00:28:17 hasta la [verificación en el visor](e5067a4/visor.json) a las 04:09:44 transcurrieron 221 min 27 s. El turno de datos empezó a las 03:18:18 y duró 51 min 26 s. La [PR #512](https://github.com/ebotiab/Oniel/pull/512) se abrió a las 03:30:16 y se fusionó a las 03:54:44. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50211786450) y la fusión llevaron 24 min 28 s. El despliegue y su verificación ocuparon 15 min 00 s. En paralelo se cotejaron los originales de los horarios y los planes de transporte del Miño.

Van 74 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 18 s en 62 ciclos de servidor. Entre entregas de datos hubo 45 intervalos con una mediana de 42 min 11 s. Quedan 31 ejes sin correspondencia en 21 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. La 804 añade 42,451 km. Se descuentan del inventario los 370 m iniciales que comparte con la 800. El trazado distingue el paso dos veces por la aguja y el cambio de sentido de los regionales de A Coruña en Betanzos-Infesta. Se comprueba también la llegada del 12692 después de medianoche.

### Horario de Renfe del 18 de diciembre

Desde las 01:11:52 hasta la [verificación en el visor](242588a/visor.json) a las 05:01:41 transcurrieron 229 min 49 s. El turno de datos empezó a las 04:09:44 y duró 51 min 57 s. La [PR #514](https://github.com/ebotiab/Oniel/pull/514) se abrió a las 04:21:40 y se fusionó a las 04:48:49. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50216555210) y la fusión llevaron 27 min 09 s. El despliegue y su verificación ocuparon 12 min 52 s. También se compararon los avisos de Adif, Renfe y CP en torno al Miño y las variantes de la costa atlántica.

Van 75 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 23 s en 63 ciclos de servidor. Entre entregas de datos hubo 46 intervalos con una mediana de 42 min 12 s. Quedan 31 ejes sin correspondencia en 21 grupos de trabajo y 5 ampliaciones de ejes con una parte ya contrastada. El relevo de Renfe conserva la longitud de los trazados. Se contrastan 29 números que cambian respecto al día anterior, los pasos por Vilafranca y el histórico de los días 16 y 17.

### De Ourense a Vigo-Guixar y al puente internacional de Tui

Desde las 01:42:59 hasta la [verificación en el visor](22e632d/visor.json) a las 05:49:57 transcurrieron 246 min 58 s. El turno de datos empezó a las 05:01:41 y duró 48 min 16 s. La [PR #518](https://github.com/ebotiab/Oniel/pull/518) se abrió a las 05:21:13 y se fusionó a las 05:31:27. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50224016743) y la fusión llevaron 10 min 14 s. El despliegue y su verificación ocuparon 18 min 30 s. En paralelo se estudió la entrada a Redondela y la separación entre los dos itinerarios por Vilagarcía.

Van 76 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 34 s en 64 ciclos de servidor. Entre entregas de datos hubo 47 intervalos con una mediana de 42 min 13 s. Quedan 30 ejes sin correspondencia en 20 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Se incorporan 135,579 km en el Miño. La 816 añade 988 m. Se separan de la 814 los 858 m del empalme directo con Guillarei que no recorre el Celta. El plan por carretera del Miño deja al tren en Guillarei. El Celta sale por carretera de Vigo a Valença. Se distinguen las obras del acceso a Vigo-Guixar y las circulaciones que en enero cambian a Vigo-Urzáiz.

### Las variantes del Eje Atlántico por Padrón, Portela y Cesantes

Desde las 02:32:17 hasta la [verificación en el visor](0773694/visor.json) a las 07:05:09 transcurrieron 272 min 52 s. El turno de datos empezó a las 05:49:57 y duró 75 min 12 s. La [PR #521](https://github.com/ebotiab/Oniel/pull/521) se abrió a las 06:23:12 y se fusionó a las 06:48:10. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50233540201) y la fusión llevaron 24 min 58 s. El despliegue y su verificación ocuparon 16 min 59 s. En paralelo se comprobó la bifurcación de Valorio y la salida de Zamora.

Van 78 entregas verificadas. La mediana desde la apertura de la PR es de 23 min 44 s en 65 ciclos de servidor. Entre entregas de datos hubo 48 intervalos con una mediana de 42 min 20 s. Quedan 27 ejes sin correspondencia en 19 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. El balance de esta entrega aumenta en 38,542 km. Al revisar el eje 824 se acreditan 738 m más que ya estaban publicados al inicio. La referencia descuenta 352 m de salida común en Redondela. Quedan por separar algunos tramos paralelos. Con el [corte de partida revisado](revision-52/inicio.json) la red pasa de 7.270,118 a [9.979,374 km únicos](revision-52/resumen.json), un aumento de 2.709,256 km. La 818 da servicio a Padrón, Pontecesures y Catoira. La 828 pasa por Portela y la salida de Redondela hacia Arcade sirve a Cesantes. Se distinguen los trenes de ambas terminales de Vigo y el cambio de cabecera de enero.

### De Ourense a Santiago por O Carballiño y Lalín

Desde las 03:58:52 hasta la [verificación en el visor](c04965a/visor.json) a las 07:46:37 transcurrieron 227 min 45 s. El turno de datos empezó a las 07:05:09 y duró 41 min 28 s. La [PR #524](https://github.com/ebotiab/Oniel/pull/524) se abrió a las 07:16:27 y se fusionó a las 07:30:08. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50238651891) y la fusión llevaron 13 min 41 s. El despliegue y su verificación ocuparon 16 min 29 s. Se ensayó también la edición de los regionales de Catalunya del día 18 y la vía mixta de Valorio.

Van 79 entregas verificadas. La mediana desde la apertura de la PR es de 24 min 20 s en 66 ciclos de servidor. Entre entregas de datos hubo 49 intervalos con una mediana de 42 min 13 s. Quedan 26 ejes sin correspondencia en 18 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. La vía por O Carballiño añade 124,900 km únicos tras separar los accesos compartidos. La línea 822 se separa de la de alta velocidad en Coto da Torre y vuelve a ella en A Grandeira. Se distinguen los regionales que terminan en O Carballiño de los que siguen hasta Santiago de Compostela.

### El horario de los regionales de Catalunya

Desde las 05:13:24 hasta la [verificación en el visor](18b5b34/visor.json) a las 08:28:50 transcurrieron 195 min 26 s. El turno de datos empezó a las 07:46:37 y duró 42 min 13 s. La [PR #526](https://github.com/ebotiab/Oniel/pull/526) se abrió a las 08:02:11 y se fusionó a las 08:13:57. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50244766294) y la fusión llevaron 11 min 46 s. El despliegue y su verificación ocuparon 14 min 53 s. En paralelo se han comprobado los cambios de ancho entre Zamora y Valorio y el trazado de la 502 desde Cáceres.

Van 80 entregas verificadas. La mediana desde la apertura de la PR es de 24 min 55 s en 67 ciclos de servidor. Entre entregas de datos hubo 50 intervalos con una mediana de 42 min 13 s. Quedan 26 ejes sin correspondencia en 18 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. El cambio de horario conserva la longitud de los trazados. Se incorporan 117 combinaciones de número y fecha el sábado 16 de enero. Se distinguen los trenes regionales de las líneas de Cercanías.

### De Medina del Campo a Puebla de Sanabria por Zamora

Desde las 04:29:00 hasta la [verificación en el visor](00558cd/visor.json) a las 09:20:09 transcurrieron 291 min 09 s. El turno de datos empezó a las 08:28:50 y duró 51 min 19 s. La [PR #527](https://github.com/ebotiab/Oniel/pull/527) se abrió a las 08:43:30 y se fusionó a las 09:01:51. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50250481647) y la fusión llevaron 18 min 21 s. El despliegue y su verificación ocuparon 18 min 18 s. Se estudia también la vía por Zafra hacia Huelva y Los Rosales.

Van 81 entregas verificadas. La mediana desde la apertura de la PR es de 25 min 34 s en 68 ciclos de servidor. Entre entregas de datos hubo 51 intervalos con una mediana de 42 min 13 s. Quedan 25 ejes sin correspondencia en 17 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. La línea suma 188,440 km únicos. Media Distancia suma además los 2,405 km que usa también la alta velocidad en la salida de Zamora. Se conserva la diferencia pendiente con la referencia de Adif. Se distingue la salida de Zamora por la vía mixta hasta Valorio y la de la línea de alta velocidad hacia Galicia. Los dos regionales unen Valladolid y Puebla de Sanabria. Tres estaciones técnicas del trayecto solo registran el paso del tren.

### De Cáceres a Valencia de Alcántara

Desde las 06:04:44 hasta la [verificación en el visor](a9c5788/visor.json) a las 10:01:52 transcurrieron 237 min 08 s. El turno de datos empezó a las 09:20:09 y duró 41 min 43 s. La [PR #532](https://github.com/ebotiab/Oniel/pull/532) se abrió a las 09:34:23 y se fusionó a las 09:47:00. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50258019296) y la fusión llevaron 12 min 37 s. El despliegue y su verificación ocuparon 14 min 52 s. Continúa el estudio de las conexiones hacia Huelva y Sevilla y del enlace en Los Rosales.

Van 82 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 14 s en 69 ciclos de servidor. Entre entregas de datos hubo 52 intervalos con una mediana de 42 min 13 s. Quedan 24 ejes sin correspondencia en 16 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Los dos tramos con servicio de la línea 502 suman 87,200 km de referencia. La salida de Cáceres conserva la catenaria hasta los 661 m. Se distingue de los tramos sin electrificar. En la 502 se separan los dos trenes de los miércoles, viernes y domingos de los días sin circulación. Los regionales terminan en Valencia de Alcántara y no llegan a la frontera portuguesa.

### De Mérida a Los Rosales por Zafra

Desde las 06:55:23 hasta la [verificación en el visor](3e02413/visor.json) a las 10:42:33 transcurrieron 227 min 10 s. El turno de datos empezó a las 10:01:52 y duró 40 min 41 s. La [PR #534](https://github.com/ebotiab/Oniel/pull/534) se abrió a las 10:15:36 y se fusionó a las 10:28:21. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50264435355) y la fusión llevaron 12 min 45 s. El despliegue y su verificación ocuparon 14 min 12 s. Continúa el análisis del tramo convencional de Córdoba a Sevilla por Palma del Río y la entrada de Los Rosales.

Van 83 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 26 s en 70 ciclos de servidor. Entre entregas de datos hubo 53 intervalos con una mediana de 42 min 13 s. Quedan 23 ejes sin correspondencia en 16 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Los siete tramos de la línea 516 suman 204,300 km de referencia. Se distinguen la salida electrificada de Mérida, la bifurcación de Zafra y el andén de la vía de Extremadura en Los Rosales. Los trenes de Sevilla siguen por Llerena y la Sierra Norte. Los de Madrid terminan su trayecto ferroviario en Zafra. Se separan las combinaciones por carretera.

### Zafra – Huelva por Jabugo

Desde las 06:55:30 hasta la [verificación en el visor](6c078bf/visor.json) a las 12:32:16 transcurrieron 336 min 46 s. El turno de datos empezó a las 10:42:33 y duró 109 min 43 s. La [PR #539](https://github.com/ebotiab/Oniel/pull/539) se abrió a las 11:39:51 y se fusionó a las 12:15:11. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50280027750) y la fusión llevaron 35 min 20 s. El despliegue y su verificación ocuparon 17 min 05 s. Se estudia también la salida de Ciudad Real hacia Puertollano y Mérida.

Van 86 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 38 s en 71 ciclos de servidor. Entre entregas de datos hubo 54 intervalos con una mediana de 42 min 13 s. Quedan 22 ejes sin correspondencia en 15 grupos de trabajo y 4 ampliaciones de ejes con una parte ya contrastada. Los seis tramos de referencia de la 512 y su continuación por la vía general hasta la aguja de Huelva suman 182,072 km únicos. Las vías comunes con la 516 y la 440 ya se habían medido. Se distinguen los trenes que solo llegan a Jabugo de los que continúan hasta Zafra. En Huelva se separa la entrada por Gibraleón de la que viene de Sevilla.

### Córdoba – Sevilla por Palma del Río

Desde las 06:25:39 hasta la [verificación en el visor](2083d9b/visor.json) a las 13:49:19 transcurrieron 383 min 40 s. El turno de datos empezó a las 12:32:16 y duró 77 min 03 s. La [PR #544](https://github.com/ebotiab/Oniel/pull/544) se abrió a las 12:46:37 y se fusionó a las 13:30:59. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50293607316) y la fusión llevaron 44 min 22 s. El despliegue y su verificación ocuparon 18 min 20 s. Se revisan también las referencias de la señalización en Extremadura (#535).

Van 87 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 38 s en 72 ciclos de servidor. Entre entregas de datos hubo 55 intervalos con una mediana de 42 min 13 s. Quedan 22 ejes sin correspondencia en 15 grupos de trabajo y 3 ampliaciones de ejes con una parte ya contrastada. Queda revisado el eje 400 completo. Se añaden 122,874 km de referencia de las secciones por Palma del Río y 11 metros del enlace con el tramo ya medido. La entrada en Santa Justa por Los Naranjos se cuenta una sola vez. La línea convencional se distingue de la de alta velocidad. Los trenes de Zafra se incorporan después de su parada en Los Rosales.

### Ciudad Real – Mérida por Puertollano

Desde las 08:15:19 hasta la [verificación en el visor](44c7958/visor.json) a las 14:46:02 transcurrieron 330 min 43 s. El turno de datos empezó a las 13:49:19 y duró 56 min 43 s. La [PR #546](https://github.com/ebotiab/Oniel/pull/546) se abrió a las 13:59:24 y se fusionó a las 14:29:54. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50303102317) y la fusión llevaron 30 min 30 s. El despliegue y su verificación ocuparon 16 min 08 s. Se contrasta el acceso desde Osuna a Bobadilla (#538) y las vías de Montijo (#540).

Van 88 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 73 ciclos de servidor. Entre entregas de datos hubo 56 intervalos con una mediana de 42 min 20 s. Quedan 22 ejes sin correspondencia en 15 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La línea 520 añade 277,916 km únicos. En la referencia provisional se han descontado 109 m de la topera de Ciudad Real, fuera del recorrido. El cambio no afecta al inicio. El tramo al oeste de La Garrovilla sigue en #540. Se separan las dos vías de distinto ancho entre Ciudad Real y Puertollano y se distinguen los servicios de Cabeza del Buey y Villanueva de la Serena.

### el ASFA en Extremadura

Desde las 09:24:35 hasta la [verificación en el visor](ce2a079/visor.json) a las 15:20:45 transcurrieron 296 min 10 s. El turno de datos empezó a las 14:46:02 y duró 34 min 43 s. La [PR #550](https://github.com/ebotiab/Oniel/pull/550) se abrió a las 14:57:40 y se fusionó a las 15:07:30. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50310058640) y la fusión llevaron 9 min 50 s. El despliegue y su verificación ocuparon 13 min 15 s. Se contrasta la continuidad de Antequera-Santa Ana a Bobadilla (#538) y hacia Málaga (#543).

Van 89 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 38 s en 74 ciclos de servidor. Entre entregas de datos hubo 57 intervalos con una mediana de 42 min 13 s. Quedan 22 ejes sin correspondencia en 15 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La revisión de la señalización en dos líneas ya medidas mantiene los kilómetros y los recorridos. Se comprueba la fuente para la protección del tren en Cáceres – Valencia de Alcántara y Mérida – Zafra, y se conserva la ausencia de dato al sur de Zafra.

### los límites de velocidad en las agujas

Desde las 12:27:43 hasta la [verificación en el visor](3812902/visor.json) a las 16:02:59 transcurrieron 215 min 16 s. El turno de datos empezó a las 15:20:45 y duró 42 min 14 s. La [PR #551](https://github.com/ebotiab/Oniel/pull/551) se abrió a las 15:30:26 y se fusionó a las 15:49:34. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50315983788) y la fusión llevaron 19 min 08 s. El despliegue y su verificación ocuparon 13 min 25 s. Se contrastan también los servicios de El Chorro (#543) y los autobuses de Algeciras (#541).

Van 90 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 75 ciclos de servidor. Entre entregas de datos hubo 58 intervalos con una mediana de 42 min 14 s. Quedan 22 ejes sin correspondencia en 15 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Se revisan dos velocidades en líneas ya medidas. No cambian la longitud de los tramos ni el número de viajes. Se evita atribuir la velocidad de la vía vecina a un tramo que acaba justo en la aguja.

### Utrera – Bobadilla por Osuna

Desde las 11:24:12 hasta la [verificación en el visor](78b32fc/visor.json) a las 16:38:50 transcurrieron 314 min 38 s. El turno de datos empezó a las 16:02:59 y duró 35 min 51 s. La [PR #553](https://github.com/ebotiab/Oniel/pull/553) se abrió a las 16:13:05 y se fusionó a las 16:22:30. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50323916422) y la fusión llevaron 9 min 25 s. El despliegue y su verificación ocuparon 16 min 20 s. Se comprueban también los transbordos de Algeciras (#541), las vías de Montijo (#540) y las horas de paso en los enlaces (#545).

Van 91 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 38 s en 76 ciclos de servidor. Entre entregas de datos hubo 59 intervalos con una mediana de 42 min 13 s. Quedan 20 ejes sin correspondencia en 14 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Las líneas 422, 460, 418 y 430 hasta Bobadilla aportan 122,932 km de referencia. Se usa el origen B5103 de Adif, 54 m antes del aparato de vía, y se comprueba la continuidad de la plataforma con la 400. Los regionales salen de la línea de Cádiz en la bifurcación Utrera. Se distinguen los de Osuna de los que siguen por Antequera-Santa Ana y Bobadilla.

### Bobadilla – Málaga por El Chorro

Desde las 12:39:34 hasta la [verificación en el visor](c49fc88/visor.json) a las 17:24:15 transcurrieron 284 min 41 s. El turno de datos empezó a las 16:38:50 y duró 45 min 25 s. La [PR #555](https://github.com/ebotiab/Oniel/pull/555) se abrió a las 16:46:33 y se fusionó a las 17:05:58. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50331968512) y la fusión llevaron 19 min 25 s. El despliegue y su verificación ocuparon 18 min 17 s. En paralelo se revisan Montijo (#540), los transbordos de Algeciras (#541) y las paradas de Ferrol a Ribadeo (#549).

Van 92 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 77 ciclos de servidor. Entre entregas de datos hubo 60 intervalos con una mediana de 42 min 14 s. Quedan 19 ejes sin correspondencia en 13 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La 430 y la 436 aportan 69,222 km. Al medir hasta los andenes se excluyen del objetivo 82 m de cabecera y 466 m hacia Los Prados por el lado de Fuengirola, sin efecto en el inicio. La comparación de los horarios de la C2 y de los regionales retira ocho patrones de Cercanías de la previsión. Se verifican los regionales que atraviesan El Chorro, Las Mellizas y Álora, incluidos los tres sin parada intermedia, y la entrada de superficie de María Zambrano.

### horas de paso entre líneas

Desde las 13:29:44 hasta la [verificación en el visor](ae8cbfd/visor.json) a las 17:57:12 transcurrieron 267 min 28 s. El turno de datos empezó a las 17:24:15 y duró 32 min 57 s. La [PR #557](https://github.com/ebotiab/Oniel/pull/557) se abrió a las 17:31:16 y se fusionó a las 17:41:30. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50338896459) y la fusión llevaron 10 min 14 s. El despliegue y su verificación ocuparon 15 min 42 s. En paralelo se revisan las dos vías de Montijo (#540) y los transbordos de Algeciras (#541).

Van 93 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 38 s en 78 ciclos de servidor. Entre entregas de datos hubo 61 intervalos con una mediana de 42 min 13 s. Quedan 19 ejes sin correspondencia en 13 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Entre las ediciones de Renfe desde el 16 de diciembre había 347 solapes y 74 intervalos por justificar en las uniones con horas conocidas. Tras el cambio quedan a cero. Se contrasta el paso entre líneas en Navarra, Galicia, Castilla y León y Extremadura. Los cruces en los que faltan horas o el tren pasa dos veces se estudian por separado.

### Ferrol – Ribadeo por Ortigueira y Viveiro

Desde las 14:35:32 hasta la [verificación en el visor](1699615/visor.json) a las 18:36:38 transcurrieron 241 min 06 s. El turno de datos empezó a las 17:57:12 y duró 39 min 26 s. La [PR #558](https://github.com/ebotiab/Oniel/pull/558) se abrió a las 18:08:50 y se fusionó a las 18:18:04. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50346002125) y la fusión llevaron 9 min 14 s. El despliegue y su verificación ocuparon 18 min 34 s. En paralelo se revisan las vías de Montijo (#540), los transbordos de Algeciras (#541) y el acceso a Trubia (#552).

Van 94 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 79 ciclos de servidor. Entre entregas de datos hubo 62 intervalos con una mediana de 42 min 13 s. Quedan 18 ejes sin correspondencia en 13 grupos de trabajo y 3 ampliaciones de ejes con una parte ya contrastada. Se incorporan 146,310 km de la 740. De las 238 coincidencias de número y día analizadas en la C1, se mantienen una vez las 236 con continuación regional. El 71800 del 1 de enero, que solo va de Ortigueira a Ferrol, coincide en todas las horas y paradas con la C1 y sale del objetivo regional. El del 25 de diciembre ya estaba solo en la C1. En Ferrol coinciden dos anchos sin continuidad física entre ellos. Se verifican las dos paradas de Viveiro y la previsión de obras de Adif entre Ortigueira y Ribadeo.

### Ribadeo – Oviedo por Pravia y Trubia

Desde las 15:37:34 hasta la [verificación en el visor](7a7b88a/visor.json) a las 19:23:01 transcurrieron 225 min 27 s. El turno de datos empezó a las 18:36:38 y duró 46 min 23 s. La [PR #560](https://github.com/ebotiab/Oniel/pull/560) se abrió a las 18:44:41 y se fusionó a las 19:04:19. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50354421112) y la fusión llevaron 19 min 38 s. El despliegue y su verificación ocuparon 18 min 42 s. En paralelo se contrastan los transbordos de Antequera y Algeciras (#541), la 770 entre Oviedo y Santander (#556) y las vías paralelas de Montijo (#540).

Van 95 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 80 ciclos de servidor. Entre entregas de datos hubo 63 intervalos con una mediana de 42 min 13 s. Quedan 17 ejes sin correspondencia en 12 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Al separar la 762 y la 760 se cuenta una sola vez la vía de acceso a Trubia. La longitud del catálogo en estudio baja 315 m por la superposición retirada. Entran 163,369 km únicos contrastados. En la 740 quedan 5 m de referencia sin verificar. La atención comercial de Cercanías entre Pravia y Oviedo se distingue de los regionales de la costa. Se comprueban 53 tramos, la vuelta por la misma aguja en Trubia y las cuatro fechas de Navidad y Año Nuevo en las que dos trenes se quedan en Ribadeo.

### rendimiento de la carga de horarios

Desde las 16:35:05 hasta la [verificación en el visor](3554eb8/visor.json) a las 19:53:13 transcurrieron 198 min 08 s. El turno de datos empezó a las 19:23:01 y duró 30 min 12 s. La [PR #562](https://github.com/ebotiab/Oniel/pull/562) se abrió a las 19:29:15 y se fusionó a las 19:36:56. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50360952256) y la fusión llevaron 7 min 41 s. El despliegue y su verificación ocuparon 16 min 17 s. Se siguen investigando Montijo (#540), los autobuses a Algeciras (#541) y las restricciones de la 740 (#348).

Van 96 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 81 ciclos de servidor. Entre entregas de datos hubo 64 intervalos con una mediana de 42 min 13 s. Quedan 17 ejes sin correspondencia en 12 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La prueba de control de #554 con la red de #553 y los 13 ficheros en la base aislada bajó de 78,5 a 56,4 segundos de CPU del importador. Coinciden todos los viajes y la instantánea antes y después con la red ampliada de #552. En la primera comparación en producción con las mismas 117 archivos de red y 13 ficheros de horarios, la importación bajó de 647 a 495 s (23,5 %). Dentro de ese tiempo, los horarios pasaron de 539 a 395 s. El despliegue del servidor se redujo de 11 min 34 s a 9 min 08 s. Es una pareja de mediciones, sin extrapolarla al plazo nacional. Se mantienen los 13 ficheros de horarios y las reglas de cada recorrido. El índice de viajes se crea de nuevo con cada fichero. Los modelos de las líneas se leen una vez por importación.

### Oviedo – Llanes – Santander

Desde las 17:02:37 hasta la [verificación en el visor](537125f/visor.json) a las 20:33:58 transcurrieron 211 min 21 s. El turno de datos empezó a las 19:53:13 y duró 40 min 45 s. La [PR #565](https://github.com/ebotiab/Oniel/pull/565) se abrió a las 20:00:39 y se fusionó a las 20:18:26. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50366635194) y la fusión llevaron 17 min 47 s. El despliegue y su verificación ocuparon 15 min 32 s. En paralelo se contrastan el acceso de vía métrica de Santander a Bilbao (#559) y las vías paralelas entre Montijo y Guadiana (#540).

Van 97 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 82 ciclos de servidor. Entre entregas de datos hubo 65 intervalos con una mediana de 42 min 13 s. Quedan 16 ejes sin correspondencia en 11 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La 770 añade 216,764 km únicos verificados. Se distinguen las plataformas paralelas de la 770 y la 780 en Santander. Se dejan fuera de la suma 165 m pendientes de contraste en la llegada a la terminal, por lo que los dos patrones con horario verificado que se añaden son los de Llanes. Se comprueban los 53 tramos, los trenes que terminan en Llanes y los que siguen a Santander, con las reducciones del 25 de diciembre y el 1 de enero.

### los enlaces y autobuses de Algeciras

Desde las 12:20:15 hasta la [verificación en el visor](7af1ebc/visor.json) a las 21:16:18 transcurrieron 536 min 03 s. El turno de datos empezó a las 20:33:58 y duró 42 min 20 s. La [PR #568](https://github.com/ebotiab/Oniel/pull/568) se abrió a las 20:41:31 y se fusionó a las 21:02:31. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50375960264) y la fusión llevaron 21 min 00 s. El despliegue y su verificación ocuparon 13 min 47 s. En paralelo se estudian los trazados entre Montijo y Guadiana (#540) y la línea de León a Aranguren.

Van 98 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 57 s en 83 ciclos de servidor. Entre entregas de datos hubo 66 intervalos con una mediana de 42 min 13 s. Quedan 16 ejes sin correspondencia en 11 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. El inventario pasa de 883 a 877 patrones provisionales al descontar cuatro de Media Distancia y dos de alta velocidad. Se conservan las líneas temporalmente interrumpidas y se distinguen los billetes de enlace de los trenes 02193 y 02082, con parada en Puente Genil-Herrera. Se excluyen las circulaciones íntegramente por carretera y se separan los billetes de enlace de los trenes que efectivamente prestan el servicio. Se mantienen las paradas ferroviarias de Puente Genil-Herrera.

### Santander – Bilbao La Concordia

Desde las 17:09:12 hasta la [verificación en el visor](abee5d0/visor.json) a las 21:50:51 transcurrieron 221 min 39 s. El turno de datos empezó a las 21:16:18 y duró 34 min 33 s. La [PR #569](https://github.com/ebotiab/Oniel/pull/569) se abrió a las 21:24:58 y se fusionó a las 21:34:44. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50381365624) y la fusión llevaron 9 min 46 s. El despliegue y su verificación ocuparon 16 min 07 s. En paralelo se estudian los trazados entre Montijo y Guadiana (#540), Grisén (#310) y Majarabique (#311).

Van 99 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 84 ciclos de servidor. Entre entregas de datos hubo 67 intervalos con una mediana de 42 min 13 s. Quedan 15 ejes sin correspondencia en 10 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La 780 y los metros pendientes de la 770 añaden 118,652 km únicos. Hay 37 estaciones y apeaderos nuevos. Se separan las vías de ancho métrico hasta los andenes de Santander y se excluye el tramo de autobús de los regionales de León. El contraste incluye los regionales de León desde Aranguren, distingue los servicios de Cercanías que comparten infraestructura e identifica los trenes cortos del 24 y el 31 de diciembre.

### La Asunción Universidad – Aranguren

Desde las 18:00:37 hasta la [verificación en el visor](4e01776/visor.json) a las 22:30:15 transcurrieron 209 min 38 s. El turno de datos empezó a las 21:50:51 y duró 39 min 24 s. La [PR #571](https://github.com/ebotiab/Oniel/pull/571) se abrió a las 21:57:31 y se fusionó a las 22:16:13. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50386883011) y la fusión llevaron 18 min 42 s. El despliegue y su verificación ocuparon 14 min 02 s. En paralelo se estudian Montijo y Guadiana (#540), Grisén (#310) y Majarabique (#311).

Van 100 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 57 s en 85 ciclos de servidor. Entre entregas de datos hubo 68 intervalos con una mediana de 42 min 12 s. Quedan 14 ejes sin correspondencia en 9 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Se suman 309,337 km únicos de la 790 y 48 estaciones y apeaderos. Los dos regionales aprovechan la 780 a partir de Aranguren. La lanzadera de autobús de León queda fuera de la parte ferroviaria. Se sigue el regional de La Asunción Universidad hasta Bilbao por la 790 y la 780, con nueve paradas adicionales en el sentido de León. En Mataporquera se distinguen los dos anchos.

### Xàtiva – Alcoi

Desde las 18:32:59 hasta la [verificación en el visor](8f17e3d/visor.json) a las 23:02:25 transcurrieron 209 min 26 s. El turno de datos empezó a las 22:30:15 y duró 32 min 10 s. La [PR #575](https://github.com/ebotiab/Oniel/pull/575) se abrió a las 22:39:19 y se fusionó a las 22:50:01. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50393867152) y la fusión llevaron 10 min 42 s. El despliegue y su verificación ocuparon 12 min 24 s. En paralelo se contrastan los accesos a Bobadilla por Antequera y las paradas exclusivas de Cercanías entre València y Xàtiva.

Van 101 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 86 ciclos de servidor. Entre entregas de datos hubo 69 intervalos con una mediana de 42 min 11 s. Quedan 13 ejes sin correspondencia en 8 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La 342 aporta 63,715 km en obras. Se descuentan cuatro patrones provisionales que incluían un viaje de Cercanías y autobús. En la edición del día 18 desaparecen 79 variantes de billete y 869 pasos por la vía de Xàtiva. Se incorporan las once paradas de la línea 342 y se distinguen las obras, los autobuses sustitutivos y los trenes de la C2. Ningún billete entre València y Alcoi genera un tren de Media Distancia por la vía cerrada.

### Bobadilla – Ronda – Algeciras

Desde las 19:57:23 hasta la [verificación en el visor](98aa2a3/visor.json) a las 23:52:23 transcurrieron 235 min 00 s. El turno de datos empezó a las 23:02:25 y duró 49 min 58 s. La [PR #577](https://github.com/ebotiab/Oniel/pull/577) se abrió a las 23:17:09 y se fusionó a las 23:40:10. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50401845539) y la fusión llevaron 23 min 01 s. El despliegue y su verificación ocuparon 12 min 13 s. En paralelo se revisan las paradas exclusivas de Cercanías de València a Xàtiva y la continuidad en los nudos de Pajares.

Van 102 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 57 s en 87 ciclos de servidor. Entre entregas de datos hubo 70 intervalos con una mediana de 42 min 12 s. Quedan 12 ejes sin correspondencia en 8 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La 420 aporta 176,538 km en servicio suspendido. En la edición del 8 de noviembre se han corregido seis viajes duplicados y 106 pasos por cuatro líneas. Se recupera la vía de Ronda hasta Algeciras con sus quince paradas. Se distinguen la restricción de capacidad hasta San Roque y la sustitución de los servicios de viajeros por autobuses hasta Algeciras.

### Antequera AV – Las Maravillas – Antequera-Santa Ana y cambiador

Desde las 20:32:23 hasta la [verificación en el visor](632b3e5/visor.json) a las 00:25:03 transcurrieron 232 min 40 s. El turno de datos empezó a las 23:52:23 y duró 32 min 40 s. La [PR #579](https://github.com/ebotiab/Oniel/pull/579) se abrió a las 00:02:58 y se fusionó a las 00:12:42. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50406900921) y la fusión llevaron 9 min 44 s. El despliegue y su verificación ocuparon 12 min 21 s. En paralelo se prueba el índice de paradas en la validación de los trece horarios.

Van 103 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 88 ciclos de servidor. Entre entregas de datos hubo 71 intervalos con una mediana de 42 min 11 s. Quedan 10 ejes sin correspondencia en 7 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Dos accesos aportan 17,002 km únicos. Siguen pendientes 74 m en el extremo de Antequera AV. No se atribuyen al regional los 3,310 km directos de la 420 que omiten Antequera-Santa Ana. El corredor de ancho ibérico y el cambiador comparten parte de sus accesos con la línea de Osuna. Se distinguen los andenes y la inversión en Antequera-Santa Ana.

### València – Silla – Xàtiva

Desde las 20:32:57 hasta la [verificación en el visor](94bd96d/visor.json) a las 00:59:18 transcurrieron 266 min 21 s. El turno de datos empezó a las 00:25:03 y duró 34 min 15 s. La [PR #580](https://github.com/ebotiab/Oniel/pull/580) se abrió a las 00:36:26 y se fusionó a las 00:47:07. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50411601368) y la fusión llevaron 10 min 41 s. El despliegue y su verificación ocuparon 12 min 11 s. En paralelo se contrastan los autobuses a Almería y el tramo por Huércal-Viator.

Van 104 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 89 ciclos de servidor. Entre entregas de datos hubo 72 intervalos con una mediana de 42 min 02 s. Quedan 10 ejes sin correspondencia en 7 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Se mantienen los 55,9 km compartidos. La retirada de nueve paradas exclusivas de la C2 conserva las circulaciones y los 938 pasos de tren sumados en cada tramo durante 40 días. Silla conserva las paradas de los regionales. Se retiran nueve paradas exclusivas de Cercanías y se conserva la vía compartida.

### selección de viajes en la validación de horarios

Desde las 20:27:37 hasta la [verificación en el visor](5357d8e/visor.json) a las 01:53:59 transcurrieron 266 min 22 s. El turno de datos empezó a las 00:59:18 y duró 54 min 41 s. La [PR #581](https://github.com/ebotiab/Oniel/pull/581) se abrió a las 01:06:22 y se fusionó a las 01:26:48. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50415493309) y la fusión llevaron 20 min 26 s. El despliegue y su verificación ocuparon 27 min 11 s. En paralelo se preparan los servicios por Huércal-Viator y la línea hasta Almería.

Van 105 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 90 ciclos de servidor. Entre entregas de datos hubo 73 intervalos con una mediana de 42 min 11 s. Quedan 10 ejes sin correspondencia en 7 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. En la red con 124 especificaciones y 13 horarios, la validación completa pasa de 59,553 a 43,958 s de CPU de usuario. Los informes coinciden byte a byte. La comparación se refiere a esta fase y no al plazo completo de entrega. Sobre la red anterior a esta entrega el ahorro de CPU en esa fase es del 26,2 %. En el primer ensayo sobre #568 fue del 32,9 %. La primera activación de la API tras la fusión dejó en ejecución la versión anterior. Al repetir el despliegue del mismo commit, Logfire acreditó la importación completada y el arranque a la 01:51 del día 19, sin errores de servidor. Para cada edición se buscan los viajes que pasan por las paradas de cada línea. Se comprueban después las mismas reglas que al recorrer la oferta completa.

### la edición de SNCF del 18 de diciembre

Desde las 21:12:20 hasta la [verificación en el visor](191650d/visor.json) a las 02:40:17 transcurrieron 267 min 57 s. El turno de datos empezó a las 01:53:59 y duró 46 min 18 s. La [PR #583](https://github.com/ebotiab/Oniel/pull/583) se abrió a las 02:02:13 y se fusionó a las 02:28:14. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50422405066) y la fusión llevaron 26 min 01 s. El despliegue y su verificación ocuparon 12 min 03 s. En paralelo se preparan el trazado y los puntos de servicio de Moreda a Almería.

Van 106 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 57 s en 91 ciclos de servidor. Entre entregas de datos hubo 74 intervalos con una mediana de 42 min 12 s. Quedan 10 ejes sin correspondencia en 7 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. La edición incorpora 660 TGV y 2.250 TER del 18 de diciembre al 31 de mayo. Se conservan las anteriores, y el aviso de los días 18 y 20 cita los trenes afectados y las horas de los autobuses. El viernes 18 vuelve a figurar en el horario de Portbou el TER 86960. El domingo 20 la edición oficial deja fuera cinco TER y conserva nueve. Los tres autocares de la K8 quedan fuera del recuento.

### los horarios por Huércal-Viator

Desde las 22:06:08 hasta la [verificación en el visor](2ec82e9/visor.json) a las 03:12:29 transcurrieron 306 min 21 s. El turno de datos empezó a las 02:40:17 y duró 32 min 12 s. La [PR #585](https://github.com/ebotiab/Oniel/pull/585) se abrió a las 02:49:43 y se fusionó a las 03:00:22. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50427738558) y la fusión llevaron 10 min 39 s. El despliegue y su verificación ocuparon 12 min 07 s. Se contrasta el enlace de Moreda y la entrada a Cartagena.

Van 107 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 48 s en 92 ciclos de servidor. Entre entregas de datos hubo 75 intervalos con una mediana de 42 min 11 s. Quedan 10 ejes sin correspondencia en 7 grupos de trabajo y 2 ampliaciones de ejes con una parte ya contrastada. Entre el 15 de diciembre y el 24 de enero Renfe ofrece 406 circulaciones. No se vuelven a contar las 82 ofertas de plazas de los dos trenes de Madrid. En los 40 días que cubre la aplicación se comprueban 396 trenes en ambos sentidos. El tren de Madrid y los regionales de Granada llegan a Huércal-Viator. Los autobuses a Almería y los billetes vendidos con otro número no añaden trenes.

### Moreda – Guadix – Almería

Desde las 22:00:23 hasta la [verificación en el visor](6ffc13a/visor.json) a las 03:41:26 transcurrieron 341 min 03 s. El turno de datos empezó a las 03:12:29 y duró 28 min 57 s. La [PR #586](https://github.com/ebotiab/Oniel/pull/586) se abrió a las 03:19:04 y se fusionó a las 03:28:23. El [CI](https://github.com/ebotiab/Oniel/actions/runs/50430835390) y la fusión llevaron 9 min 19 s. El despliegue y su verificación ocuparon 13 min 03 s. Avanza la comprobación de los regionales por Elx.

Van 108 entregas verificadas. La mediana desde la apertura de la PR es de 26 min 39 s en 93 ciclos de servidor. Entre entregas de datos hubo 76 intervalos con una mediana de 42 min 02 s. Quedan 9 ejes sin correspondencia en 7 grupos de trabajo y 1 ampliaciones de ejes con una parte ya contrastada. Los regionales y los trenes de Madrid toman la curva de la 414. La estación de Moreda queda fuera de ese recorrido. Se conserva la vía desde allí y el acceso de Almería durante las obras. Los trenes de Granada y Madrid llegan hasta Huércal-Viator. Se conserva la vía al centro de Almería donde el viaje continúa en autobús durante las obras.
