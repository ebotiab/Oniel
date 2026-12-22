# Villallana y Olloniego, 15 a 20 de diciembre de 2026

El [archivo de posiciones](../ramales-20261221) distingue 41 pasos por una vía concreta. En la importación de prueba se han podido cotejar 38, de los que 20 se añaden a los 18 que ya tenía el visor. El [resultado](resultado.json) se refiere al ensayo de [#735](https://github.com/ebotiab/Oniel/issues/735). Los datos pendientes de producción no se suman al resumen nacional.

| Trazado por día | 15 | 16 | 17 | 18 | 19 | 20 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Por el río Lena, de Ujo a Villallana | 3 | 6 | 6 | 6 | 4 | 4 | 29 |
| Por Olloniego, entre Oviedo y Mieres | 1 | 2 | 1 | 2 | 1 | 2 | 9 |

Los 20 pasos adicionales corresponden a 16 circulaciones. Un tren puede pasar por las dos variantes el mismo día. El 19 y el 20, el 37190 vende plazas en el 04190. En esos días se exige que el tren y la oferta regional recorran el mismo tramo junto al río. Se cuenta un único tren. La simulación y las listas por tramo se han probado en la nube en escritorio y móvil.

Quedan sin asignar las posiciones del 04080, el 04140 y el 04170 en Villallana del día 15 por falta de una pareja de paradas en el horario de ese día. Del 04060 del 16 solo se acredita una de las dos secciones de la 132. No se extrapola ninguna circulación a otra fecha. Para las que carecen de observación se mantiene la distinción entre vía estimada y paso acreditado.

## Reproducción del contraste

La tabla [por tren y fecha](../ramales-20261221/asturias.tsv) conserva la clasificación previa al cambio. Incluye la fuente de Renfe Data (CC BY 4.0) a través de Valfiguer, con la atribución, las huellas y los criterios de proyección en el [método](../ramales-20261221/README.md).

Exportar los horarios de una base aislada con la propuesta de #735 mediante [horarios_cargados.sql](../../horarios_cargados.sql). Con el directorio de trabajo en el inventario se puede comprobar el fichero sin acceso a la base.

```bash
set -euo pipefail
p=registro/asturias-20261222
uv run --locked python "$p/comprobar.py" registro/ramales-20261221/asturias.tsv viajes.jsonl | diff -u "$p/resultado.json" -
```

La comparación exige los números, el día, las paradas contiguas, el tramo y el sentido. Rechaza que una misma circulación use a la vez el túnel y la vía del río o las dos vías de El Padrún. La comparación con la API pública se registra aparte después del despliegue.
