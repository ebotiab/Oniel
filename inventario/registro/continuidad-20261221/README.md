# Continuidad de las circulaciones de Oniel

El 21 de diciembre de 2026 se reconstruyó la carga de la [versión 1fcdd79](https://github.com/ebotiab/Oniel/commit/1fcdd79bbdc9d6d295dc65d284a6c5abb075f51b), la última con [comprobación conjunta del visor y la API](../1fcdd79/servicios.json). El ensayo usa las 141 fichas de líneas, ramales y enlaces, el resumen de cobertura de esa revisión y los 9.114 registros de la exportación local. Incluye el histórico al que se puede acceder en el visor y el resto de trenes que ya recoge Oniel. La fecha del ensayo es independiente de las fechas de circulación.

De las **83.938 combinaciones de operador, número y fecha**, 83.387 permiten ordenar todos los pasos en un único camino dirigido, incluidas las inversiones de marcha. Las **551 restantes** tienen extremos incompatibles con un recorrido continuo. Los identificadores y los saldos se conservan en [pendientes.tsv](pendientes.tsv). Un saldo positivo indica una salida más que entradas. En un camino abierto y continuo solo pueden quedar el origen con +1 y el destino con −1. La clasificación por incidencia se hace después de detectar la discontinuidad.

| Zona | Número y día pendientes | Seguimiento |
|---|---:|---|
| Plasencia de Jalón y Cabañas de Ebro | 381 | [Grisén](https://github.com/ebotiab/Oniel/issues/310) |
| Majarabique y San Jerónimo | 39 | [Acceso de Huelva](https://github.com/ebotiab/Oniel/issues/311) |
| Conxo y Río Sar | 61 | [Acceso a Santiago](https://github.com/ebotiab/Oniel/issues/660) |
| Granja de las Encinas y Montijo | 26 | [Regional 17031](https://github.com/ebotiab/Oniel/issues/607) |
| Barcelona Sants y L’Hospitalet | 44 | [Desvíos del sur de Barcelona](https://github.com/ebotiab/Oniel/issues/365) |

En los caminos que sí se pueden ordenar se comprueban 1.293 transiciones entre tramos distintos. Hay pasos en los dos sentidos en 1.275. Las otras 18 requieren examinar el servicio y el calendario antes de interpretar el sentido ausente. Se han separado 4.157 inversiones por la misma sección. Cada par se contabiliza por nodo y dos tramos titulares, con la orientación de sus identificadores. En [transiciones.tsv](transiciones.tsv), las dos columnas finales cuentan pasos de A a B y de B a A, respectivamente. Los recuentos se refieren a servicios de la carga. Distintos billetes pueden dar acceso al mismo tren físico.

Las geometrías coinciden exactamente en 1.215 de las transiciones. En las otras 78, repartidas entre 73 nodos, los extremos tienen coordenadas diferentes. Se mide la separación en metros en ETRS89 / UTM 30N antes de redondear a tres decimales. Puede corresponder a andenes diferentes, ejes de vías paralelas o un empalme que hay que corregir. La medida por sí sola no determina la causa. Para rectificar un trazado hacen falta referencias de la vía y del servicio. Se conservan las coordenadas distintas entre plataformas cuando corresponda.

El análisis solo empareja tramos consecutivos del mismo servicio en el mismo día. Deduce su orden a partir del sentido y de los extremos. Cuando hay varias salidas en un punto, descarta las que dejan aristas pendientes sin conexión. Si queda más de una posibilidad se señala la ambigüedad. No se presupone el orden de las filas ni se crean trazos entre coordenadas cercanas. Los viajes que no tienen un camino único se apartan del recuento de transiciones. La lectura de las ediciones y de los días sin paso por un enlace usa las mismas reglas que [el contraste de horarios](../../contraste_horario.py).

El [resultado](resultado.json) es un diagnóstico de la carga. El inventario de servicios esperados se calcula por separado. Estas cifras no miden el porcentaje nacional, no añaden kilómetros y no acreditan por sí solas la vigencia de un horario.

## Contraste con la carga de Asturias

En el ensayo de la [revisión 2d372ca](https://github.com/ebotiab/Oniel/commit/2d372ca16c174258329e904814803925f6046598) coinciden el resumen y las 551 combinaciones pendientes. Cambian ocho filas de las transiciones en cuatro nodos. A ambos lados de Villallana los pasos por la vía del río suben de 9 a 14 y los de la alternativa se reducen en cinco. A ambos lados de El Padrún pasan de 2 a 4 por Olloniego y se reducen en dos por la otra vía. Son dos extremos por itinerario. Hasta comprobar la API, estos cambios quedan como resultado local.

## Repetición

Desde `inventario/`, con la aplicación de la revisión indicada en otra carpeta, cargar sus datos en una base desechable y preparar `salida/viajes.jsonl` con [horarios_cargados.sql](../../horarios_cargados.sql) según la [guía del inventario](../../README.md#comprobación-de-servicios-y-pasos). Definir `ONIEL` con la ruta de esa copia de la aplicación. Para cotejar otras entregas, cambiar juntos la instantánea y la carga.

```sh
p=registro/continuidad-20261221
d=salida/continuidad-20261221
mkdir -p "$d"
PYTHONPATH=. uv run --locked python "$p/ejemplos.py"
PYTHONPATH=. uv run --locked python "$p/auditar.py" \
  --datos "$ONIEL/frontend/public/data" --viajes salida/viajes.jsonl \
  --salida "$d" > "$d/resultado.json"
for f in resultado.json pendientes.tsv transiciones.tsv
do
  cmp "$p/$f" "$d/$f"
done
```
