# Portbou y alta velocidad internacional a 22 de diciembre de 2026

El [horario de SNCF Voyageurs](https://transport.data.gouv.fr/datasets/horaires-sncf) del 22 de diciembre a las 12:30 de Madrid recoge **14 circulaciones menos en Portbou** que el del 18. El 22 desaparecen el 86985 y el 86994 del tramo internacional. El 23 desaparecen doce TER de las líneas K8 y P13. La comparación cubre ambos sentidos, los calendarios completos y sus excepciones, desde el 22 de diciembre hasta el 31 de mayo.

El cambio de cabecera del 86985 se confirma en el mensaje SIRI ET de las 13:06 de Madrid. La denominación de la línea sigue mencionando la frontera. El tren del 22, con salida de Avignon Centre a las 11:35, tiene destino en Narbonne a las 13:53 según la previsión. No se cuenta como llegada a Portbou. En cambio, [SNCF Connect](https://www.sncf-connect.com/train/horaires/portbou/cerbere), consultado el 22, aún mostraba el 86994 de las 16:02 en la tabla de ese día. La oferta puede cambiar. Se conserva la discrepancia y no se atribuye una causa a los recortes.

El [viaje 459994](autocar.json) sale de Portbou a las 16:15 y llega a Cerbère a las 16:35 del 22 de diciembre. Figura en la K8, que tiene el código de modo ferroviario. Sus dos paradas pertenecen a la serie `OCECar TER` y el viaje figura como autocar en el original. Se comprueba su exclusión del recorte de trenes.

De 2.843 circulaciones iniciales quedan 2.829, de las que 2.822 coinciden íntegramente. Las siete restantes cambian en Francia. El 86981 cambia su paso por Cerbère del 22 al 26 de febrero. Cambian los TGV 9715 del 16 de mayo y 9711 del 29 de mayo, este último con dos paradas francesas distintas. Se mantienen los horarios de las paradas españolas de estos siete trenes. El acceso internacional y los días afectados se revisan aparte.

## Reproducción desde inventario

```sh
PYTHONPATH=. uv run --locked python registro/sncf-20261222/verificar.py | diff -u registro/sncf-20261222/resultado.json -
```

[El resultado por tren y fecha](resultado.json) se obtiene de la edición del 18 en `originales`, de [la selección del 22](recorte.zip) y del [mensaje SIRI ET comprimido sin cambios](previsiones.xml.gz). Las huellas, la procedencia y los criterios del [recorte](seleccion.json) permiten comprobar las entradas de la comparación. Del [GTFS oficial](https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip) se preserva el recorte de los trenes internacionales completos de la ruta Paris - Espagne TGV y de los trenes entre Portbou y Cerbère. Se excluyen los autobuses. El emisor renueva los dos ficheros de origen en las mismas direcciones.

Datos de SNCF Voyageurs, GTFS y [SIRI ET Lite](https://proxy.transport.data.gouv.fr/resource/sncf-siri-lite-estimated-timetable), bajo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). La selección y las bases derivadas de esta carpeta se ofrecen bajo la misma licencia. Esta carpeta mide los cambios de la fuente y se mantiene separada de las mediciones de producción.
