# Los servicios de Ferrocarrils de la Generalitat Valenciana

**Corte del 20 de diciembre de 2026.** La comprobación de los 16 servicios de FGV identifica 131 patrones con al menos una fecha desde el corte. Se excluyen del objetivo de Media Distancia por ser servicios de cercanías, metro o tranvía. Los kilómetros, estaciones y horarios de esta comprobación no se suman al visor. Se conservan los trenes de Adif y sus paradas en las mismas poblaciones.

| Red y servicio | Patrones con fecha | Circulaciones programadas desde el corte | Clasificación |
|---|---:|---:|---|
| Alicante L1 | 8 | 29.160 | Tren-TRAM urbano y de cercanías |
| Alicante L9 | 5 | 14.314 | Cercanías de Benidorm a Dénia y a Garganes |
| Alicante L2, L3, L4 y L5 | 10 | 127.825 | Tranvía y servicio metropolitano |
| València L1, L2, L3, L5, L7 y L9 | 81 | 153.106 | Metro |
| València L4, L6, L8 y L10 | 27 | 149.804 | Tranvía |

Los [patrones](patrones.tsv) agrupan por servicio, sentido y secuencia de paradas del fichero. Una circulación es un viaje en una fecha. El recuento refleja el contenido del horario, sin presuponer que se hayan efectuado los viajes. Las circulaciones de las dos redes abarcan periodos distintos. Cuatro patrones adicionales de la L5 de Alicante ya no tienen fechas desde el corte.

## Por qué se excluyen la L1 y la L9 de Alicante

La [Generalitat, pág. 297](https://www.turisme.gva.es/turisme/es/files/pdf/Libro_Blanco_Turismo_Comunitat_Valenciana.pdf#page=297) identifica los servicios de metro y cercanías de FGV con conexiones a La Vila Joiosa, Benidorm, Calp y Dénia. [FGV distingue cuatro líneas de tranvía, una de tren-TRAM y la de cercanías Benidorm–Dénia](https://www.fgv.es/el-consell-autoriza-a-fgv-a-contratar-el-mantenimiento-de-linea-aerea-de-contacto-subestaciones-y-estaciones-del-tram-dalacant/) el 3 de julio de 2020. Se ha vuelto a comprobar el servicio tras la renovación.

- La [descripción de las series 4100 y 5000](https://www.fgv.es/conoce-fgv/fgv-en-cifras/tram-en-cifras/parque-movil/) especifica el servicio tranviario en trama urbana y el de cercanías entre poblaciones. El [manual de FGV de julio de 2025, págs. 81 y 83](https://www.fgv.es/wp-content/uploads/2025/10/Manual-de-Operacion-Ferroviaria.pdf#page=83) asocia esas unidades con las líneas 1, 3 y 9. La L3 llega a El Campello y comparte recorrido con la L1.
- De los 524 viajes del fichero en L1, se distinguen los recorridos de Luceros a Benidorm y Benidorm Intermodal, además de los cortos de Luceros a El Campello y de El Campello a Benidorm, con sus vueltas. Las [cifras de la red](https://www.fgv.es/conoce-fgv/fgv-en-cifras/tram-en-cifras/datos-de-la-red/) dan 44,569 km y 20 estaciones para L1. En el fichero hay hasta 31 identificadores de parada por viaje. Se conservan las secuencias del fichero para el cotejo y se deja constancia de la diferencia con el recuento agregado.
- En L9, de los 254 viajes del fichero, 230 unen Benidorm y Dénia y 24 unen Benidorm y Garganes. El [balance de FGV del 28/01/2026](https://www.tramalacant.es/es/la-linea-9-del-tram-dalacant-entre-benidorm-y-denia-cumple-un-ano-en-servicio-completamente-renovada-con-mas-de-14-millones-de-viajeros/) confirma que los trenes duales hacen el recorrido sin transbordo desde el 28/01/2025. En el horario actual ningún viaje de L1 prolonga su marcha por L9 hasta Dénia.
- La L9 mide 50,856 km. La [metodología del INE, págs. 3 y 5](https://www.ine.es/daco/daco43/notatvir.pdf#page=5) emplea 50 km para clasificar desplazamientos metropolitanos en la estadística de viajeros. La longitud total de una línea no indica la distancia que recorre cada viajero. Para clasificar la oferta se aplica la identificación expresa del servicio por FGV y la Generalitat.
- Los 17 identificadores de Benidorm a Dénia presentan dos órdenes. Entre La Xara y Dénia el 24, 25 y 31 de diciembre de 2026 figuran Bosc de Diana y después Pedrera-Vessanes en 47 circulaciones. En el resto de días figuran en orden inverso. En el sentido Dénia–Benidorm se mantiene un único orden. Se conserva la discrepancia en la medición. No se deduce una variante de vía.

## Calendarios, anomalías y exclusiones

El [fichero de Alicante](https://www.tramalacant.es/google_transit_feed/google_transit.zip) contiene 3.115 viajes. Desde el 20/12 tienen fechas 2.213, que suman 171.299 circulaciones en 377 días hasta el 31/12/2027. El [fichero de València](https://www.metrovalencia.es/google_transit_feed/google_transit.zip) contiene 11.904 viajes con 302.910 circulaciones durante 193 días hasta el 30/06/2027. Las semanas base tienen sus días desactivados. Se aplican las excepciones de cada calendario, incluidos los fines de semana. No hay fechas sin oferta ni duplicados exactos de línea, fecha, paradas y horas.

La [clasificación de Metrovalencia](https://www.fgv.es/conoce-fgv/fgv-en-cifras/metrovalencia-en-cifras/datos-de-la-red-de-metrovalencia/) identifica seis servicios de metro y cuatro de tranvía. Los viajes 5185472 de L4 y 5183505 de L6 indican metro en el GTFS, y el 5182841 de L7 indica tranvía. Por su recorrido y servicio se clasifican respectivamente como tranvía, tranvía y metro. En Alicante, los 472 registros de L4 llevan tipo metro. El dato de modo del GTFS por sí solo resulta insuficiente.

La [copia de Transitous](https://api.transitous.org/gtfs/es_Trenes-y-tranv%c3%adas-de-Alicante-y-Costa-Blanca.gtfs.zip) vinculada a la ficha [966 del PAN](https://nap.transportes.gob.es/ConjuntoDato/Detail/966) es anterior. Termina el 31/12/2026. De las doce jornadas comunes coinciden nueve. Las diferencias del 24, 25 y 31 de diciembre se detallan en [medicion.json](medicion.json). La comparación usa las paradas ordenadas, sus horas y el número de repeticiones. La ficha directa del PAN rechazó la consulta y no se atribuye al PAN la vigencia de la copia.

En los calendarios de 2027 se han cotejado también las jornadas marcadas con servicio de 24 horas. En Alicante constan salidas entre las 02:00 y las 04:59 del día siguiente en las cinco noches del 20 al 24 de junio, sin salidas en esa franja en las 18 noches señaladas de julio y agosto. En València aparecen salidas en esa franja en seis de siete noches, con la salvedad de Nochevieja de 2026. Los calendarios valencianos indican que los horarios especiales se publicarán después. Estos recuentos no certifican la cobertura nocturna. Se evita interpretar la ausencia de horarios como suspensión.

FGV [anunció el 14/12 la recuperación de toda la L5 el 15/12](https://www.tramalacant.es/es/tram-dalacant-reestablece-el-servicio-de-la-linea-5-entre-sangueta-y-porta-del-mar-tras-concluir-los-trabajos-de-mantenimiento-en-la-marina/). Los avisos consultados el 20/12 en Alicante y València no aportaban un servicio ferroviario regional alternativo. La avería de un ascensor en Beniferri es una incidencia de accesibilidad.

## Contraste territorial y reproducción

El [catálogo del Institut Cartogràfic Valencià, versión 3.0 de junio de 2026](https://icvficherosweb.icv.gva.es/04/geonetwork/definicion_datos/0901_rtcv_ferrocarril_mdatos.pdf) permite separar estaciones y apeaderos en uso de talleres y vías de servicio. Se contrastan las 70 paradas activas alicantinas y las 143 valencianas con 215 recintos y 2.354 secciones troncales de viajeros en explotación, en EPSG:25830. Se señalan distancias superiores a 100 m al recinto o a la vía más próxima. En Alicante no se detecta ninguna y en València hay seis, con el detalle en la medición. La cercanía espacial sirve para localizar discrepancias y no establece correspondencias por sí sola.

En la [versión c5a3246 de Oniel](../c5a3246.json) se comprueban 1.497 nodos y cinco operadores. No hay un conjunto de FGV ni nodos a 100 m o menos de las 213 paradas de esos ficheros. La exclusión se aplica a estos servicios concretos. Ante cualquier publicación nueva hay que volver a contrastar los patrones y su clasificación.

Desde `inventario/`, conservar en un directorio las copias indicadas en [fuentes.json](fuentes.json). Los cuatro ficheros necesarios para repetir los cálculos son `alicante`, `valencia`, `transitous` e `icv`. Se indican los nombres locales, la URL, la fecha de consulta en Madrid y la huella SHA-256. Se publican las medidas derivadas y las referencias. No se redistribuyen originales sin licencia de reutilización acreditada. Los campos de color y los recuadros de los cuatro calendarios se han leído visualmente. Las fechas señaladas están en `NOCHES_ALICANTE` y `NOCHES_VALENCIA`.

```sh
uv run --locked python contraste_fgv.py /ruta/originales salida/fgv --visor /ruta/c5a3246
diff -u registro/fgv-376/medicion.json salida/fgv/medicion.json
diff -u registro/fgv-376/patrones.tsv salida/fgv/patrones.tsv
uv run --locked python -m unittest test_fgv
```

El directorio del visor debe contener `index.json` y `coverage.json` de la instantánea indicada. El argumento es opcional para repetir el cotejo externo por separado. Si cambia un fichero se interrumpe el cotejo antes de aplicar la clasificación de esta edición.
