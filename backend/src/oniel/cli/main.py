"""oniel-data: importación, validación y exportación de datos. Separada de la API."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import logfire
import typer

from oniel.db.pool import connect
from oniel.observability import configure_logfire
from oniel.settings import get_settings

if TYPE_CHECKING:
    from oniel.network.spec import FeedSpec, TripChange

app = typer.Typer(
    help="Datos de Oniel: base de datos, importaciones, validación y exportación.",
    no_args_is_help=True,
)
db_app = typer.Typer(help="Esquema de la base de datos.", no_args_is_help=True)
import_app = typer.Typer(help="Importaciones repetibles.", no_args_is_help=True)
export_app = typer.Typer(help="Exportaciones.", no_args_is_help=True)
refresh_app = typer.Typer(help="Refresco de los ficheros de horarios.", no_args_is_help=True)
app.add_typer(db_app, name="db")
app.add_typer(import_app, name="import")
app.add_typer(export_app, name="export")
obs_app = typer.Typer(
    help="Estado de producción según las trazas de Logfire (solo lectura).", no_args_is_help=True
)
app.add_typer(refresh_app, name="refresh")
app.add_typer(obs_app, name="obs")

settings = get_settings()
CURATED = settings.data_dir / "curated"
#: Líneas cargadas, en el orden en que se importan (la primera define los nodos compartidos).
SPECS_DEFAULT = [CURATED / f"{line_id}.json" for line_id in settings.line_ids]
SOURCES_DEFAULT = CURATED / "sources.json"
ANNOTATIONS_DEFAULT = CURATED / "anotaciones.json"
SNAPSHOT_DEFAULT = settings.data_dir.parent.parent / "frontend" / "public" / "data"
DOCS_DEFAULT = settings.data_dir.parent.parent / "docs" / "datos.md"
#: Fuente de horarios que `refresh gtfs` sabe descargar sin sesión iniciada.
REFRESH_SOURCE_DEFAULT = "renfe-gtfs-av-ld-md"

SpecsOption = Annotated[
    list[Path] | None,
    typer.Option(
        "--spec", help="Especificación curada de una línea (repetible); por defecto, todas"
    ),
]


def _run[T](fn: Callable[..., Coroutine[Any, Any, T]], *args: Any, **kwargs: Any) -> T:
    configure_logfire("oniel-data", settings)
    return asyncio.run(fn(*args, **kwargs))


def _echo_json(payload: Any) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def _specs(spec: list[Path] | None) -> list[Path]:
    return spec or SPECS_DEFAULT


def _declared_feeds(sources: Path = SOURCES_DEFAULT) -> list[FeedSpec]:
    """Ficheros de horarios declarados en sources.json (clave ``feeds``), del más antiguo al más reciente."""
    from oniel.network.spec import load_feeds

    return load_feeds(sources)


@db_app.command("migrate")
def db_migrate(
    before_import: Annotated[
        bool,
        typer.Option(
            "--before-import",
            help="Preparar solo los cambios compatibles con la API anterior antes de la carga",
        ),
    ] = False,
) -> None:
    """Aplica las migraciones pendientes."""
    from oniel.db.migrate import migrate, prepare_for_import

    async def go() -> list[str]:
        async with connect(settings.database_url) as conn:
            return await prepare_for_import(conn) if before_import else await migrate(conn)

    applied = _run(go)
    empty = "ninguna por anticipado" if before_import else "ninguna (al día)"
    typer.echo(f"Migraciones aplicadas: {applied or empty}")


@db_app.command("reset")
def db_reset(
    yes: Annotated[bool, typer.Option("--yes", help="No pedir confirmación")] = False,
) -> None:
    """Borra todo el esquema y vuelve a migrar (solo desarrollo)."""
    from oniel.db.migrate import drop_everything, migrate

    if not yes:
        typer.confirm(
            f"Esto borra todas las tablas de {settings.database_url}. ¿Seguir?", abort=True
        )

    async def go() -> list[str]:
        async with connect(settings.database_url) as conn:
            await drop_everything(conn)
            return await migrate(conn)

    typer.echo(f"Esquema recreado; migraciones: {_run(go)}")


@import_app.command("network")
def import_network_cmd(
    spec: SpecsOption = None,
    sources: Annotated[Path, typer.Option(help="Registro de fuentes")] = SOURCES_DEFAULT,
) -> None:
    """Importa (o reimporta) la red de una o varias líneas."""
    from oniel.network.importer import import_network

    async def go() -> list[dict[str, Any]]:
        async with connect(settings.database_url) as conn:
            return [
                await import_network(conn, path, sources, settings.data_dir)
                for path in _specs(spec)
            ]

    _echo_json(_run(go))


@import_app.command("annotations")
def import_annotations_cmd(
    file: Annotated[
        Path, typer.Option(help="Fichero curado de anotaciones de red")
    ] = ANNOTATIONS_DEFAULT,
    sources: Annotated[Path, typer.Option(help="Registro de fuentes")] = SOURCES_DEFAULT,
) -> None:
    """Importa (o reimporta) las anotaciones de red (interrupciones del servicio); la red tiene que estar cargada."""
    from oniel.network.annotations import import_annotations

    async def go() -> dict[str, Any]:
        async with connect(settings.database_url) as conn:
            return await import_annotations(conn, file, sources, settings.data_dir)

    _echo_json(_run(go))


@import_app.command("gtfs")
def import_gtfs_cmd(
    feed: Annotated[
        Path | None,
        typer.Option(help="Fichero GTFS (zip); por defecto, todos los declarados en sources.json"),
    ] = None,
    spec: SpecsOption = None,
    source_id: Annotated[
        str, typer.Option(help="Id de la fuente en sources.json (con --feed)")
    ] = "renfe-gtfs-av-ld-md",
    operator_id: Annotated[str, typer.Option(help="Id del operador (con --feed)")] = "renfe",
    retrieved_on: Annotated[
        str | None,
        typer.Option(
            help="Día de descarga, AAAA-MM-DD (con --feed); por defecto, el del nombre del fichero"
        ),
    ] = None,
) -> None:
    """Importa ficheros GTFS como conjuntos de datos: cada uno se crea o, si ya está, se rehace.

    El conjunto se reconoce por el SHA-256 del fichero, así que repetir la orden no duplica nada e
    importar un fichero nuevo conserva los anteriores.
    """
    from oniel.gtfs.importer import import_gtfs

    async def go() -> list[dict[str, Any]]:
        async with connect(settings.database_url) as conn:
            if feed is not None:
                return [
                    await import_gtfs(
                        conn,
                        feed,
                        _specs(spec),
                        source_id=source_id,
                        operator_id=operator_id,
                        retrieved_on=dt.date.fromisoformat(retrieved_on) if retrieved_on else None,
                        data_dir=settings.data_dir,
                    )
                ]
            return [
                await import_gtfs(
                    conn,
                    settings.data_dir / f.file,
                    _specs(spec),
                    source_id=f.source_id,
                    operator_id=f.operator_id,
                    retrieved_on=f.retrieved_on,
                    data_dir=settings.data_dir,
                    product=f.product,
                    stop_id_prefix=f.stop_id_prefix,
                    stop_id_aliases=f.stop_id_aliases,
                    names_stops=f.names_stops,
                    train_number_field=f.train_number_field,
                    trip_changes=f.trip_changes,
                    active_from=f.active_from,
                )
                for f in _declared_feeds()
            ]

    _echo_json(_run(go))


@import_app.command("all")
def import_all_cmd(
    if_changed: Annotated[
        bool,
        typer.Option(
            "--if-changed",
            help="Saltar la importación si los datos y el código no han cambiado desde la última",
        ),
    ] = False,
    snapshot: Annotated[
        bool,
        typer.Option(
            help="Exportar al final la instantánea estática del visor; el arranque de la API "
            "en producción lo evita con --no-snapshot, porque allí nadie la lee",
        ),
    ] = True,
) -> None:
    """Migra, importa la red, las anotaciones y cada fichero de horarios declarado y exporta la instantánea."""
    from oniel.importing import run_import_all

    async def go() -> dict[str, Any]:
        async with connect(settings.database_url) as conn:
            return await run_import_all(
                conn,
                specs=SPECS_DEFAULT,
                sources=SOURCES_DEFAULT,
                feeds=_declared_feeds(),
                data_dir=settings.data_dir,
                snapshot_dir=SNAPSHOT_DEFAULT if snapshot else None,
                annotations=ANNOTATIONS_DEFAULT,
                if_changed=if_changed,
            )

    _echo_json(_run(go))


@app.command("validate")
def validate_cmd(
    spec: SpecsOption = None,
    feed: Annotated[
        Path | None,
        typer.Option(help="Fichero GTFS (zip); por defecto, todos los declarados en sources.json"),
    ] = None,
    annotations: Annotated[
        Path, typer.Option(help="Fichero curado de anotaciones de red")
    ] = ANNOTATIONS_DEFAULT,
    sources: Annotated[Path, typer.Option(help="Registro de fuentes")] = SOURCES_DEFAULT,
) -> None:
    """Comprueba la red, la resolución de los horarios y las anotaciones sin tocar la base de datos."""
    from oniel.validate import (
        ValidationLine,
        unused_route_overrides,
        validate_annotations,
        validate_attributes,
        validate_connections,
        validate_feed,
        validate_operators,
        validate_products,
        validate_turns,
        validate_zones,
    )

    # Las demás líneas configuradas se cargan como contexto aunque solo se valide una: una
    # parada puede ser salida hacia otra línea y medir la distancia por ella.
    paths = _specs(spec)
    all_paths = dict.fromkeys(path.resolve() for path in [*SPECS_DEFAULT, *paths])
    by_path = {path: ValidationLine(path, settings.data_dir) for path in all_paths}
    context = list(by_path.values())
    selected = [by_path[path.resolve()] for path in paths]
    feeds: list[tuple[Path, str | None, dict[str, str], str, list[TripChange], dt.date | None]] = (
        [(feed, None, {}, "trip_short_name", [], None)]
        if feed
        else [
            (
                settings.data_dir / f.file,
                f.stop_id_prefix,
                f.stop_id_aliases,
                f.train_number_field,
                f.trip_changes,
                f.active_from,
            )
            for f in _declared_feeds(sources)
        ]
    )
    # Los atributos de tramo van primero: si una línea no se puede construir por ellos, se dice
    # como problema y no se sigue con los horarios.
    attributes = validate_attributes(context, sources, settings.data_dir)
    if attributes["problems"]:
        _echo_json([attributes])
        raise typer.Exit(code=1)
    from oniel.gtfs.regional import RegionalFiles

    reports = []
    summaries = {}
    regional_files = RegionalFiles()
    for feed_path, prefix, aliases, number_field, trip_changes, active_from in feeds:
        line_reports, summary = validate_feed(
            selected,
            context,
            feed_path,
            stop_id_prefix=prefix,
            stop_id_aliases=aliases,
            train_number_field=number_field,
            trip_changes=trip_changes,
            active_from=active_from,
            require_rules=False,
            regional_files=regional_files,
        )
        reports.extend(line_reports)
        summaries[feed_path.resolve()] = summary
    # Cada regla de recorrido tiene que encajar con algún viaje de alguno de los ficheros.
    reports.append(
        {"route_overrides": "todos los ficheros", "problems": unused_route_overrides(reports)}
    )
    # Las anotaciones se contrastan con todas las líneas configuradas, se valide una o todas.
    reports.append(validate_annotations(annotations, sources, context, settings.data_dir))
    # Los operadores y sus ficheros de horarios también se contrastan con todas las líneas.
    reports.append(validate_operators(context, sources, settings.data_dir, summaries=summaries))
    # La zona en la que el visor lista cada línea tiene que estar en el registro.
    reports.append(validate_zones(context, settings.data_dir))
    # En cada bifurcación tiene que saberse de qué lado sale cada tramo: de ahí sale la regla de giro.
    reports.append(validate_turns(context, settings.data_dir))
    # Las descripciones nombran los trenes con los rótulos de los ficheros vigentes.
    reports.append(
        validate_products(context, _declared_feeds(sources), settings.data_dir, summaries=summaries)
    )
    # Las conexiones a trazos se declaran en sus dos extremos y los nodos compartidos no hablan
    # desde una sola línea.
    reports.append(validate_connections(context, settings.data_dir))
    reports.append(attributes)
    _echo_json(reports)
    if any(r["problems"] for r in reports):
        raise typer.Exit(code=1)


@export_app.command("snapshot")
def export_snapshot_cmd(
    out: Annotated[Path, typer.Option(help="Carpeta de salida")] = SNAPSHOT_DEFAULT,
    date: Annotated[str | None, typer.Option(help="Día de servicio (AAAA-MM-DD)")] = None,
) -> None:
    """Exporta red y servicios a JSON estático para el visor."""
    from oniel.export.snapshot import export_snapshot

    async def go() -> dict[str, Any]:
        async with (
            connect(settings.database_url) as conn,
            conn.transaction(isolation="repeatable_read", readonly=True),
        ):
            return await export_snapshot(conn, out, dt.date.fromisoformat(date) if date else None)

    _echo_json(_run(go))


@refresh_app.command("gtfs")
def refresh_gtfs_cmd(
    source: Annotated[
        str, typer.Option(help="Fuente de sources.json que se refresca")
    ] = REFRESH_SOURCE_DEFAULT,
    file: Annotated[
        Path | None,
        typer.Option(help="Fichero ya descargado (zip); por defecto se descarga el publicado"),
    ] = None,
    date: Annotated[
        str | None, typer.Option(help="Día de descarga (AAAA-MM-DD); por defecto, hoy")
    ] = None,
    window_days: Annotated[
        int, typer.Option(help="Días, desde hoy, en los que se comparan los trenes")
    ] = 28,
    max_age_days: Annotated[
        int,
        typer.Option(
            help="Días a partir de los cuales el fichero cargado se releva aunque no cambie"
        ),
    ] = 28,
    any_change: Annotated[
        bool,
        typer.Option(
            "--any-change", help="Declararlo con que el contenido sea otro, sin comparar trenes"
        ),
    ] = False,
) -> None:
    """Descarga el fichero publicado de una fuente y, si cambian los trenes de las líneas cargadas, lo declara.

    También lo declara si los trenes son los mismos pero el fichero cargado ya es viejo.

    No toca la base de datos. Imprime qué ha hecho; si `changed` es verdadero, faltan `validate`
    e `import all`.
    """
    import tempfile

    from oniel.gtfs.refresh import download_feed, refresh_source
    from oniel.network.spec import load_sources

    today = dt.date.fromisoformat(date) if date else dt.datetime.now(dt.UTC).date()
    with tempfile.TemporaryDirectory() as tmp:
        published: dt.date | None = None
        downloaded = file
        if downloaded is None:
            url = next((s.url for s in load_sources(SOURCES_DEFAULT) if s.id == source), None)
            if url is None:
                raise typer.BadParameter(f"la fuente {source} no está registrada o no tiene URL")
            downloaded = Path(tmp) / "descarga.zip"
            published = download_feed(url, downloaded)
        result = refresh_source(
            downloaded,
            source_id=source,
            sources_path=SOURCES_DEFAULT,
            data_dir=settings.data_dir,
            today=today,
            published_on=published,
            docs_path=DOCS_DEFAULT if DOCS_DEFAULT.exists() else None,
            spec_paths=[] if any_change else SPECS_DEFAULT,
            window_days=window_days,
            max_age_days=max_age_days,
        )
    _echo_json(result.as_json())


@refresh_app.command("expiring")
def refresh_expiring_cmd(
    days: Annotated[int, typer.Option(help="Días de margen antes del fin de la validez")] = 21,
    exclude: Annotated[
        list[str] | None,
        typer.Option(help="Fuente que se refresca sola y no hay que recordar (repetible)"),
    ] = None,
    date: Annotated[str | None, typer.Option(help="Día de referencia; por defecto, hoy")] = None,
) -> None:
    """Lista los ficheros vigentes cuya validez termina pronto: los que hay que descargar a mano."""
    from oniel.gtfs.refresh import expiring_feeds

    today = dt.date.fromisoformat(date) if date else dt.datetime.now(dt.UTC).date()
    _echo_json(
        expiring_feeds(
            SOURCES_DEFAULT,
            settings.data_dir,
            today=today,
            days=days,
            exclude=frozenset(exclude or [REFRESH_SOURCE_DEFAULT]),
        )
    )


@refresh_app.command("summary")
def refresh_summary_cmd(
    result: Annotated[Path, typer.Option(help="Salida de `refresh gtfs` (JSON)")],
    report: Annotated[Path, typer.Option(help="Salida de `import all` (JSON)")],
    snapshot: Annotated[Path, typer.Option(help="Instantánea exportada")] = SNAPSHOT_DEFAULT,
) -> None:
    """Escribe la descripción de la PR de un refresco: validez, viajes por línea y pasos por tramo."""
    from oniel.gtfs.refresh import pr_body

    typer.echo(
        pr_body(
            json.loads(result.read_text(encoding="utf-8")),
            json.loads(report.read_text(encoding="utf-8")),
            snapshot,
        ),
        nl=False,
    )


@app.command("sources")
def sources_cmd() -> None:
    """Lista las fuentes registradas con licencia y fecha."""
    from oniel.network.spec import load_sources

    for s in load_sources(SOURCES_DEFAULT):
        typer.echo(
            f"- {s.id}: {s.name}\n    {s.publisher} · {s.license} · {s.retrieved_on}\n    {s.url}"
        )


def _obs_since(desde: str | None) -> dt.datetime | None:
    if desde is None:
        return None
    try:
        moment = dt.datetime.fromisoformat(desde)
    except ValueError as exc:
        raise typer.BadParameter(
            f"{desde!r} no es una fecha ISO (por ejemplo 2026-11-12T15:00:00Z)",
            param_hint="--desde",
        ) from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=dt.UTC)


@obs_app.command("estado")
def obs_estado_cmd(
    verificar: Annotated[
        bool,
        typer.Option(
            "--verificar", help="Verificación estricta con --commit: éxito 0, fallo 1, imposible 2"
        ),
    ] = False,
    commit: Annotated[
        str | None,
        typer.Option(help="Commit que se espera desplegado; si no lo está, termina con código 1"),
    ] = None,
    esperar: Annotated[
        int,
        typer.Option(help="Con --commit: minutos que esperar, consultando cada 30 s, a que entre"),
    ] = 0,
    desde: Annotated[
        str | None,
        typer.Option(help="Errores y respuestas desde esta fecha ISO; por defecto, el despliegue"),
    ] = None,
    dias: Annotated[int, typer.Option(help="Ventana en la que se buscan versiones")] = 7,
    entorno: Annotated[
        str, typer.Option(help="Entorno de las trazas: production (Render) o local")
    ] = "production",
    como_json: Annotated[bool, typer.Option("--json", help="Salida en JSON")] = False,
) -> None:
    """Qué commit corre en producción y desde cuándo, la última importación, los errores y las rutas lentas."""
    from oniel import obs

    if verificar:
        result = obs.Verification(commit or "", entorno)
        if not commit or desde is not None:
            result.reason = "invalid_arguments"
            result.message = (
                "--verificar requiere --commit y no admite --desde; usa --dias para la ventana."
            )
        elif (token := obs.read_token()) is None:
            result.reason = "missing_token"
            result.message = obs.NO_TOKEN_MESSAGE
        else:
            reader = obs.LogfireReader(token)
            try:
                result = obs.verify_deployment(
                    reader,
                    commit,
                    environment=entorno,
                    window_days=dias,
                    timeout_s=esperar * 60,
                )
            finally:
                reader.close()
        typer.echo(result.to_json() if como_json else result.to_text(), nl=como_json)
        raise typer.Exit(result.exit_code)

    token = obs.read_token()
    if token is None:
        typer.echo(obs.NO_TOKEN_MESSAGE)
        return
    reader = obs.LogfireReader(token)
    since = _obs_since(desde)

    def fetch() -> obs.Status:
        return obs.production_status(reader, window_days=dias, since=since, environment=entorno)

    try:
        if commit and esperar > 0:
            status = obs.wait_for_commit(fetch, commit, timeout_s=esperar * 60)
        else:
            status = fetch()
    except obs.LogfireError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    finally:
        reader.close()
    typer.echo(
        status.to_json()
        if como_json
        else obs.format_status(status, commit=commit, window_days=dias),
        nl=como_json,
    )
    if commit and not obs.commit_deployed(status, commit):
        raise typer.Exit(1)


@obs_app.command("consulta")
def obs_consulta_cmd(
    sql: Annotated[
        str,
        typer.Argument(help="Consulta SQL sobre `records` (trazas) o `metrics` de Logfire"),
    ],
    horas: Annotated[float, typer.Option(help="Cuántas horas atrás mirar")] = 24.0,
    limite: Annotated[int, typer.Option(help="Máximo de filas")] = 200,
    entorno: Annotated[
        str,
        typer.Option(help="Entorno: production (Render), local o «todos» para no filtrar"),
    ] = "production",
    como_json: Annotated[bool, typer.Option("--json", help="Salida en JSON, no en CSV")] = False,
) -> None:
    """Ejecuta una consulta SQL de solo lectura sobre las trazas o las métricas y la imprime en CSV."""
    from oniel import obs

    token = obs.read_token()
    if token is None:
        typer.echo(obs.NO_TOKEN_MESSAGE)
        return
    reader = obs.LogfireReader(token)
    try:
        rows = reader.query(
            sql,
            since=dt.datetime.now(dt.UTC) - dt.timedelta(hours=horas),
            limit=limite,
            environment=None if entorno == obs.ALL_ENVIRONMENTS else entorno,
        )
    except obs.LogfireError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    finally:
        reader.close()
    if como_json:
        _echo_json(rows)
    else:
        typer.echo(obs.rows_to_csv(rows), nl=False)


@app.command("logfire-test")
def logfire_test_cmd() -> None:
    """Envía una traza de prueba a Logfire (si hay token)."""
    configure_logfire("oniel-data", settings)
    with logfire.span("oniel logfire test"):
        logfire.info("Traza de prueba desde oniel-data", environment=settings.environment)
    logfire.force_flush()
    typer.echo("Traza enviada (si había token configurado).")


if __name__ == "__main__":
    app()
