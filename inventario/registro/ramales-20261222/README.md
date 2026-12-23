# Ramales de Asturias el 21 de diciembre

El [cruce por circulación](cruce.tsv) permite acreditar **ocho pasos de cinco trenes** en dirección a León. Se han contrastado 39 posiciones distintas. El número de trenes es menor que el de pasos porque tres utilizan las dos variantes.

| Tren | Por Olloniego, línea 132 | Junto al río Lena, línea 130 |
|---|---:|---:|
| 04080 | 2 | 5 |
| 04110 | Sin acreditar | 5 |
| 04140 | 4 | 6 |
| 04170 | 4 | 4 |
| 04190 | Sin acreditar | 9 |

Cada cifra cuenta posiciones con hora y coordenadas propias en el tramo indicado. Las posiciones pueden estar ajustadas a la línea. No se asigna el viaje de vuelta ni un día distinto por analogía. El billete de Proximidad 37190 comparte con el 04190 el recorrido por el río.

## Identificadores y fechas

Los identificadores emitidos por Renfe coinciden con la [segunda edición del día 21](../renfe-20261221-0203/). En los viajes correspondientes a esa fecha Oniel usa la [edición del 19](../../originales/google_transit_av_ld_md_2026-12-19.zip). Para los cinco trenes y el billete regional se comparan las excepciones del lunes 21, las paradas en orden, las horas de llegada y salida y los permisos para subir y bajar. Las dos ediciones coinciden en esas condiciones y cambian de identificador. Se conservan ambas columnas. En el 04190 el segundo identificador repite las paradas desde León. Los dos registros que emite Renfe para la misma posición cuentan una sola vez.

## Fuentes y reproducción

[Renfe Data](https://data.renfe.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Archivo del día 21](https://trenes.valfiguer.com/api/v1/historial/2026-12-21.csv.gz) normalizado por Valfiguer y consultado el 22 de diciembre de 2026. El [manifiesto](fuentes.json) contiene las ventanas espaciales, los recuentos y las huellas SHA-256. El [extracto](posiciones_2026-12-21.csv.gz) y el [contraste geográfico](contraste.json) emplean el método del [periodo anterior](../ramales-20261221/). También hay cuatro circulaciones por la curva de la 414 en Moreda. La muestra no permite excluir otras alternativas en el conjunto del periodo.

Desde `inventario`, con las dependencias del proyecto instaladas, se puede comprobar el cruce sin descargar otra vez el archivo diario.

```bash
export PYTHONPATH="$PWD/registro/ramales-20261221:$PWD"
p=registro/ramales-20261222
destino=$(mktemp -d)
uv run --locked python "$p/pruebas.py" "$PWD"
uv run --locked python "$p/cruce.py" "$PWD" "$destino/cruce.tsv"
cmp "$p/cruce.tsv" "$destino/cruce.tsv"
```

Para repetir la selección desde el archivo diario, se guarda la descarga como `20261221.csv.gz` en la carpeta de trabajo, se contrasta su huella y se llama a `extraer.capturar` con `DIAS[:] = ["20261221"]`. La huella del CSV se calcula tras descomprimirlo. Los datos del día 22 se contrastan por separado.
