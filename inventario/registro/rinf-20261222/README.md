# Cruce con el Registro Europeo de Infraestructuras

El 22 de diciembre de 2026 a las 16:06 de Madrid, la [consulta agregada](totales.rq) al [RINF de la Agencia Ferroviaria de la Unión Europea](https://rinf.data.era.europa.eu/dataset-explorer) devolvió 2.520 secciones distintas de España. Sus identificadores contienen 275 códigos de tres cifras. Se han contrastado con los 1.176 tramos de los gestores del 16 de diciembre y con el [catálogo de la revisión 127](../revision-127/catálogo.tsv), incluida la referencia legal cuando tiene código.

El [resultado por código](cotejo.tsv) contiene 303 filas. En 250 códigos figuran tanto secciones del RINF como tramos de los gestores. De ellos, 125 tienen ejes en estudio y otros 125 requieren contrastar el uso de viajeros, incluida la posibilidad de servicio sin parada. Hay 25 códigos del RINF sin el mismo número en los tramos del gestor y 13 en sentido inverso. Otros 15 aparecen solo en el catálogo en este cruce. Las filas legales sin número quedan en la tabla de origen.

Un código común sirve para localizar documentos. La coincidencia entre extremos, los trenes de viajeros y la continuidad física se comprueban aparte. Un código propio de un cambiador puede estar integrado en el recorrido de otro eje en el visor. Tampoco se pueden sumar longitudes de vías paralelas a partir de las 466 referencias lineales del registro. Estas cifras quedan fuera de los kilómetros publicados, de los esperados y del cálculo de horarios.

## Reproducción

Ejecutar desde el directorio de este documento. La consulta limita la respuesta a 2.000 grupos. El control exige revisar un resultado que alcance ese límite y cualquier identificador ambiguo. Los cambios del registro europeo pueden producir diferencias.

```sh
curl --fail --get 'https://rinf.data.era.europa.eu/api/v1/sparql/rinf' \
  --data-urlencode 'query@totales.rq' -H 'Accept: application/sparql-results+json' \
  --output /tmp/rinf-totales.json
python3 comprobar.py /tmp/rinf-totales.json /tmp/cotejo-rinf.tsv
diff -u cotejo.tsv /tmp/cotejo-rinf.tsv
```

La respuesta de esta fecha tiene SHA-256 `d5ff1d91a9247d403853ce60eebe82a0cf010582f0ee7338ae129827a561fae5`. Se conservan las consultas y el cruce agregado propio. La [información del registro (condiciones de uso, apartado 5)](https://www.era.europa.eu/system/files/2022-11/rinf_terms_of_use_en.pdf#page=3) corresponde a los organismos que la aportan. Las fichas de terceros y sus coordenadas quedan fuera de este repositorio.

## Qué permite comprobar en Grisén

Entre las 15:56 y las 15:57 se localizaron [Grisén](grisen.rq), sus [referencias](grisen-a.rq), las [relaciones de entrada y salida](grisen-b.rq), las [secciones adyacentes](grisen-c.rq), los [andenes](grisen-d.rq) y las [relaciones de las vías](grisen-e.rq). Las consultas se repiten con el mismo servicio, cambiando el nombre del archivo en la opción de consulta. Si se renueva el registro, hay que comprobar que sigue resolviendo el identificador de ES70706.

Se identifican los dos sentidos del corredor entre el cambiador de Plasencia de Jalón, Grisén y Cabañas de Ebro. El RINF distingue el trayecto hacia Casetas. El punto de referencia de la estación corresponde al km 314,643 de la 200 y al origen de la 702. Queda dentro del intervalo de los dos andenes. El registro no sitúa ahí una aguja ni determina qué trayecto parte antes o después del andén en cada sentido. La [comprobación de la salida hacia Cabañas](https://github.com/ebotiab/Oniel/issues/310) sigue abierta. Se mantienen los resultados de las posiciones y la falta de evidencia sobre el empalme.
