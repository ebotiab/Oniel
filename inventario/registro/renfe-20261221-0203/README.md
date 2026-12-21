# Horarios de Renfe del 21 de diciembre, segunda edición

[Renfe Viajeros](https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip) publicó un fichero distinto entre las [00:03](../renfe-20261221) y las 02:03 de Madrid. Se conservan el [original de las 02:03](originales/google_transit_av_ld_md_2026-12-21.zip), su [procedencia y licencia CC BY 4.0](fuente.json) y el [cotejo](medicion.json). La hora corresponde a la consulta.

Al comparar con los siete ficheros de la [descarga del día 20](../renfe-20261220) cambian los dos calendarios, las paradas por viaje y la lista de viajes. La nueva edición contiene 5.301 variantes con 42.601 combinaciones de número y fecha, incluidas las anteriores al corte. A partir del 21 de diciembre **coinciden las 41.690 combinaciones** con la edición del 19 en [producción](https://github.com/ebotiab/Oniel/commit/1fcdd79bbdc9d6d295dc65d284a6c5abb075f51b). Coinciden también las paradas, horas, permisos y la composición de los trenes por bloques. Se han aplicado los calendarios completos y sus excepciones.

El cambio afecta al histórico. Frente al 19 desaparecen 1.383 combinaciones del 18 y 1.035 del 19. El 20 hay 326 bajas, 112 altas y 38 cambios. Se mantienen los datos históricos y las salvedades de la [R16](../tortosa-691), la [R11](../portbou-396) y el [desvío por Vilafranca](https://github.com/ebotiab/Oniel/issues/365). Las retiradas de Navidad se contrastan por separado con los cuadros de Rodalies en [#688](https://github.com/ebotiab/Oniel/issues/688) y [#693](https://github.com/ebotiab/Oniel/issues/693).

## Fechas posteriores al 24 de enero de 2027

En 156 combinaciones la fecha es posterior al periodo común de Renfe. El 04345 de Madrid a A Coruña figura del 25 de enero al 30 de abril y el 34345 de Ourense a A Coruña, en 56 fechas hasta el 29 de abril. El primero incluye 56 fragmentos adicionales hasta Ourense. Se conserva un solo número y fecha cuando hay varios fragmentos. La [lista de posibles ofertas en un mismo tren](../../criterios/plazas-20261219.tsv) identifica la coincidencia entre ambos. Para reunir los billetes se exige además contraste documental.

El 29 de septiembre solo figuran el 02111, el 02137 y el 02187 de Sevilla a Madrid y el 03303 de Madrid a Barcelona. Estos datos parciales no acreditan un horario completo hasta abril o septiembre. Los días sin información quedan fuera de la cobertura verificada.

## Reproducción desde `inventario/`

```bash
set -eo pipefail
d=registro/renfe-20261221-0203
a=originales/google_transit_av_ld_md_2026-12-20.zip
b="$d/originales/google_transit_av_ld_md_2026-12-21.zip"
python - "$a" "$b" <<'PY'
from collections import Counter
from datetime import date
import sys
from zipfile import ZipFile
from horarios import read_trains
from ediciones_renfe import expand
with ZipFile(sys.argv[1]) as a, ZipFile(sys.argv[2]) as b:
    assert len(b.namelist()) == 7 and sorted(a.namelist()) == sorted(b.namelist())
    assert sorted(k for k in b.namelist() if a.read(k) != b.read(k)) == [
        'calendar.txt', 'calendar_dates.txt', 'stop_times.txt', 'trips.txt'
    ]
trenes, _, errores = read_trains("renfe", sys.argv[2])
assert not errores
fin = date(2027, 1, 24)
combinaciones = Counter(n for d, n in expand(trenes) if d > fin)
assert combinaciones == {"04345":96, "34345":56, "02111":1, "02137":1, "02187":1, "03303":1}
for t in trenes:
    dias = sorted(d for d in t.dates if d > fin)
    if dias:
        print(t.number, t.label, t.sequence[0], t.sequence[-1], dias[0], dias[-1], len(dias))
PY
python cotejo_diario_renfe.py "$a" originales/google_transit_av_ld_md_2026-12-19.zip "$b" \
  --desde 2026-12-21 --numero 14123 --numero 38123 --numero 17031 \
  --numero 15918 --numero 18096 --numero 18097 --numero 18135 --numero 18120 \
  --numero 15868 --numero 14016 --numero 00631 --numero 00632 | cmp - "$d/medicion.json"
```
