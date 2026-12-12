"""The committed world passes, the command reports and exits as the spec says, and the GeoJSON writer is canonical."""
from conftest import ALIGNMENTS, MAP, REPO
from null_island import cli, geojson, validate, world


def test_committed_world_passes():
    problems = validate.run(world.load(REPO))
    assert problems == [], "\n".join(map(str, problems))


def test_reader_reads_every_sheet():
    w = world.load(REPO)
    assert set(w.sheets) == set(world.SHEETS)
    assert all(s.error is None for s in w.sheets.values())
    assert sum(len(w.records(s)) for s in world.SHEETS) > 0


def test_geojson_files_round_trip():
    for rel in (MAP, ALIGNMENTS):
        features, text = geojson.read(REPO / rel)
        assert geojson.dumps(features) == text


def test_numbers_are_plain_decimal():
    assert [geojson.number(x) for x in (0, -0.0, 1.0, 0.00001, -0.04132, 0.1, 12)] == \
        ["0", "0", "1", "0.00001", "-0.04132", "0.1", "12"]


def test_command_passes_on_the_seed(capsys):
    assert cli.main(["validate", "--root", str(REPO)]) == 0
    out = capsys.readouterr().out
    assert "world: PASS" in out


def test_command_fails_with_one_line_per_problem(w, capsys):
    w.edit_record("world/transit/stops/bus-0001.toml", lambda r: r["tags"].update(route_ref="1;4"))
    assert cli.main(["validate", "--root", str(w.root)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert "N7 stop/bus-0001: route_ref is '1;4', the routes that list it say '1;4;5'" in out
    assert out[-1].startswith("world: FAIL, 1 problems (N7)")
