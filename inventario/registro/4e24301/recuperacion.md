# Dos despliegues para la continuidad en Pravia

El [trabajo de las líneas 740 y 762](https://github.com/ebotiab/Oniel/issues/686#issuecomment-7892221405) se mantiene como una entrega hasta la verificación de la API, el visor y los horarios. Las horas corresponden a Madrid.

- La [PR #731](https://github.com/ebotiab/Oniel/pull/731) superó el [CI](https://github.com/ebotiab/Oniel/actions/runs/50749129384) y se fusionó el 21 de diciembre de 2026 a las 08:22:04. La carga agotó la cuota al registrar los horarios y el despliegue falló a las 08:32:53. El verificador devolvió 1. La versión anterior del servidor permaneció activa.
- La [PR #734](https://github.com/ebotiab/Oniel/pull/734) incorporó la [corrección del importador](https://github.com/ebotiab/Oniel/issues/732#issuecomment-7905116115). El [CI](https://github.com/ebotiab/Oniel/actions/runs/51018046283) y el control de producción terminaron correctamente. El verificador de Logfire devolvió 0 para el commit `4e24301e49566b674bb91845546158f36b1ccdda`.

## Prueba de carga

Se recargaron las 41 anotaciones y las diez conexiones en una base aislada. Las 51 filas mantuvieron la misma versión física. El tamaño de la base se mantuvo. La instantánea y los 9.117 registros de horario coinciden con la versión de Pravia.

Se compararon tableoid, ctid y xmin de cada fila en una base aislada. El tamaño antes de la carga era de 534.296.243 bytes y después de 534.296.243. Se recuperaron los resultados de 17 ediciones de horarios, 17 de ellas a través de verificaciones anteriores. Se comprobaron también la retirada y el traslado de una conexión, la modificación de un hito y la reversión de la carga ante un identificador repetido.

La medición depende de las páginas libres de la base de prueba y de su historial. No sirve para medir el almacenamiento de producción.

## Cronología de la verificación

El servicio quedó disponible el 22 de diciembre a las 10:28 de Madrid. A las 10:30 quedó registrada la [primera comprobación satisfactoria](https://github.com/ebotiab/Oniel/issues/732#issuecomment-7945433025). Al reanudar el contraste se repitió la verificación de Logfire a las 12:31 con el mismo commit. Se descargaron las 144 rutas y recursos de referencia. Se contrastaron la ficha y los dos esquemas en escritorio y móvil. La comprobación de las 7.682 consultas del inventario terminó a las 12:41 y la de los 2.035 recuentos y sus listas de trenes a las 12:44. Las horas y los intervalos incluyen la pausa entre los dos días y la segunda ronda de comprobaciones. El tiempo de espera del despliegue fue de unos doce minutos.

La fecha del 21 que figura en algunos recuentos corresponde al día analizado y se conserva para poder reproducir el ensayo. La primera fotografía estática ya contenía el nuevo andén aunque el contenido dinámico aún mostraba la revisión anterior. El [diagnóstico de la discrepancia](../pravia-732) se conserva como evidencia histórica.
