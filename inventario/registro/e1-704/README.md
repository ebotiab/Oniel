# Los trenes de Durango a Elgoibar y de Eibar a Durango

Comprobación de [#704](https://github.com/ebotiab/Oniel/issues/704) para la E1 de Euskotren. La primera [clasificación](../euskotren-375/README.md) separa 15 patrones entre áreas, once locales y tres que necesitaban comprobarse tren por tren. Los tres utilizan el paso de Zaldibar a Ermua entre el Duranguesado y el Bajo Deba. La lanzadera local de Ermua a Eibar tiene cuadro propio y queda fuera de esta selección.

| Relación y salida | Circulaciones | Contraste |
| --- | ---: | --- |
| Durango a Elgoibar a las 06:09 | 8 | Coinciden al minuto las 13 horas de salida en el cuadro de [Matiko a Elgoibar](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Matiko-Pasaia.pdf). |
| Elgoibar a Durango a las 07:19 | 6 | En el cuadro de [Pasaia a Matiko](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Pasaia-Matiko.pdf) coinciden las 13 horas al minuto. En el fichero, Durango figura a las 07:58:59. |
| Eibar a Durango a las 20:41 | 2 | Solo los días 24 y 31 de diciembre. Los once pares de llegada y salida coinciden hasta el segundo con los del tren de Eibar a Matiko de los días 21, 22, 23, 28, 29 y 30. El servicio termina en Durango a las 21:11. |

El [resultado por sentido](resultado.json) permite cotejar las secuencias con los cuadros impresos de ambas direcciones, vigentes desde el 21 de noviembre. Las fechas concretas y los dos recortes de Navidad proceden de una copia transformada. La selección de ocho viajes añade 16 circulaciones a las 971 del extracto de referencia, sin alterar los horarios existentes. Continúan pendientes la parada de Arroa-Zestoa y los quince laborables sin calendario en enero. Esta comprobación mide la fuente. La publicación y el control del visor se siguen en [#375](https://github.com/ebotiab/Oniel/issues/375).

## Repetir la comparación

Desde `inventario` se ejecutan las dos órdenes siguientes.

```sh
PYTHONPATH=. uv run --locked python registro/e1-704/verificar.py > /tmp/contraste-e1.json
diff -u registro/e1-704/resultado.json /tmp/contraste-e1.json
```

El [original](eusko_2026-12-21_0003.zip) es la copia descargada el 21/12/2026 a las 00:03:04 de Madrid desde [Transitous](https://api.transitous.org/gtfs/es_Euskotren.gtfs.zip). Autoría de Eusko Trenbideak, edición 20261219043158, [licencia CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) según el [catálogo del CTB](https://data.ctb.eus/en/dataset/horarios-servicios-euskotren). Se archiva sin modificar para distinguir trenes y servicios excluidos y permitir la verificación cuando cambie la descarga. El visor solo utiliza el extracto interurbano. La huella se contrasta con [la consulta del día 20](../euskotren-375/fuentes.json), donde se registran también las referencias de los dos PDF.
