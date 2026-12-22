# Horas del Regional Raiano en Elvas y Badajoz

El 22 de diciembre de 2026 a las 12:30 y a las 13:30 de Madrid, el [GTFS de CP](https://publico.cp.pt/gtfs/gtfs.zip) ya no incluía la hora de paso del 481 y el 482 por Elvas - Fronteira. El [cuadro de la Linha do Leste](https://www.cp.pt/info/documents/d/cp/comboios-regionais-linha-leste-badajoz) consultado a las 12:58 no ha cambiado. Sigue publicando las horas de Badajoz.

| Comprobación | Resultado |
| --- | --- |
| Trenes con servicio entre el 13/12/2026 y el 11/12/2027 | 481 y 482 con 363 días cada uno, 485 y 486 con 364 |
| Días, horarios y permisos en Elvas y Entroncamento | Coinciden en los 1.454 casos de ambas ediciones |
| Horas de paso que dejan de constar a partir del 22 | 708, repartidas en 354 por sentido |
| 25 de diciembre | Solo constan el 485 y el 486 en el calendario. Falta confirmar los otros dos |

En el [contraste anterior](../cp-20261221) el horario distingue la frontera del 481 y el 482. Esos pasos se mantienen del 19 al 21. Desde el 22 se ha probado la estimación entre las dos estaciones, con el aviso de horario parcial de Navidad. El punto de frontera no tiene subida ni bajada. La prueba local en escritorio y móvil no certifica el despliegue. El seguimiento está en [#738](https://github.com/ebotiab/Oniel/issues/738).

## Cómo comprobar los dos cortes

Se necesitan los originales del 21 a las 05:03 y del 22 a las 12:30, el cuadro de CP y `pdftotext`. El [catálogo portugués](https://nap-portugal.imt-ip.pt/nap/multimodalsupplydetail/176) indica «Sem licença - Sem contrato». Se conservan las huellas y los [hechos del cotejo](hechos.tsv), sin distribuir los ficheros originales. La columna de paso de frontera recoge lo que indicaba el primer corte.

```bash
set -euo pipefail
export PYTHONPATH=$PWD
p=registro/cp-20261222
uv run --locked python "$p/comprobar.py" cp-comprobar-210503.zip cp-comprobar-221230.zip cp-cuadro-221258.pdf | diff -u "$p/resultado.json" -
```
