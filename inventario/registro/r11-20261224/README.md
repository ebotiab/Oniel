# La R11 con el cuadro ordinario de Rodalies

Consulta del 24 de diciembre de 2026 a las 11:17 en Madrid.

El fichero nacional de Renfe y el de Rodalies dan horas distintas para varios trenes de la R11. El [cuadro ordinario](https://rodalies.gencat.cat/web/.content/02_Horaris/horaris/R11.pdf) (SHA-256 `af4bca7bc8901f1531f00b4eb44b1f5a0ef5c9526651d0ca1e9a63bcdba1950d`) dice cuál de los dos corresponde a cada tipo de día. `cuadro.tsv` guarda, por tren y tipo de día, las salidas del cuadro. No se redistribuye el PDF.

`cuadro_r11.py` compara cada tren y día con esa tabla. Las horas del inventario salen siempre de uno de los dos ficheros. Si ninguno coincide con el cuadro, o el regional acaba en otra estación, la discrepancia se conserva.

| Trenes | Resultado |
|---|---|
| 15770, 15862, 15866 y 15868 | Vale el horario regional. Las posiciones publicadas del 14 al 23 de diciembre lo confirman |
| 15784 en festivo | Sale de Girona a las 17:49. El cuadro lo numera 15788 |
| 15710 | No circula el 1 de enero y sí el 5, víspera de festivo |
| 15904 | Sale de Portbou a las 10:00 |
| 15918 | Llega a Cerbère a las 17:56. Las 18:04 del nacional son la salida de vuelta |
| 30516 y 30520 | Son el 15816 y el 15820 con otro número |

Queda un tren sin resolver. El 13, el 14 y del 16 al 21 de enero de 2027 el 15918 termina en Portbou en el fichero regional, mientras el nacional y el cuadro siguen hasta Cerbère. La app conserva la oferta nacional y la duda se sigue en la [incidencia 396](https://github.com/ebotiab/Oniel/issues/396). Afecta a dos recorridos, el que acaba en Portbou y el que acaba en Cerbère.
