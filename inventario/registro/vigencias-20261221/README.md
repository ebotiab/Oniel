# Vigencia de los recorridos al 21 de diciembre de 2026

La revisión de [1fcdd79](../1fcdd79/servicios.json) acreditó 7.521 variantes de **719 patrones** de la [revisión 120](../revision-120/servicios.tsv). La última fecha se compara ahora con el día de consulta en Madrid. El corte inicial del 16 de diciembre continúa delimitando el inventario geográfico para poder comparar las entregas. Un servicio que terminó durante la ejecución queda en el histórico de la aplicación.

Cinco patrones de alta velocidad entre Madrid y Málaga o Sevilla terminaron el 16 de diciembre. Se refieren a los días 15 y 16 y a once números de tren. No se descuentan otros horarios de esas rutas que siguen vigentes. El [resultado](resultado.json) identifica los patrones y sus últimas fechas.

Se apartan también seis patrones de Media Distancia de la R16. El [cuadro de Navidad](https://github.com/ebotiab/Oniel/issues/688) contradice dos circulaciones de las fuentes de horarios. Otras cuatro secuencias tienen [discrepancias pendientes](https://github.com/ebotiab/Oniel/issues/691). En [aplazamientos.tsv](aplazamientos.tsv) se indica una referencia de tren por patrón. La exclusión afecta al patrón completo. Cada cambio del cuadro requiere volver a contrastar los números, las fechas y las paradas.

Quedan **708 patrones con horario vigente comprobado**, de los que 247 corresponden a alta velocidad, 501 a Media Distancia y 40 a ambas. De los 774 patrones del periodo con geografía verificada, 66 no entran en la cifra de horarios. Siete terminaron el 16 de diciembre, incluidos los dos refuerzos Avant de Ciudad Real que ya estaban pendientes. Los otros 59 requieren comprobaciones del horario, el itinerario o las incidencias. Los 39 con trazado completo que habían terminado antes del 16 ya estaban separados.

## Repetición

Desde `inventario/` se puede recalcular con los documentos publicados. Hace falta la misma versión para los tres ficheros de entrada. La lista de discrepancias se revisa con cada edición y el día de Madrid debe actualizarse al consultar el estado actual. El último día de servicio está incluido. Esta comprobación de las fechas complementa el control de integridad, el contraste de cada día y la verificación de la API. Una oferta futura dentro del calendario vigente no implica que circule hoy.

```sh
p=registro/vigencias-20261221
python3 "$p/ejemplos.py"
python3 "$p/vigentes.py" --dia 2026-12-21 --revision registro/revision-120 \
  --entrega registro/1fcdd79 --aplazar "$p/aplazamientos.tsv" | cmp - "$p/resultado.json"
```
