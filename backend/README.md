# Oniel · backend

API FastAPI, CLI de datos (`oniel-data`, Typer) y reglas de simulación. Las instrucciones completas están en el [README raíz](../README.md).

```bash
uv sync
uv run oniel-data import all
uv run uvicorn oniel.api.main:app --reload
uv run pytest
```

Módulos: `oniel.api` (rutas), `oniel.analysis` (trenes por tramo y si la red cargada les ofrece otro camino), `oniel.cli` (importación y validación), `oniel.network` (construcción de la línea, reparto de los atributos de tramo declarados por secciones y anotaciones de red, con las interrupciones del servicio como primer tipo), `oniel.gtfs` (lectura, un tren por número y día, importación y refresco de horarios, un conjunto de datos por fichero), `oniel.sim` (reglas puras de paso y cierre), `oniel.routing` (grafo de todas las líneas, escenarios y recorridos entre dos nodos), `oniel.repo` (consultas asyncpg; `oniel.repo.cache` guarda en memoria lo leído mientras la versión de los datos no cambie), `oniel.export` (instantánea estática: un índice ligero de la red y un fichero por línea), `oniel.observability` (Logfire: las trazas llevan el commit desplegado, y aquí se decide qué no se envía), `oniel.obs` (estado de producción leído de esas trazas, `oniel-data obs`).

## Python en VS Code

Abre la raíz de Oniel, ejecuta `uv sync --locked --project backend` e instala las extensiones recomendadas por el repositorio. La extensión de Astral arranca el ty de `backend/.venv` para navegar, completar código y mostrar diagnósticos. Ruff aplica el formato y ordena los imports. La extensión de Python ejecuta pytest desde `backend/`.

Si ya tenías Oniel abierto con Pylance, recarga la ventana tras sincronizar. En el canal de salida «ty» puedes comprobar la ruta del ejecutable y su versión. En `backend/src/oniel/api/main.py`, «Ir a la definición» sobre `create_pool` debe abrir `oniel/db/pool.py`, y sobre `FastAPI` debe abrir el paquete instalado en el entorno del backend.

Desde la raíz, este comando aplica los mismos diagnósticos a `backend/src` y `backend/tests`. El editor y el CI descubren el mismo `ty.toml`.

```bash
uv run --locked --project backend ty check --error-on-warning
```

El CI también exige mypy estricto y Pyright en modo `standard` para Python 3.13. En una muestra con ty 1.3.0, mypy detectó una función sin anotar y la devolución de `Any` como `str`. Pyright detectó el acceso a una fila de `asyncpg.Connection.fetchrow` sin comprobar antes si era `None`. ty dejó pasar esos casos. La posible sustitución de ambos se sigue en la [incidencia #243](https://github.com/ebotiab/Oniel/issues/243).
