# Portbou el 23 de diciembre de 2026

El [horario oficial de SNCF Voyageurs](https://transport.data.gouv.fr/datasets/horaires-sncf) consultado el 22 de diciembre a las 22:31 de Madrid ya solo recoge una llegada de TER a Portbou el día 23. Es la del **86983 a las 13:46**, desde Avignon Centre. En la [descarga de las 12:30](../sncf-20261222/) también figuraba el 86979 de Perpiñán de las 17:55, con llegada a las 18:44.

Al revisar la tabla completa antes de extraer los viajes internacionales, el calendario del día 23 ya no activa el 86979. El fichero de la noche tampoco recoge salidas de TER desde Portbou ese día. Falta contrastar la circulación efectiva y la causa con los avisos y la información del día del viaje. El cambio no afecta a los cuatro TGV de la línea de Barcelona a Francia.

La nueva edición abarca del 22 de diciembre de 2026 al 31 de mayo de 2027. Las 18 circulaciones del día 21 quedan fuera de ese intervalo y se mantienen en el histórico. De las 2.829 que figuraban en el periodo común se mantienen 2.828 con el mismo número, paradas, horas y permisos de subida y bajada. El autocar 459994 de la K8 queda excluido en ambas ediciones.

## Reproducción desde inventario

```sh
PYTHONPATH=. uv run --locked python registro/sncf-20261222-noche/comprobar.py | diff -u registro/sncf-20261222-noche/resultado.json -
```

[Resultado por edición](resultado.json), [recorte de la noche](recorte.zip) y [huellas, criterios y procedencia](recorte.json). La comparación usa los calendarios completos y los trenes de ambas selecciones. Los identificadores internos del fichero cambian al publicarse una edición. Se contrasta el número comercial y la fecha, con sus paradas en orden. Se conserva separada la [comprobación de las dos supresiones del día 22](../sncf-20261222/paradas.json).

Datos de SNCF Voyageurs, GTFS, consultados el 22 de diciembre de 2026. La selección y las bases derivadas de esta carpeta se ofrecen bajo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
