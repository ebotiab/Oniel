# Regionales de Portbou a la frontera

Actualización del [contraste de la R11](https://github.com/ebotiab/Oniel/issues/396). Consulta del 20 de diciembre de 2026 a las 21:03 de Madrid. En las [192 idas y sus regresos](fechas.tsv) se compara el horario nacional desde ese día hasta el 24 de enero de 2027 con el regional hasta el 16 de enero. El inventario geográfico español termina en la frontera.

| Resultado en Portbou y Cerbère | Idas |
| --- | ---: |
| Mismas horas de llegada y salida en Portbou y misma llegada a Cerbère | 87 |
| El 15904 sale de Portbou a las 9:59 en Media Distancia y a las 10:00 en la R11 | 17 |
| El 15916 llega a Portbou a las 15:52 en Media Distancia y a las 15:51 en la R11 | 17 |
| El 15918 llega a Cerbère a las 18:04 en Media Distancia y a las 17:56 en la R11 | 25 |
| El 15918 llega a Cerbère en Media Distancia y termina en Portbou en la R11 | 3 |
| Fuera del periodo que publica el fichero regional | 43 |

Las tres diferencias de terminal son el **13, 14 y 16 de enero**. La última se añade a las dos identificadas el 16 de diciembre. Hay 146 regresos comparables. Los 146 coinciden por día, paradas y horas. El calendario nacional publica además los regresos de las tres fechas en discusión y los de la última semana. La ausencia de una segunda fuente para ellos no acredita una supresión.

## Cuadros de viajeros

El [aviso de Navidad](https://rodalies.gencat.cat/ca/detalls/article/12_17_Reduccio_Nadal) se aplica del 22 de diciembre al 6 de enero. Las páginas 1 y 2 del [cuadro de la Generalitat](https://rodalies.gencat.cat/web/.content/01_Actualitat/2026/12_17_Reduccio_Nadal/R11_2026-A3-a-partir-22-12-26-NADAL.pdf) permiten cotejar nueve días laborables del 15904, nueve del 15916 y 16 del 15918. Los 34 pares de horas de Portbou y Cerbère coinciden con la salida en el horario regional. El cuadro indica las 10:00 para el 15904. En el 15916 coinciden las 15:52 de salida, pero eso no aclara el minuto de llegada. Los horarios de Cerbère en las páginas 3 y 4 figuran también como salida en sentido contrario. El horario regional reúne la ida y el regreso. Para un tren que da la vuelta, la última hora del cuadro no basta para decidir a qué hora entró en la estación.

La [ficha 23 de SNCF y liO](https://ter-fiches-horaires.sncf.fr/publish/WEB%20FH23%20PORT-BOU%20-%20NARBONNE%20SEMAINE%20%26%20WE.pdf#page=3), versión de diciembre de 2026 aplicable del 13 de diciembre al 2 de julio, anuncia enlace desde Barcelona a las 15:16 por Portbou a las 17:52 y Cerbère a las 18:04, tanto en laborables como en festivos. El propio cuadro indica que los horarios son orientativos. No resuelve las excepciones de enero ni distingue la llegada de la hora de vuelta.

La oferta nacional se conserva. Los dos patrones de ida en conflicto quedan fuera del total de horarios verificados. Se volverán a contrastar tras la siguiente edición o un aviso fechado que aclare el servicio de frontera.

## Reproducción

Los originales fechados de [Media Distancia](../../originales/google_transit_av_ld_md_2026-12-20.zip) y del [recorte de regionales](../../originales/rodalies_2026-12-18.zip) se conservan según [fuentes.json](../../fuentes.json). Las tablas de circulación de la primera descarga siguen iguales y el recorte regional es idéntico. No se usa un solo tren de Cercanías. Los cuadros se enlazan para comprobación, sin redistribuir los documentos.

Ejecutar desde `inventario` en la rama del inventario.

```sh
PYTHONPATH=. uv run --locked python registro/portbou-396/comparar.py | cmp - registro/portbou-396/fechas.tsv
```

Huellas SHA-256 de los PDF consultados el 20 de diciembre

- Rodalies R11, `001b23f32a04920a8db0352c91e7392a175315fcd992952a9b24f9176f7c5786`
- SNCF y liO 23, `ff50aa1bfec5168021a090d7b8f7ae1290117adc55b537afc09e51f5e1084a68`
