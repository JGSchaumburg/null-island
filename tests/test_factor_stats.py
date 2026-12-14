"""tools/factor_stats.py: the day's lateness table a factor's pull request shows its reviewer."""
import importlib.util

import pytest

from conftest import REPO

spec = importlib.util.spec_from_file_location("factor_stats", REPO / "tools/factor_stats.py")
factor_stats = importlib.util.module_from_spec(spec)
spec.loader.exec_module(factor_stats)


def rows(text):
    lines = [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| Mode")]
    return {(c[0], c[1]): c for c in ([x.strip() for x in line.strip("|").split("|")] for line in lines)}


def test_realistic_against_baseline(capsys):
    assert factor_stats.main(["--root", str(REPO)]) == 0
    got = rows(capsys.readouterr().out)
    assert set(got) == {(m, p) for m in ("subway", "rail", "bus") for p in ("realistic", "baseline")}
    for mode in ("subway", "rail", "bus"):
        base = got[(mode, "baseline")]
        assert base[4:7] == ["0 s", "0 s", "0 s"] and base[7] == "100%", "baseline runs exactly on schedule"
        if mode != "bus":
            assert got[(mode, "realistic")][2:4] == base[2:4], "the same trips and stop events"
    # On 2027-03-01 realistic is dwell scatter, the route 7 afternoon congestion and the route 3 midday
    # operator shortage (specs/behaviors/disruption.md): a second more on the bus mean, five route 3 trips
    # (55 stop events) not run, rail and subway unchanged. The bus counts include routes 9, 10 and 11.
    assert got[("bus", "realistic")][2:4] == ["1,777", "20,965"] and got[("bus", "baseline")][2:4] == ["1,782", "21,020"]
    assert got[("bus", "realistic")][4:8] == ["38 s", "113 s", "215 s", "78%"]
    assert got[("bus", "realistic")][-2:] == ["5", "0"], "trips cancelled and stops skipped"
    assert got[("subway", "realistic")][4:8] == ["11 s", "30 s", "48 s", "100%"]


def test_dwell_scatter_alone(capsys):
    assert factor_stats.main(["--root", str(REPO), "--profile", "dwell-scatter"]) == 0
    got = rows(capsys.readouterr().out)
    # The envelope in specs/behaviors/dwell-scatter.md#expected-envelope, seed 0.
    assert got[("bus", "dwell-scatter")][4:8] == ["37 s", "110 s", "215 s", "79%"]
    assert got[("subway", "dwell-scatter")][4:8] == ["11 s", "30 s", "48 s", "100%"]


def test_a_factor_may_add_columns(monkeypatch):
    from null_island import dwell_scatter, profiles, realtime, schedule, world
    monkeypatch.setattr(dwell_scatter, "day_stats", lambda runs: {"Long dwells": sum(
        1 for r in runs for i in range(1, len(r.late) - 1) if r.late[i] > r.late[i - 1] + 20)}, raising=False)
    model = realtime.Model(schedule.build(world.load(REPO)))
    out = factor_stats.table(model, [(profiles.REALISTIC, 0), (profiles.BASELINE, 0)],
                             factor_stats.datetime.date(2027, 3, 1).toordinal())
    header = [c.strip() for c in out.splitlines()[0].strip("|").split("|")]
    k = header.index("Long dwells")
    assert header[k:] == ["Long dwells", "Trips cancelled", "Stops skipped"], "in the order of the parts"
    got = rows(out)
    assert int(got[("bus", "realistic")][k]) > 0 and got[("bus", "baseline")][k] == ""


@pytest.mark.parametrize("argv, says", [
    (["--profile", "no-such-factor"], "no named profile or factor called no-such-factor"),
    (["--profile", "dwell-scatter:scale=3"], "must be a decimal from 0 to 2"),
    (["--date", "2000-01-01"], "no service runs on 2000-01-01"),
])
def test_bad_input_is_explained(capsys, argv, says):
    assert factor_stats.main(argv + ["--root", str(REPO)]) == 2
    assert says in capsys.readouterr().err
