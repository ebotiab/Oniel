"""Una línea puede recorrer en sentido inverso un acceso ya representado."""

import json

import pytest
from conftest import DATA_DIR, database_url_for_tests, requires_db
from pydantic import ValidationError

from oniel.db.pool import connect
from oniel.gtfs.importer import load_line_model
from oniel.network.build import build_network
from oniel.network.spec import NetworkSpec
from oniel.sim.passes import StopCall, resolve_passes
from oniel.validate import loaded_line


def test_el_tramo_inverso_conserva_el_identificador_y_usa_kilometros_locales() -> None:
    raw = json.loads((DATA_DIR / "curated/barcelona-sants-franca.json").read_bytes())
    raw["nodes"][1]["segment_reversed"] = True
    built = build_network(NetworkSpec.model_validate(raw), DATA_DIR)
    line = loaded_line(built)
    first, second = line.segments[:2]
    assert first.id == "barcelona-girona-portbou:barcelona-passeig-de-gracia:barcelona-sants"
    assert first.km_from == 0 < first.km_to == second.km_from
    assert not first.same_direction
    assert second.same_direction
    assert built.segments[0].coords[-1] == built.segments[1].coords[0]
    raw["nodes"][3]["segment_reversed"] = True
    with pytest.raises(ValidationError, match="solo se puede invertir un tramo compartido"):
        NetworkSpec.model_validate(raw)


@requires_db
@pytest.mark.asyncio
async def test_ambos_sentidos_del_acceso_siguen_la_geometria_del_titular() -> None:
    dsn = database_url_for_tests()
    assert dsn
    async with connect(dsn) as conn, conn.transaction():
        await conn.execute("""
        CREATE TEMP TABLE nodes (id text, name text, lon double precision, lat double precision);
        CREATE TEMP TABLE line_nodes (line_id text, node_id text, km numeric, seq int);
        CREATE TEMP TABLE lines (id text, shared_segment_ids text[]);
        CREATE TEMP TABLE segments (id text,line_id text,from_node_id text,to_node_id text);
        INSERT INTO nodes VALUES ('a','A',1,41),('x','X',1.1,41),('b','B',1.2,41);
        INSERT INTO lines VALUES ('owner','{}'), ('local',ARRAY['owner:x:a']);
        INSERT INTO line_nodes VALUES ('local','b',20,3), ('local','a',0,1), ('local','x',10,2),
                                      ('owner','x',50,1), ('owner','a',60,2);
        INSERT INTO segments VALUES ('local:x:b','local','x','b'), ('owner:x:a','owner','x','a');
        """)
        nodes, segments = await load_line_model(conn, "local")
        assert [(s.id, s.km_from, s.km_to, s.same_direction) for s in segments] == [
            ("owner:x:a", 0, 10, False),
            ("local:x:b", 10, 20, True),
        ]
        for start, end, increasing in [("a", "b", True), ("b", "a", False)]:
            calls = [
                StopCall(1, start, start, 0, 0, node_id=start),
                StopCall(3, end, end, 1200, 1200, node_id=end),
            ]
            passes, status = resolve_passes(calls, nodes, segments)
            assert status == "completa"
            assert len(passes) == 2
            assert {p.segment_id: p.km_increasing for p in passes} == {
                "owner:x:a": not increasing,
                "local:x:b": increasing,
            }
            assert sorted(
                (p.enter_s, p.exit_s)
                for p in passes
                if p.enter_s is not None and p.exit_s is not None
            ) == [(0, 600), (600, 1200)]

            unknown = StopCall(2, "?", "Sin situar", 600, 600)
            uncertain, status = resolve_passes([calls[0], unknown, calls[1]], nodes, segments)
            assert status == "parcial"
            assert {p.segment_id: p.km_increasing for p in uncertain} == {
                p.segment_id: p.km_increasing for p in passes
            }
            assert all(
                p.kind == "indeterminado" and p.enter_s is None and p.exit_s is None
                for p in uncertain
            )
