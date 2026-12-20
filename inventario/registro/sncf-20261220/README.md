# Horario de SNCF del 20 de diciembre

[Datos de SNCF Voyageurs](https://transport.data.gouv.fr/datasets/horaires-sncf) bajo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). [GTFS original](https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip) descargado a las 22:03 de Madrid del 20 de diciembre de 2026. La dirección cambia de contenido. Las huellas del original y del recorte, los criterios de selección y las exclusiones constan en `seleccion.json`. Se conserva el recorte bajo la misma licencia.

Entre el 20 de diciembre y el 31 de mayo, las dos ediciones publican los mismos 2.874 trenes-día en el ámbito español. Solo cambia el TGV 9715 del 16 de mayo en Béziers, en Francia. Pasa de 19:07–19:10 a 19:06–19:09. Coinciden todas las demás horas, paradas y permisos de subida y bajada, incluidas las estaciones a ambos lados de la frontera. Las 36 bajas pertenecen a los dos días anteriores al comienzo del nuevo fichero. Los autobuses no entran en la comparación ferroviaria.

Se mantiene la edición del 18 para conservar el histórico y la atribución de los datos publicados. No se prolonga la vigencia. El recorrido internacional se evalúa hasta la frontera española.

Desde el directorio `inventario`, para repetir la comparación con el recorte guardado y contrastar el resultado con `resultado.json`, ejecutar

```sh
PYTHONPATH=. uv run --locked python registro/sncf-20261220/verificar.py
```

Con el original de la misma huella se puede repetir la selección mediante `uv run --locked python recortar.py sncf original.zip /tmp/recorte-sncf-20.zip`.
