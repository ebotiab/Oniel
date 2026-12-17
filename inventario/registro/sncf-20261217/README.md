# Cambio de la K8 en Portbou

Se comparan las [ediciones de SNCF Voyageurs](../../fuentes.json) bajo ODbL 1.0. La descarga de las 22:10 del 17 de diciembre de 2026 sustituye dos circulaciones que cruzaban el túnel de los Belitres el viernes 18. La K8 utiliza la misma ruta GTFS para el autocar y el tren. El [filtro](../../recortar.py) examina todas las paradas de cada viaje con parada en España, por separado del importador de Oniel.

- La [selección](seleccion.json) identifica 107 variantes ferroviarias y dos de autocar, que se excluyen. La 459960 une las paradas de carretera de Portbou y Cerbère. La 459989 hace el recorrido inverso.
- En la [comparación con la anterior edición de Oniel](relevo.json), 36 trenes pertenecen a los días 15 y 16 y se conservan en el histórico. Solo faltan dos pasos en las fechas comunes, el 86960 y el 86989 del día 18. El [fichero intermedio](desde-16.json) confirma ese cambio. Las 2.932 circulaciones restantes coinciden.
- Se conservan los dos recorridos de Media Distancia por la 677000 y los dos de alta velocidad por el Pertús. La R11 cruza la frontera por la 270 y no cambia. El día 18 le corresponden doce trenes a la 270 y doce a la 677000, cinco hacia Francia y siete hacia España. Cuatro TGV usan el Pertús.

Para repetir el contraste desde `inventario` se usan los recortes, con sus huellas y licencias en el manifiesto. Para repetir también la selección se necesita el ZIP de SNCF del 17 con la huella de `seleccion.json`.

```sh
uv run --locked python recortar.py sncf "$ORIGINAL" "$SALIDA"
uv run --locked python ediciones_sncf.py sncf
uv run --locked python ediciones_sncf.py sncf --anterior sncf-2026-12-16-2209
```
