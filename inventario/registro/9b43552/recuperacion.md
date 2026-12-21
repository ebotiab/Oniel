# Dos despliegues para la salida de Cáceres

El [trabajo de la línea 026](https://github.com/ebotiab/Oniel/issues/684#issuecomment-7891718801) se mantiene como una entrega hasta la verificación de la API, el visor y los horarios. Las horas corresponden a Madrid.

- La [PR #723](https://github.com/ebotiab/Oniel/pull/723) superó el [CI](https://github.com/ebotiab/Oniel/actions/runs/50733827760) y se fusionó el 21 de diciembre de 2026 a las 06:26:18. A las 06:28:41 se agotó la cuota al escribir en el catálogo de operadores. El verificador devolvió 1. La versión anterior del servidor permaneció activa.
- La [PR #728](https://github.com/ebotiab/Oniel/pull/728) incorporó la [corrección del importador](https://github.com/ebotiab/Oniel/issues/724#issuecomment-7902646530). El [CI](https://github.com/ebotiab/Oniel/actions/runs/50743787615) y el control de producción terminaron correctamente. El verificador de Logfire devolvió 0 para el commit `9b435523d73ef8f95492b87b027e84cdbff1b4de`.

## Prueba de carga

En Cloud se conservaron las 160 relaciones entre líneas y operadores, las nueve zonas y las once fichas de operador o gestor idénticas. Las 301 declaraciones produjeron 6 actualizaciones, por los dos nombres de Adif. La variación de la base de prueba fue de -204.800 bytes. La instantánea y los 9.117 registros de horario coinciden con la versión de Cáceres.

Se compararon tableoid, ctid y xmin de cada fila en una base aislada. El tamaño antes de la carga era de 644.110.003 bytes y después de 643.905.203. Se recuperaron los resultados de 17 ediciones de horarios, 14 de ellas a través de verificaciones anteriores. Se comprobaron también la retirada y el alta de un vínculo, un nombre corregido y la reversión de la carga ante una relación repetida.

La medición depende de las páginas libres de la base de prueba y de su historial. No sirve para medir el almacenamiento de producción.
