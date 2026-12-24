# La E1 con enero completo y la parada de Arroa

Consulta del 24 de diciembre de 2026 a las 12:56 en Madrid.

Euskotren publicó ese día la edición `20261224043550` (SHA-256 `bddf3ad5b689b82edb9be1bdbbdd0c1de4bcdaade49c870e3a794e906a320352`). La dirección de Open Data Euskadi redirige a `s3.itbatera.euskadi.eus`.

| Qué faltaba | Resultado |
|---|---|
| 8 de enero y laborables del 11 al 29 | Los 16 días traen 66 trenes, los mismos que un lunes de diciembre |
| 6 de enero | Horario de festivo, con 32 trenes. La edición anterior daba 66, como un laborable |
| Parada de Arroa hacia Bilbao | El fichero la sigue omitiendo. El cuadro oficial la da a y 33, cada hora |

Los demás días coinciden hasta el segundo con la edición del 23. Quedan 571 viajes y 2.072 trenes-día en 39 días.

El [cuadro de Pasaia a Matiko](https://www.euskotren.euskadi.eus/contenidos/informacion/euskotren_tren_horarios/es_def/adjuntos/E1-Pasaia-Matiko.pdf) (SHA-256 `79f293c2e68bcdf7eede7ecbfdfdbd9157e6b9d25a3b8e42148d3572144f42bf`) no ha cambiado desde el 23. `arroa.json` guarda el minuto y la primera y la última hora por tipo de día. No se redistribuye el PDF. `arroa.py` añade la parada a los 587 trenes-día que no la traen. Se detiene si un tren no pasa por Zumaia a y 29 o si su hora no figura en el cuadro. Los dos trenes de Pasaia a Durango del 24 y el 31 de diciembre ya la traen, también a las 20:33.

El calendario del original que llega al 2 de febrero se corta el 31 de enero, el último día que el fichero declara válido.
