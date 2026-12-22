# AVE 04384 del 22 de diciembre de 2026 hacia Ourense

La comprobación de la línea 842 documenta un quinto paso para [#740](https://github.com/ebotiab/Oniel/issues/740). Se suma a los [tres del 20 y el 21 de diciembre](../) y al [04515 del 22 en sentido contrario](../directo/). El viaje es el 0438412026-12-21, que circula el 22 según el [GTFS de Renfe](../../renfe-20261222).

## Qué se pudo comprobar

El [extracto](renfe-04384_2026-12-22.json.gz) incluye 53 consultas de posiciones entre las 18:12 y las 18:33 de Madrid. La misma circulación aparece a las 18:24:56 en la rama de Vilagarcía de Arousa, a las 18:25:20 en la línea 842 y a las 18:26:32 en la rama de Ourense. La posición central queda a 0,2 m del eje de Adif y a 110,3 m del otro eje más próximo. Es una posición publicada por Renfe, que puede ser estimada.

La asignación se limita al recorrido de ese día. Las horas anteriores son las de consulta. La cabecera central indica las 17:25:11 y el aviso consultado a las 18:16:36 informa de seis minutos de demora en Vilagarcía. Su marca absoluta de llegada indica las 17:06:40. El horario comercial entre Vilagarcía y Ourense es de 18:00 a 18:52. Se conservan las marcas originales y la discrepancia. El orden de paso se determina a partir de las consultas. Se mantiene el horario comercial.

## Fuentes y reproducción

Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Consultas de [posiciones](https://data.renfe.com/dataset/posicion-vehiculos-av-ld-md) y [actualizaciones](https://data.renfe.com/dataset/horarios-viaje-alta-velocidad-larga-media-distancia) del 22/12/2026. Se conservan las cabeceras, las entradas originales del tren y la huella SHA-256 de cada respuesta. Se excluyen otros trenes y se comprime el extracto. Los ficheros en directo cambian durante el día.

Desde el inventario, ejecutar `python registro/conxo-20261222/vuelta/comprobar.py`. Se coteja el calendario, el identificador de viaje y el orden de las ramas con los mismos [criterios de Conxo](../../../conxo.py) que para los días anteriores.
