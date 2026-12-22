# Secuencias publicadas por Renfe y contraste con el calendario

Los intervalos de consulta del [visor de Renfe](https://tiempo-real.largorecorrido.renfe.com/renfe-visor/trenesConEstacionesLD.json) son parciales. Se cotejan secuencias contiguas de dependencias en los dos sentidos, sin suponer que un tren se detiene en ellas. Los datos técnicos del [RINF](../rinf-20261222) ayudan a reconocer bifurcaciones. Una secuencia no identifica todas las agujas, demuestra la circulación efectiva ni permite descartar un tren ausente de las respuestas.

| Día de diciembre de 2026 | Primera y última consulta en Madrid | Respuestas distintas |
| --- | --- | ---: |
| 20 | 08:29:55 a 23:56:05 | 186 |
| 21 | 00:01:17 a 09:30:26 | 114 |
| 22 | 12:30:07 a 16:16:54 | 46 |

Cada fila del [contraste](contraste.tsv) agrupa un número, un sentido y una fecha de consulta. La columna final cuenta respuestas diferentes por huella y no viajes. Ida sigue el orden que se define en [el programa](comprobar.py). Vuelta invierte la secuencia completa. La fecha de consulta puede diferir del día de salida. Nada de lo observado incorpora servicios al visor por sí solo.

## Conclusiones de la revisión

- **Canfranc.** Aparecen tres números en cada sentido entre Huesca y la aguja de Hoya de Huesca pasando por la bifurcación intermedia. Los seis números del horario nacional suman 162 circulaciones previstas entre el 15 de diciembre y el 24 de enero. Todas incluyen Huesca. No se asigna a esos trenes el tramo directo B7800–A7400 de la 204. No se ha descartado que existan otros servicios fuera de las fuentes revisadas.
- **Vallecas.** Las dos secuencias examinadas de la 930 carecen de coincidencias en las consultas anteriores. Sigue pendiente comprobar las alternativas y las excepciones comerciales de todo el periodo.
- **[Grisén](https://github.com/ebotiab/Oniel/issues/310).** Diez números conectan el cambiador de Plasencia de Jalón y Cabañas de Ebro por Grisén. Sigue abierta la posición del desvío respecto a los andenes.
- **[Majarabique](https://github.com/ebotiab/Oniel/issues/311).** El 02375 y el 02494 presentan las dependencias de Los Naranjos, Sevilla-Santa Justa y San Jerónimo. No aparece el 02384 en estas 346 respuestas. El calendario nacional mantiene 38 días del Madrid–Huelva sin parada en Sevilla dentro del intervalo comprobado. No se da por cancelado el 02384 ni por probado el acceso por la 454.
- **[Montijo](https://github.com/ebotiab/Oniel/issues/607).** El 17031 figura el 22 en ocho respuestas con San Nicolás, A3760, Montijo y La Isla. Los dos ejes del gestor comparten los códigos de esas tres secciones. El orden publicado no resuelve el salto entre las [posiciones observadas](../montijo-20261222) de la 026 y la 520. Además, el RINF devuelve 333 para Montijo–San Nicolás. No se emplea ese valor como longitud.

## Cómo repetir el cruce

Las [huellas de las 346 consultas](referencias.tsv) incluyen la hora declarada por el origen. Para una consulta nueva, guardar el JSON completo en `pasos-ld-AAAAMMDD-HHMMSS.json` según el reloj de Madrid. La respuesta debe tener un archivo contiguo con el sufijo adicional `.meta` que registre `url`, `exit` (0), `status` (200 y tipo de contenido) y `sha256`. El origen cambia con el tiempo. Esta serie conserva las observaciones derivadas y sus huellas porque no se ha acreditado una licencia de redistribución de las respuestas completas del visor.

Ejecutar desde el directorio de este documento. Cambiar los dos límites para otra serie. La comparación de calendarios utiliza los originales y el código de la rama del inventario de esta fecha. Los archivos de consulta `.rq` se ejecutan según las instrucciones del [cruce del RINF](../rinf-20261222).

```sh
python3 pruebas.py
python3 comprobar.py "$DATOS" "$SALIDA" --desde 2026-12-20T00:00:00+01:00 --hasta 2026-12-22T16:16:54+01:00
diff -u referencias.tsv "$SALIDA/referencias.tsv"
diff -u contraste.tsv "$SALIDA/contraste.tsv"
../../.venv/bin/python calendario.py
```
