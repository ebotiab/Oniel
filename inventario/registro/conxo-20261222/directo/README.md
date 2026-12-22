# AVE 04515 del 22 de diciembre de 2026 hacia Vigo

La comprobación de la línea 842 documenta un cuarto paso para [#740](https://github.com/ebotiab/Oniel/issues/740). Se suma a los [tres del 20 y el 21 de diciembre](../). El viaje es el 0451512026-12-21, que circula el 22 según el [GTFS de Renfe](../../renfe-20261222).

## Qué se pudo comprobar

El [extracto](renfe-04515_2026-12-22.json.gz) incluye cuarenta consultas de posiciones entre las 14:48 y las 15:04 de Madrid. La misma circulación aparece a las 14:54:55 en la rama de Ourense, a las 14:56:31 en la línea 842 y a las 14:56:55 en la rama de Vilagarcía de Arousa. El punto central queda a 0,1 m del eje de Adif y a 97,4 m de la sección alternativa más próxima. Es una posición publicada por Renfe, que puede ser estimada.

**La asignación es de itinerario y fecha.** Las horas anteriores son las de consulta. La cabecera de la posición central indica las 13:56:26. El horario comercial figura de 13:42 a 14:39 entre Ourense y Vilagarcía. En la actualización del mismo tren a las 15:05, Renfe informa de 2.340 segundos de demora para Vilagarcía. El campo absoluto de llegada indica las 13:21:30, incompatible con esa demora. Se conservan los dos valores. La hora conflictiva no interviene en la selección del paso. No se corrige el reloj del operador ni se convierte el retraso en un horario nuevo.

## Fuentes y reproducción

Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Consultas de [posiciones](https://data.renfe.com/dataset/posicion-vehiculos-av-ld-md) y [actualizaciones](https://data.renfe.com/dataset/horarios-viaje-alta-velocidad-larga-media-distancia) del 22/12/2026. Se conservan las cabeceras, las entradas originales del tren y la huella SHA-256 de cada respuesta. Se excluyen otros trenes y se comprime el extracto. Los ficheros en directo cambian durante el día.

Desde el inventario, ejecutar `python registro/conxo-20261222/directo/comprobar.py`. Se coteja el calendario, el identificador de viaje y el orden de las ramas con los mismos [criterios de Conxo](../../../conxo.py) que para los días anteriores.
