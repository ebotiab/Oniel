# Calendarios de Ouigo a 22 de diciembre de 2026

El [Punto de Acceso Nacional](https://nap.transportes.gob.es/ConjuntoDato/Detail/1515) sitúa la actualización de los metadatos el 21 de diciembre a las 10:15:20. Los horarios que se han podido comprobar abarcan **del 15 de diciembre de 2026 al 8 de agosto de 2027**. La descarga directa devolvió 403. Son dos copias indirectas de la misma fuente declarada. La coincidencia entre copias permite contrastar los horarios, sin garantizar la integridad del original del Ministerio.

| Fichero sin modificar | Procedencia | Consulta en Madrid |
|---|---|---|
| `ouigo_2026-12-21_0920.zip` | [Archivo de elguardagujas del 21 a las 09:20 UTC](https://raw.githubusercontent.com/elguardagujas/ouigo-gtfs-archive/236c6c289da67c0a8b687d7c25aadcec90b606ef/data/ouigo_2026-12-21_09-20.zip) | 22/12/2026 |
| `ouigo_transitous_2026-12-22_1230.zip` | [Copia pública de Transitous](https://api.transitous.org/gtfs/es_Ouigo.gtfs.zip) | 22/12/2026 a las 12:30 |

Los horarios y las paradas proceden de OUIGO España, Punto de Acceso Nacional de Transporte Multimodal, Ministerio de Transportes y Movilidad Sostenible. Powered by MITRAMS. [Licencia de datos abiertos](https://nap.transportes.gob.es/Home/LicenciaDatos). Se conservan las atribuciones del interior de los archivos. El cálculo del calendario y la comparación son de Oniel.

## Repetir desde este directorio con Python 3.11 o posterior

```sh
python3 ouigo.py ouigo_2026-12-21_0920.zip ouigo_transitous_2026-12-22_1230.zip | diff -u ouigo.json -
```

[El resultado](ouigo.json) incluye las huellas SHA-256 y el desglose por mes. Las dos copias tienen distinta codificación. Coinciden los 8.963 trenes por fecha al aplicar los días de la semana y las excepciones, con el mismo número, paradas en orden, horas y permisos de subida y bajada. Hay 237 días con servicio, 8.728 circulaciones desde el día del corte y 35 ese día.

La edición previa de Oniel llega al 12 de diciembre. Las nuevas tablas dejan el 13 y el 14 sin datos suficientes. No se asignan circulaciones a esos días ni se deduce una suspensión del servicio. [Seguimiento en #282](https://github.com/ebotiab/Oniel/issues/282). Esta comparación externa se mantiene separada de las mediciones de producción.

## Segunda comprobación del 22 de diciembre a las 14:04

La [siguiente copia de elguardagujas](https://raw.githubusercontent.com/elguardagujas/ouigo-gtfs-archive/caf9595744dcd87621fc16579abf2fa5a19a6851/data/ouigo_2026-12-22_09-30.zip), de las 09:30 UTC, procede del mismo conjunto 1515. Se conserva sin modificar, con la misma atribución y licencia. [El contraste](siguiente.json) recorre todo el calendario. Si cambia un horario, una parada o un permiso desde el corte, el programa devuelve un error y enumera los trenes por fecha.

```sh
python3 siguiente.py ouigo_2026-12-21_0920.zip ouigo_2026-12-22_0930.zip | diff -u siguiente.json -
```

La copia del 22 contiene 8.930 circulaciones. Coinciden **las 8.728 desde el 22 de diciembre** hasta el 8 de agosto de 2027, en ambos sentidos, incluidos los fines de semana. Las 33 ausencias corresponden a fechas pasadas. Faltan los 27 trenes del 15 de diciembre y los TGV 6578 y 6619 de los días 17, 18 y 19. Se mantiene la edición del 21 que conserva esa oferta y coincide con la copia de Transitous. La desaparición posterior de un registro no acredita la cancelación del tren. Las posiciones de Renfe Data archivadas por Valfiguer para esos cuatro días solo identifican fuentes de Renfe y no resuelven la discrepancia de Ouigo.
