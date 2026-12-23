# La vía que toman los trenes donde el horario no la dice

Varios trenes tienen dos vías posibles entre las mismas paradas. Desde el 23 de diciembre de 2026 se puede consultar el [archivo diario de posiciones](https://trenes.valfiguer.com/datos), con los datos de Renfe del 31 de octubre al 22 de diciembre. Son 53 días. La asignación está en [vias_habituales.py](../../vias_habituales.py), en [vilafranca.py](../../vilafranca.py) y en las reglas de [itinerarios.tsv](../../criterios/itinerarios.tsv).

Fuente: Renfe Data (data.renfe.com), CC BY 4.0. Datos normalizados por trenes.valfiguer.com (Valfiguer). Los recortes de Asturias, Montijo y Conxo y la huella de los 53 ficheros se conservan en `backend/data/raw/renfe` de la rama principal.

## Cómo se leen las posiciones

- La fecha que acompaña al número en el identificador del viaje es la del inicio de la variante del horario. Los pasos se agrupan por la fecha de la posición.
- Unas coordenadas que se repiten cinco días o más son puntos calculados. No acreditan ninguna vía.
- Solo decide una posición situada en la parte en que las dos vías se separan.
- Es el uso habitual. Un tren puede tomar la otra vía un día concreto.

## Resultado

| Lugar | Trenes | Pasos situados | Vía asignada |
|---|---|---:|---|
| El Padrún, hacia León | Larga distancia y 37190 | 112 de 118 | 132, por Olloniego |
| Villallana, hacia León | Los mismos | 277 de 282 | 130, junto al río |
| Villallana, hacia Oviedo | Larga distancia, 37071, 37121 y 37321 | 227 de 231 | 130, vía I por el túnel |
| Conxo | 04384 y 04515 | 69 de 69 | 842, sin entrar en Santiago |
| Montijo | 17031 | 18 de 18 días | 026, la línea nueva |
| L’Hospitalet – Sants | R15 y R16 desviadas por Vilafranca | 27 de 27 | 276 |
| Majarabique | 02384 y 02285 | Ninguno | 454, por el tiempo de viaje |

**El túnel de Villallana** no deja posiciones propias. Los trenes desaparecen antes de la boca y reaparecen al otro lado. Los que van junto al río se ven a lo largo de todo el tramo.

**La 454** tampoco las tiene. El 02384 tarda 114 minutos de Córdoba a La Palma del Condado y los trenes que paran en Santa Justa, 134. A la vuelta, el 02285 tarda 106 y los demás, 122. La diferencia excluye la entrada en Sevilla e invertir la marcha. Se ha comprobado en las nueve ediciones del horario que incluyen estos trenes.

**L’Hospitalet – Sants** tiene 56 salidas desviadas. En 27 consta el paso con fecha. Las otras 29 siguen ese mismo uso y la tabla `por-fecha` las distingue con la marca `27-de-27-observados`.

## Lo que sigue sin acreditar

Los regionales 12100, 12101 y 12102 no dejan posiciones válidas en Villallana. Hacia León, el 12100 y el 12102 pasan El Padrún por la 130, con posiciones válidas en 31 días. El inventario mantiene para ellos la vía que indica la tramificación de Adif y el contraste del horario los presenta con la vía por confirmar.

## Villena – Alicante, 14123 y 38123

El fichero de Renfe tuvo dos horas para estos trenes el 15 y el 19 de diciembre ([#626](https://github.com/ebotiab/Oniel/issues/626)). En 51 días con posiciones hay tres patrones, que no se mezclan.

| Días | Salida de Villena | Última parada antes de Alicante |
|---|---|---|
| Laborables | 08:22 | Universidad de Alicante |
| Sábados y festivos | 08:22 | Sant Vicent del Raspeig |
| Domingos | 07:59 | Sant Vicent del Raspeig |

El 15 de diciembre salió a las 08:23 por Universidad. El 19 salió a las 08:23. La salida de las 07:59 que se añadió después para esos días no circuló. El 38123 es un billete del mismo tren. La edición del 23 de diciembre da una sola oferta por día.
