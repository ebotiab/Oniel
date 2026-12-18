# Tiempo de las comprobaciones del visor

[Trabajo #547](https://github.com/ebotiab/Oniel/issues/547#issuecomment-7841802261) en codex/547-repartir-visor-estatico, [PR #548](https://github.com/ebotiab/Oniel/pull/548) integrada el 18/12/2026 a las 14:41 de Madrid con [92930d9](https://github.com/ebotiab/Oniel/commit/92930d90053362fd969aa7e91f427b15f67dfb93). El cambio de seis a diez grupos modifica la distribución de las pruebas estáticas entre máquinas. La lista se comparó caso a caso para los dos tamaños de pantalla. Esta entrega deja intactos los datos, la API y el visor.

El fichero [ejecuciones.tsv](ejecuciones.tsv) conserva los enlaces públicos y las mediciones de catorce ejecuciones. Con Python 3.11 o superior y la CLI de GitHub con acceso de lectura, ejecutar `python3 tiempos.py` mientras estén disponibles las ejecuciones. El programa compara diez controles con seis grupos, de PR de esta sesión del 18/12 con pruebas de integración y de backend, y los tres primeros con diez grupos. Se incluye el tiempo de cola desde la creación del flujo y, si lo hubo, el de reintento. La duración del grupo más lento se mide en su máquina. El tiempo del CI llega hasta el final del último trabajo. Estos tiempos ya están incluidos en la duración de cada entrega.

| Grupos | Muestra | Mediana hasta la última prueba del visor | Mediana hasta el fin del CI con éxito |
| --- | ---: | ---: | ---: |
| 6 | 10, de ellas 7 correctas | 12 min 25 s (12 min 26 s en las 7 correctas) | 12 min 36 s |
| 10 | 4 correctas, una en dos intentos | 9 min 31 s | 9 min 49 s |

La mediana del CI baja 2 min 47 s en esta muestra pequeña. Las dos primeras ejecuciones con diez grupos terminaron en 9 min 55 s y 9 min 43 s. La [tercera](https://github.com/ebotiab/Oniel/actions/runs/50315983788) tardó 19 min desde el primer arranque. Una prueba móvil que abre cuatro fichas de Extremadura agotó los 60 s en el [grupo 7](https://github.com/ebotiab/Oniel/actions/runs/50315983788/job/155206233655). Se repitió solo el trabajo fallido y pasó con la misma versión y los mismos controles. El registro incluye la espera y el reintento. La [cuarta ejecución](https://github.com/ebotiab/Oniel/actions/runs/50323916422) terminó en 9 min 16 s con los diez grupos a la primera. La columna del grupo más largo recoge la duración en máquina de los trabajos que GitHub devuelve al final.

La ocupación de las máquinas, las pruebas de backend y los cambios de datos influyen en el tiempo total. Estas mediciones se usan dentro de cada entrega completa, sin descontarlas una segunda vez en la previsión.
