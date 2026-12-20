# Mallorca · Palma a Inca, sa Pobla y Manacor

**Resultado del 20 de diciembre de 2026.** Se excluyen del inventario de alta velocidad y Media Distancia los seis patrones de T1, T2 y T3 en vigor en ambos sentidos. Tampoco se incorporan las vías y paradas que solo les dan servicio ni sus horarios. La consulta del [visor](https://oniel.vercel.app) a las 03:22 de Madrid coincide con el [acta de producción](../c5a3246.json). La [medición](medicion.json) no encuentra nodos en la isla ni una edición vigente de SFM, CTM o TIB entre las cinco de la publicación. El número de kilómetros verificados se mantiene.

## Criterio y alcance

El [Observatorio del Ferrocarril en España, informe 2024 publicado en diciembre de 2025, apartado 2.3.5, pág. 125](https://cdn.transportes.gob.es/portal-web-transportes/ferroviario/observatorio/ofe_2024.pdf#page=125) identifica expresamente las tres relaciones en el mapa de Cercanías de SFM. La fuente del mapa es SFM. Se ha contrastado la continuidad de esas relaciones con el [Consorci de Transports de Mallorca](https://www.tib.org/es/datos-abiertos), los [horarios ordinarios](https://www.trensfm.com/ca/horaris-i-frequeencies/horaris-pdf) y los [servicios especiales](https://www.trensfm.com/ca/horaris-i-frequeencies/serveis-especials) que publica el operador.

La [estadística de transporte de viajeros del INE, págs. 3 y 5](https://www.ine.es/daco/daco43/notatvir.pdf#page=5) distingue los desplazamientos metropolitanos de menos de 50 km. Una línea que rebasa esa distancia puede atender viajes más cortos. Para clasificar la oferta se sigue la identificación por relación del Ministerio y de SFM. No se asigna a un tren el tipo de viaje de un pasajero por la longitud total de la línea.

| Servicio de SFM | Paradas por sentido | Desde Palma | Hacia Palma |
|---|---:|---:|---:|
| T1 · Inca | 16 | 3.980 | 3.980 |
| T2 · sa Pobla | 21 | 3.548 | 3.489 |
| T3 · Manacor | 20 | 3.607 | 3.731 |

Las últimas columnas cuentan combinaciones distintas de fecha, línea, sentido, paradas y horas. Todos los viajes de cada sentido conservan las mismas paradas comerciales. Las tres relaciones coinciden hasta Inca y T2 y T3 continúan hasta Constància / Hospital d’Inca. El paso por la bifurcación de Enllaç no implica que T3 pare en ella. M1 es el metro. Los autobuses y el tren turístico de Sóller no forman parte de estas relaciones. Los refuerzos son de T1 y los especiales nocturnos siguen T2 y T3. Cualquier otro patrón de tren en el fichero exige revisar la clasificación.

## Calendarios y diferencias

La [ficha de fuentes](fuentes.json) da la fecha, la dirección y el SHA-256 de cada consulta. Se conserva el original del CTM de la edición 2026.12.18.14.27.53 con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), separado de los datos de la aplicación. Se han agrupado y comparado los registros con las horas de paso de los cinco cuadros de SFM. Se aplica el fin declarado del 18 de junio de 2027, las excepciones del GTFS y el [calendario general balear de 2027](https://www.caib.es/sites/calendarilaboral/es/aao_2027/). Los cinco cuadros consultados de nuevo el 20 de diciembre coinciden con los del día 18.

En los 183 días desde el 18 de diciembre, hay 22.437 registros de tren y fecha. Son 22.335 distintos. Coinciden con los cuadros 22.263 diurnos y 16 nocturnos.

| Fechas | Días | Resultado por día |
|---|---:|---|
| Laborables ordinarios | 122 | Coinciden 149 trenes. |
| Sábados, domingos y festivos ordinarios | 47 | Coinciden 65 trenes. |
| Fines de semana hasta el 17 de enero | 10 | Coinciden 65. Solo SFM recoge los 16 refuerzos de T1, ocho por sentido. |
| 24 y 31 de diciembre | 2 | Coinciden 139 trenes. |
| 25 de diciembre y 1 de enero | 2 | Coinciden 51 diurnos y ocho de madrugada. Hay 51 registros repetidos y 28 horarios distintos solo en el GTFS. Otros 14 de T1 constan solo en el cuadro. |

Se han comparado los nocturnos por su fecha de salida después de medianoche. Las diferencias del cuadro de refuerzos y del de Navidad afectan a servicios excluidos. Se conservan en el cotejo y no se traducen en supresiones ni en horarios de Media Distancia.

## Reproducción desde inventario

```bash
python -m unittest test_mallorca
python contraste_mallorca.py
```

Para repetir también las comparaciones de los cinco PDF y de la aplicación, usar Poppler y los originales de la misma edición. Los PDF se consultan en origen. El programa comprueba sus huellas y las de la publicación. Si un documento cambia, hay que contrastar la nueva edición.

```bash
destino=$(mktemp -d)
jq -r '.SFM | to_entries[] | [.key, .value.origen] | @tsv' registro/mallorca-367/fuentes.json |
  while read -r nombre url; do curl -fsSL "$url" -o "$destino/$nombre.pdf"; done
git show c5a32465fdc9b0de493580b690a9866c1ee1ba2d:frontend/public/data/index.json > "$destino/index.json"
git show c5a32465fdc9b0de493580b690a9866c1ee1ba2d:frontend/public/data/coverage.json > "$destino/coverage.json"
python contraste_mallorca.py --cuadros "$destino" --visor "$destino" | cmp - registro/mallorca-367/medicion.json
```

[Incidencia #367](https://github.com/ebotiab/Oniel/issues/367) · [Inventario #357](https://github.com/ebotiab/Oniel/issues/357)
