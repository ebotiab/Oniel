# Regional Raiano de CP entre Badajoz y Elvas

El 21 de diciembre de 2026 a las 05:03 de Madrid, el [GTFS de CP](https://publico.cp.pt/gtfs/gtfs.zip) había cambiado respecto a la consulta de las 04:03. Cambiaron cinco tablas del conjunto portugués. El [cuadro de la Linha do Leste](https://www.cp.pt/info/documents/d/cp/comboios-regionais-linha-leste-badajoz), consultado a las 05:15, conserva la misma huella.

Las seis tablas que se extraen para Oniel coinciden byte a byte con la selección del 19 de diciembre publicada en [el visor](https://oniel.vercel.app/linea/badajoz-elvas). El control comprueba los números, las dos direcciones, las paradas, los permisos, los calendarios completos y los cambios de hora con la [referencia independiente](../../criterios/raiano.tsv). Hay 1.454 circulaciones del 13 de diciembre de 2026 al 11 de diciembre de 2027, de las que 1.422 corresponden al 21 de diciembre o fechas posteriores. La app conserva el histórico anterior al relevo de la fuente.

El [resultado](resultado.json) recoge las 14 fechas de control de la API de producción entre las 05:16:22 y las 05:16:59. El 25 de diciembre faltan los trenes 481 y 482 en el calendario del GTFS. Se indica cobertura parcial sin confirmar una supresión. Los trenes 485 y 486 mantienen el paso estimado en la frontera. Tanto antes del primer día como después del último se indica horario no disponible. El paso de los trenes 481 y 482 desde el 19 de diciembre es publicado cuando figuran en el calendario.

## Reproducción

Se necesitan Python, las dependencias del inventario y `pdftotext`. Las condiciones del [catálogo portugués](https://nap-portugal.imt-ip.pt/nap/multimodalsupplydetail/176) y las de la [fuente](../../fuentes.json) se aplican a los originales. Solo se guardan las huellas y los datos de contraste. Desde `inventario/`, con las descargas indicadas en `GTFS` y `CUADRO`, se puede repetir la comparación. Si cambia un fichero o la edición publicada, se deberá fechar otra comprobación.

```bash
set -euo pipefail
p=registro/cp-20261221
d=$(mktemp -d)
export PYTHONPATH=$PWD
uv run --locked python "$p/ejemplos.py"
curl -fsS https://oniel.vercel.app/data/coverage.json -o "$d/coverage.json"
dias=$(uv run --locked python -c "import sys; sys.path.insert(0,'$p'); from comprobar import DIAS; print(' '.join(DIAS))")
for dia in $dias
do
  curl -fsS --retry 2 -o "$d/$dia.json" \
    "https://oniel-api-5e63.onrender.com/api/segments/badajoz-elvas:badajoz:frontera-badajoz-elvas/services?date=$dia"
done
uv run --locked python "$p/comprobar.py" "$GTFS" "$CUADRO" "$d" | cmp - "$p/resultado.json"
```
