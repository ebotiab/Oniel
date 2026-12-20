# Horario de Renfe del 21 de diciembre de 2026

A las 00:03 de Madrid se descargó el [GTFS de Renfe Viajeros](https://ssl.renfe.com/gtransit/Fichero_AV_LD/google_transit.zip). La [ficha de descarga](fuente.json) identifica la edición, su licencia CC BY 4.0 y el [original](originales/google_transit_av_ld_md_2026-12-21.zip).

## Resultado

Los siete ficheros internos son idénticos a los de la [descarga del día 20](../renfe-20261220), aunque la huella de los ZIP cambia. La [medición](medicion.json) compara también con la edición del 19 que se usa en [producción](https://github.com/ebotiab/Oniel/commit/b1c9276e513528af0fd1056e8d8b7429aa47eabf). Desde el 21 de diciembre coinciden los **41.690 pares de número y fecha**, las paradas, las horas, los permisos y la composición de los bloques. Se han contrastado los calendarios completos y sus excepciones, incluidos los fines de semana. Una fecha aislada posterior al 24 de enero en el fichero de Renfe no amplía el periodo común de cobertura del visor.

Frente al publicado, el nuevo fichero omite 1.381 pares del día 18 y presenta 72 bajas, 213 altas y 45 cambios del 19. Se conserva el histórico en [#635](https://github.com/ebotiab/Oniel/issues/635). La descarga tampoco resuelve estas dudas.

- La oferta del 17031 abarca 22 días pendientes de confirmar en parte de su recorrido [#607](https://github.com/ebotiab/Oniel/issues/607).
- El 14123 y el 38123 mantienen 35 días cada uno. Su coincidencia de horario no basta para decidir si comparten tren [#626](https://github.com/ebotiab/Oniel/issues/626).
- El 18135 y el 18120 siguen en el fichero en las dos fechas que el [aviso de Navidad de Rodalies](https://rodalies.gencat.cat/ca/detalls/article/12_17_Reduccio_Nadal) suprime en la R16 [#688](https://github.com/ebotiab/Oniel/issues/688). Se conservan por separado las discrepancias del resto de la R16 en [#691](https://github.com/ebotiab/Oniel/issues/691) y las de la R11 en [#693](https://github.com/ebotiab/Oniel/issues/693).

## Reproducción desde inventario

El primer fichero es el control del día 20, el segundo es el publicado y el tercero es el nuevo. La comparación usa el día de salida de cada tren.

```bash
set -eo pipefail
d=registro/renfe-20261221
a=originales/google_transit_av_ld_md_2026-12-20.zip
b="$d/originales/google_transit_av_ld_md_2026-12-21.zip"
python - "$a" "$b" <<'PY'
import sys
from zipfile import ZipFile

with ZipFile(sys.argv[1]) as a, ZipFile(sys.argv[2]) as b:
    assert len(b.namelist()) == 7 and sorted(a.namelist()) == sorted(b.namelist())
    assert all(a.read(k) == b.read(k) for k in b.namelist())
PY
python cotejo_diario_renfe.py "$a" originales/google_transit_av_ld_md_2026-12-19.zip "$b" \
  --desde 2026-12-21 --numero 14123 --numero 38123 --numero 17031 \
  --numero 15918 --numero 18096 --numero 18097 --numero 18135 --numero 18120 \
  --numero 15868 --numero 14016 --numero 00631 --numero 00632 | cmp - "$d/medicion.json"
```
