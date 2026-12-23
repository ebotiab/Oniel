# Regionales por Castelldefels el 22 de diciembre de 2026

El [aviso de Rodalies de Catalunya](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_05_Castelldefels/PAT_296-26-CASTELLDEFELS_CARTELL-REG.pdf) desvía o sustituye por carretera los servicios afectados del 15 al 21. El día 22 hay evidencia de circulación ferroviaria por la costa en los dos sentidos. En [#348](https://github.com/ebotiab/Oniel/issues/348) se propone registrar el 22 como primer día fuera de la interrupción `regionales-castelldefels-2026-12-15` de `tarragona-barcelona`.

| Recorrido y sentido | Números con posiciones a ambos lados de Castelldefels |
| --- | --- |
| Reus a Barcelona Estació de França | 15012 y 15022 |
| Zaragoza Delicias a Barcelona Estació de França | 17050 y 17056 |
| València Nord a Barcelona Estació de França | 18096 |
| Barcelona Estació de França a Reus | 15021 |

Del 15011 a Reus se observan puntos entre Castelldefels y Sant Vicenç de Calders. Se deja fuera del recuento de pasos por ambos lados. Esta muestra sirve para fechar la reanudación. Los desvíos del 15 al 21 siguen bajo estudio en [#365](https://github.com/ebotiab/Oniel/issues/365).

## Cómo comprobarlo

Las [38 observaciones](renfe.json) proceden del [flujo de posiciones](https://gtfsrt.renfe.com/vehicle_positions_LD.json) de [Renfe Viajeros](https://data.renfe.com/dataset/posicion-vehiculos-av-ld-md), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Se han extraído el identificador de viaje, la posición y la hora de cabecera de los mensajes originales y se añade la fecha de consulta en Madrid con la huella SHA-256 de cada respuesta. La consulta del último punto del 18096 fue el 23 pasadas las doce de la noche. Tanto la cabecera como el viaje corresponden al 22. Las cabeceras preceden a la consulta entre 3.601 y 3.616 segundos. Solo se contrastan la fecha de servicio y el orden de las posiciones.

Cada identificador debe figurar como Regional en el [horario de Renfe del día 22](../renfe-20261222), con sus excepciones de calendario. Se comprueba cada muestra contra toda la [tramificación común V68](../../fuentes.json) de octubre de 2026, © Administrador de infraestructuras ferroviarias. La adscripción a un núcleo de cercanías del tramo compartido no determina la categoría del servicio.

Se conservan 25 posiciones a menos de un metro del eje y se apartan 13 con más de un tramo a 25 metros o menos. La prueba del paso exige una muestra inequívoca en Sitges a Castelldefels (`022000510`) y otra en Castelldefels a El Prat (`022000520`), en el orden que corresponde al sentido. Se comprueba el identificador de las tres dependencias. El ajuste a la geometría sirve para identificar el itinerario, sin atribuir precisión métrica al dato de origen.

Desde la raíz del inventario se puede reproducir el [resultado](resultado.json) sin consultar el servicio en tiempo real.

```bash
set -euo pipefail
p=registro/castelldefels-348
uv run --locked python "$p/comprobar.py" | diff -u "$p/resultado.json" -
```
