# Ramales de Asturias el 22 de diciembre de 2026

El [archivo de Renfe Data](https://trenes.valfiguer.com/api/v1/historial/2026-12-22.csv.gz), normalizado por Valfiguer y consultado el 23 de diciembre a la 01:15 de Madrid, permite identificar **ocho pasos de seis trenes** en dirección a León. El [cruce por circulación](cruce.tsv) completa el [del día 21](../ramales-20261222/). Los dos días suman once pasos por la vía del río Lena y cinco por la variante de Olloniego.

| Tren | Por Olloniego, línea 132 | Junto al río Lena, línea 130 |
| --- | ---: | ---: |
| 04060 | 3 | 3 |
| 04080 | Sin acreditar | 9 |
| 04110 | 4 | 4 |
| 04140 | Sin acreditar | 6 |
| 04170 | Sin acreditar | 9 |
| 04190 | Sin acreditar | 6 |

Las cifras cuentan posiciones distintas, 44 en total. El 04060 y el 04110 pasan por ambos ramales. Para la 132 se exigen puntos en orden en sus dos secciones. Una vía sin observaciones suficientes queda pendiente. Se analiza cada sentido y cada día por separado.

El 04190 difunde dos identificadores para una misma posición. Los dos registros cuentan una vez y el billete regional 37190 tampoco implica otro tren. La posición puede estar ajustada a la vía. No se calcula la hora de paso a partir de las coordenadas.

## Fuentes y comprobaciones

[Renfe Data](https://data.renfe.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). El [manifiesto](fuentes.json) identifica la descarga, el extracto y su atribución. La consulta del 23 también comprobó las huellas SHA-256 de los once archivos originales del 12 al 22. Los enlaces de descarga llevan guiones entre el año, el mes y el día. Los nombres de trabajo conservan las fechas sin guiones.

La [edición del día 22](../renfe-20261222/) y la [del 19](../../originales/google_transit_av_ld_md_2026-12-19.zip) coinciden en paradas, horas y permisos de las seis circulaciones y la oferta regional. Cambian los identificadores. Se comprueba que las posiciones se refieren a los de la edición del 22 y se conservan los anteriores para el cotejo. El [resultado espacial](contraste.json) conserva los casos de Moreda y Las Maravillas por separado. El inventario no añade kilómetros por atribuir un tren a una variante que ya está dibujada.

La integración de los pasos de los dos días en la aplicación se sigue en [#763](https://github.com/ebotiab/Oniel/issues/763). El ensayo local utiliza el horario del 19 para el 21 y el del 22 para el 22. Las 98 filas de los pasos identificados en Asturias representan 83 posiciones distintas.

## Reproducción desde el directorio del inventario

```bash
export PYTHONPATH="$PWD/registro/ramales-20261222:$PWD/registro/ramales-20261221:$PWD"
p=registro/ramales-20261223
uv run --locked python "$p/pruebas.py"
```

Para regenerar el recorte, guardar la descarga indicada en el manifiesto como `20261222.csv.gz` en la carpeta de originales y señalar un directorio de salida vacío. Comparar el CSV descomprimido para que la versión de gzip no altere la comprobación.

```bash
destino=$(mktemp -d)
uv run --locked python "$p/contrastar.py" "$originales" "$destino" 2026-12-22 2026-12-23 20261222 --pasos 8
for f in fuentes.json contraste.json cruce.tsv
do
    cmp "$p/$f" "$destino/$f"
done
v=posiciones_2026-12-22.csv.gz
cmp <(gzip -cd "$p/$v") <(gzip -cd "$destino/$v")
```
