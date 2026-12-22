# Control de billetes regionales sucesivos

[Prueba del soporte de la consulta](https://github.com/ebotiab/Oniel/issues/699) anterior a la [asignación de las plazas de Salamanca a Miranda](https://github.com/ebotiab/Oniel/issues/698). Se conserva una sola circulación del tren de larga distancia con la información del billete válido en cada tramo.

Desde `inventario`, sobre una base de pruebas cargada por el proyecto después de la migración 0024, ejecutar con la conexión local de PostgreSQL.

```sh
psql -X -v ON_ERROR_STOP=1 -f registro/billetes-699/comprobar.sql
```

[La consulta](comprobar.sql) es de lectura. Inspecciona todos los días y conjuntos de datos. Cuenta las ofertas por tren y fecha. Para las que dividen un tren compara las posiciones de las paradas en el tren portador y las secciones físicas de cada tarifa. Se admite una parada común entre dos ofertas sucesivas. Se señalan referencias encadenadas, huecos en la numeración, paradas ambiguas o en orden incorrecto, tramos ajenos al tren y solapes de vía incluso si cambia el sentido. Las cinco últimas columnas deben valer cero.

Se probó el 21 de diciembre en una base aislada con los datos anteriores al cambio de Miranda y su corrección ya aplicada. Tras la migración había 505 ofertas de billete y fecha, sin billetes consecutivos. En una transacción de prueba se enlazaron los 37431, 37432, 37631 y 37632 con los Intercity 00631 y 00632. Se midieron 148 ofertas adicionales, 74 trenes con dos ofertas y 2.516 pasos correspondientes a esos billetes en los 37 días del periodo. Los cinco controles dieron cero en las dos lecturas. La transacción se revirtió íntegramente. Este ensayo no da por publicadas las 148 ofertas.

## Comprobación del acceso a Salamanca y la línea Medina del Campo–Salamanca

La aplicación remite los cierres de estos doce tramos al comparador entre estaciones. El visor da el recuento por tramo y no publica una lista de horas de paso intermedias. Se contrastan las 444 combinaciones de tramo y día del 19 de diciembre de 2026 al 24 de enero de 2027 con la [consulta de solo lectura](recorridos.sql). La API debe conservar los recuentos y remitir el cierre al comparador.

[Resultado de referencia](control-699.tsv) para la entrega de #699. Se comparan el número de trenes y las huellas SHA-256 de los pasos con las que se obtienen al desarrollar las fechas de los itinerarios del inventario. Cada término de la huella lleva operador, barra, número y signo del kilometraje. Se ordenan por bytes y se separan por comas. Se conservan las repeticiones por sentido. La muestra reúne 9.125 pasos antes de unir los billetes de #698. La columna `k` remite al identificador de tramo de la consulta. Un paso no equivale a una parada ni se suma a la distancia de la red.
