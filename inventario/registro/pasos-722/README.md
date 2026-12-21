# Puntos de paso y acceso de Guillarei

El 21 de diciembre de 2026 se contrastaron ocho dependencias de Adif V68 con el horario de alta velocidad, larga y media distancia de Renfe. El control abarca todas las secuencias de cada fichero, incluidas las que solo se activan en determinadas fechas.

| Adif | Dependencia | Sección V68 |
| --- | --- | --- |
| 15301 | Villabona de Asturias | 061300250 |
| 22202 | Louredo-Valos | 068100060 |
| 22203 | As Gándaras | 068100060 |
| 22401 | Tui | 068140020 |
| 31004 | Castronuño | 068200005 |
| 31007 | Monte la Reina | 068200015 |
| 31111 | San Pedro de las Herrerías | 068220020 |
| 54301 | Fuente de Piedra | 044220050 |

Ninguna de las ocho figura en `stops.txt` ni en `stop_times.txt`. Como control positivo se encontraron cuatro filas de parada de Guillarei en cada edición de noviembre y ocho en cada edición de diciembre. Las filas de horario pueden repetirse en varios días. Este control permite detectar una parada en los ficheros de Renfe incluso si se hubiese descartado erróneamente el viaje al preparar el inventario. Por sí solo no prueba la ausencia de otras ofertas, ni permite dar de baja las estaciones.

La versión [69c05a7](https://github.com/ebotiab/Oniel/tree/69c05a7a3b54a94b85a727b6a42981e338ed9b4b/backend/data/raw/renfe) conserva los originales del 8, 12 y 17 de noviembre y del 16 al 19 de diciembre. El [original del día 21 a las 02:03](../renfe-20261221-0203/fuente.json) tiene la misma huella que la descarga de las 06:10. Se mantiene la atribución y la licencia en la ficha de cada fuente.

En la [revisión de la línea del Miño](https://github.com/ebotiab/Oniel/issues/722) se consultaron además el [anuncio del apartadero de As Gándaras](https://www.adif.es/w/adif-adjudica-la-construcci%C3%B3n-de-una-v%C3%ADa-de-apartado-de-750-metros-de-longitud-en-el-apartadero-de-as-g%C3%A1ndaras-o-porri%C3%B1o-), el [anuncio de las obras en Louredo-Valos](https://www.adif.es/w/adif-impulsa-renovacion-linea-mi%C3%B1o-trabajos-simultaneos-trazado-vigo-redondela-guillarei), el [horario del Celta](https://www.cp.pt/info/documents/d/cp/comboio-celta) y el [aviso de CP](https://www.cp.pt/info/w/transbordo-celta-2026-2027). En la [red esperada](../../criterios/ejes.tsv) se mide la curva de la 816 desde A2220 hasta A2240 y la línea 814 desde A2240 a la frontera. Los 858 m de la estación de Guillarei hasta A2240 se conservan en el visor y quedan fuera de ese recorrido. El transporte por carretera a Valença está fuera de los recuentos de trenes.

Para reproducir el control con Python 3 y el historial de Git disponible, desde `inventario/` se ejecutan estos comandos.

```sh
python3 registro/pasos-722/ejemplos.py
python3 registro/pasos-722/comprobar.py | diff -u registro/pasos-722/medicion.json -
```
