# Coste de calcular los recorridos

Se compara el grafo de [da5a306](https://github.com/ebotiab/Oniel/commit/da5a306e6f481df4c3725e3932056d8991bc8f5b) con el de [5b20cc1](https://github.com/ebotiab/Oniel/commit/5b20cc1f0bb8ec08f35de94bbf03e6821eb0135e). Son los mismos trazados. Se utilizan los 43 casos de paridad del proyecto y seis pares de estaciones, cada uno en ambos sentidos, sin límite de proporción y con 1, 1,5 y 2. Se incluyen los enlaces de Sants y la variante por Vilafranca.

En dos copias del proyecto con esas revisiones, guardar el programa [comparar.py](comparar.py) en una ubicación común e indicar su ruta absoluta en `PROGRAMA`. Ejecutar desde la carpeta `backend` de cada copia. Se usa la misma versión de Python, con las dependencias de pruebas del proyecto.

```sh
uv run --locked python - < "$PROGRAMA" > "$SALIDA"
```

Elegir como salida un archivo distinto en cada ejecución. Desde la carpeta con los dos resultados, comparar las siete primeras columnas. El resumen SHA-256 abarca todos los campos de todos los recorridos en el orden devuelto, con las claves de cada objeto ordenadas. El número de candidatos se mide a la salida de la exploración, antes de agrupar y ordenar las alternativas. El tiempo de CPU se mide en milisegundos dentro del proceso, sin la carga de la red ni la codificación de la respuesta.

```sh
cut -f1-7 antes.tsv > datos-antes.tsv
cut -f1-7 despues.tsv > datos-despues.tsv
cmp datos-antes.tsv datos-despues.tsv
for archivo in antes.tsv despues.tsv
do
  LC_ALL=C awk -F '\t' 'NR>1 {n+=$8; t+=$9} END {print NR-1,n,t}' "$archivo"
done
```

| Medida | [Antes](antes.tsv) | [Después](despues.tsv) |
|---|---:|---:|
| Consultas | 91 | 91 |
| Candidatos | 278.946 | 1.592 |
| CPU total en ms | 30.542,50 | 1.829,23 |

Las 91 huellas coinciden. Los tiempos corresponden a una pasada por versión. Pueden variar con la máquina, la red y la carga. Para la previsión solo cuentan las entregas comprobadas en producción. El resultado de estas consultas locales no se extrapola a la duración de una entrega.
