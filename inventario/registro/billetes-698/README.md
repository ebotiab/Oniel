# Billetes de Media Distancia en los Intercity de Salamanca

La [misma consulta de lectura](../billetes-699/recorridos.sql) permite comparar las 444 combinaciones de tramo y día del 19 de diciembre de 2026 al 24 de enero de 2027 [antes de asignar las plazas](../billetes-699/control-699.tsv) y [tras asignarlas](control-698.tsv). Se usan doce tramos donde la aplicación remite los cierres al comparador entre estaciones.

Las dos ofertas consecutivas se mantienen en el horario y en las fichas. Contar una sola vez cada tren quita dos duplicidades por día y tramo en esta muestra, una por sentido. Pasa de 9.125 a 8.237 pasos. Las otras 1.628 duplicidades de los 2.516 pasos corregidos se comprueban en las listas de trenes de la API. Las cifras se refieren a pasos por tramo, no a viajeros ni a trenes distintos.

La columna `k` identifica cada tramo en la consulta. La huella SHA-256 de los pasos ordenados incluye el operador, el número y el sentido kilométrico. El contraste usa el calendario de cada tren en el inventario.
