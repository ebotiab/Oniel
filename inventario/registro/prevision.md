# Tiempo de las entregas y alcance de la previsión

## Corte del 16 de diciembre de 2026 a las 16:54 en Madrid

Para el trabajo identificado, la previsión tras #383 es **de 91 a 200 horas naturales**, aproximadamente del **20 al 25 de diciembre** si se mantiene la actividad seguida y se dispone de las fuentes. La confianza es baja. No hay fecha de cierre nacional. Faltan, entre otros datos, horarios reutilizables para Ouigo desde el 13/12. También siguen abiertos el contraste de los regionales autonómicos, los accesos paralelos, los horarios de frontera y la conciliación de la red métrica.

### Muestra

- Las [ocho entregas de esta sesión](entregas.tsv) miden desde el inicio registrado hasta la verificación en el visor. #361 llevó 55 minutos, #366 191, #374 44, #372 73, #377 29, #380 23, #382 64 y #383 138. El lector de geometría de #383 transcurrió durante los turnos de #360 y #370. No se vuelven a sumar sus pruebas y esperas. La sección internacional de #382 incluye la geometría y los pasos hasta la frontera, sin estaciones comerciales nuevas. Su duración incluye el CI y la comprobación en producción. La revisión de la 050 sigue abierta por separado. La corrección de las pruebas de la clave en #380 transcurrió entera durante el turno de datos de #360. El arranque del inventario y los primeros 59 minutos de #366 se solapan con #361. Se usan 132 minutos de turno para #366. El trabajo de rendimiento de #374 transcurrió dentro de #372, sin sumar otros 44 minutos. El refresco de un solo recorrido en #377 tenía la extracción y la auditoría previa de #357 adelantadas. Su tiempo de turno no se aplica a los desvíos y aperturas que quedan.
- La única línea anterior con reserva y verificación final localizadas es [Pamplona–Altsasu](https://github.com/ebotiab/Oniel/issues/343#issuecomment-7311244186), unos 100 minutos desde las 11:51 a las 13:31 del 1 de diciembre.
- Como control de las esperas, las PR de líneas y enlaces [#315](https://github.com/ebotiab/Oniel/pull/315), [#326](https://github.com/ebotiab/Oniel/pull/326), [#327](https://github.com/ebotiab/Oniel/pull/327), [#332](https://github.com/ebotiab/Oniel/pull/332), [#333](https://github.com/ebotiab/Oniel/pull/333), [#337](https://github.com/ebotiab/Oniel/pull/337), [#339](https://github.com/ebotiab/Oniel/pull/339) y [#346](https://github.com/ebotiab/Oniel/pull/346) tardaron entre 11 y 64 minutos de apertura a fusión. Ese intervalo parcial no se trata como una entrega completa ni se vuelve a sumar. Los tiempos completos ya incluyen las pruebas, las correcciones y reintentos, la espera de despliegue y la comprobación.

### Hipótesis de trabajo

Se comparan los [118 ejes en estudio](revision-7/ejes.tsv) con los identificadores de tramo de la salida independiente `salida/esperado/tramos.tsv`. Los 60 ejes sin coincidencia medida se agrupan según sus tramos, cruces, fronteras y cambios de ancho. Cada fila es una hipótesis de tiempo efectivo de turno. Algunas fichas pueden compartir tarea y una conexión compleja puede exigir más de una entrega.

| Trabajo pendiente | Unidades | Minutos por unidad | Base de cálculo |
|---|---:|---:|---|
| Ramales y accesos con hasta tres tramos | 18 | 55–100 | De una entrega de datos breve a la línea con enlace de #343 |
| Recorridos con 4 a 20 tramos | 25 | 73–132 | Desde el ciclo de #372 al tiempo sin solapamiento de #366 |
| Más de 20 tramos, otros gestores, fronteras, cambios de ancho o geometría pendiente | 16 | 100–264 | Una línea con enlace, hasta dos entregas de la complejidad de #366 |
| Revisiones de lo publicado, por zonas | 9 | 55–132 | Hay 42 ejes parciales, 3 con coincidencia aún sin acreditar y 13 con toda la longitud ya contrastada |
| Calendarios, desvíos y reaperturas | 4 | 55–132 | #370, #371, #348 y #364 |
| Contraste y carga autonómica adicional | 3 | 100–264 | #367, #375 y #376 |
| Auditoría final y repetición del contraste | 1 | 73–132 | Prueba del conjunto y comprobación de producción |

Se asignan al tercer grupo los ejes 206, 270-fr y 677000 en una misma tarea de frontera, 508, 136, 158, 186, 800, 810, 740, 762, 770, 780, 790, 430-sur, 428 y 240. Ya incluyen las tareas de #362, #365 y #368. La suma de los extremos del cuadro da 5.503 y 11.964 minutos, redondeados hacia fuera a horas. El intervalo anterior a la verificación de #383 era de 92 a 202 horas. Las verificaciones adicionales que se hacen en paralelo con la entrega siguiente no se suman. El reparto se revisará tras la prueba en producción de los refuerzos y el ajuste del túnel en #379. El desglose de Portbou añade un eje al inventario. La previsión ya incluía ambos anchos en #368. Los metros y los porcentajes del mapa no determinan estos plazos.

### Reducción de los tiempos de entrega

Se va a medir el trabajo por corredor. Los accesos y enlaces que sirven a la misma familia de trenes pueden compartir un ciclo de pruebas y publicación. La lectura automática de tramos de Adif ya permite apartar las secuencias dudosas y revisar las restantes con los dos sentidos y los horarios. Las tareas de contraste se adelantan durante el CI y el despliegue. La previsión anterior a este cambio de método se conserva como comparación hasta disponer del tiempo completo de una primera entrega agrupada. No se descuentan esperas de dos tareas que ya se solapaban.
