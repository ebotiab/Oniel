# Circulación por Haro en los dos últimos cortes de la línea 700

Consulta del 21 de diciembre de 2026 en horario peninsular. El contraste se preparó para [#729](https://github.com/ebotiab/Oniel/issues/729). Las dos correcciones de Haro siguen pendientes de publicación en el visor.

| Fecha | 00437 hacia Logroño | 00438 hacia Miranda | Alcance de la comprobación |
| --- | --- | --- | --- |
| 21 y 22 de noviembre | Autobús | Autobús | Primer fin de semana revisado |
| 23 de noviembre | Tren | Tren | Paso comprobado por los tres tramos |
| 28 de noviembre | Sin confirmar aquí | Tren | Fuera del calendario de cortes actualizado |
| 29 de noviembre | Tren | Sin confirmar aquí | Fuera del calendario de cortes actualizado |
| 12 y 13 de diciembre | Autobús | Autobús | Segundo fin de semana revisado |
| 14 de diciembre | Tren | Tren | Paso comprobado por los tres tramos |

El [aviso de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/avisos/2025/noviembre/autobuses-logronyo-miranda-de-ebro), leído a las 07:44, y la copia indexada de [Adif](https://www.adif.es/w/obras-miranda-de-ebro-logrono?redirect=%2Fviajeros%2Favisos), consultada a las 07:45, sitúan los dos últimos cortes los días 21 y 22 de noviembre y 12 y 13 de diciembre. La consulta directa a Adif devolvió un 403. La [nota inicial de Renfe](https://grupo.renfe.com/es/es/sala-de-prensa/noticias/2025/11/renfe-programa-300-autobuses-por-obras-entre-logrono-miranda-de-ebro), leída a las 07:50, también incluía el 28 y 29 de noviembre.

Se comprueban 36 puntos de los trenes 00437 y 00438, dos por tren, fecha y sección observada, a menos de dos metros del eje V68. Las secciones son 017000080, 017000090 y 017000100. Las medidas confirman la circulación en esos días. Los periodos de sustitución proceden de los avisos. Una ausencia de posiciones no demuestra un corte. Las muestras tampoco fijan la hora de reapertura ni el fin de las obras.

Desde `inventario/` se puede reproducir la medición sin consultar el visor.

```sh
PYTHONPATH=. uv run --locked python -B registro/haro-729/ejemplos.py
PYTHONPATH=. uv run --locked python -B registro/haro-729/comprobar.py | diff -u registro/haro-729/medicion.json -
```

El [segundo trabajo](https://github.com/ebotiab/Oniel/issues/730) contrasta las fechas de los dos cortes con las ediciones de noviembre. En el [histórico del visor](https://oniel-api-5e63.onrender.com/api/segments/logrono-miranda:logrono:haro/services?date=2026-11-21) se han localizado cinco ofertas de tren por día en la sección de Haro los días 21 y 22 de noviembre y 12 de diciembre. El día 13 de diciembre falta en la edición de referencia para esos trenes. Las ediciones anteriores no sustituyen esa carencia.

Fuente: Renfe Data (data.renfe.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Datos normalizados por [trenes.valfiguer.com](https://trenes.valfiguer.com/datos) (Valfiguer). Se conservan las filas seleccionadas, sus fechas y las huellas de las descargas en [fuentes.json](fuentes.json).
