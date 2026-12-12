"""Profile strings: grammar, canonical form and errors (specs/behaviors/determinism.md#grammar), and named
profiles as dated entries (specs/behaviors/determinism.md#dated-entries).

The grammar tests use a registry of their own, with made-up factors.
"""
from decimal import Decimal

import pytest

from null_island import profiles
from null_island.profiles import Factor, Setting

FAKE = {
    "dwell-scatter": Factor("dwell-scatter", (
        Setting("scale", "decimal", "1", Decimal(0), Decimal(10)),
        Setting("mode", "word", "even", words=("even", "peak")),
    )),
    "signal-delays": Factor("signal-delays", (Setting("count", "integer", "3", Decimal(0), Decimal(100)),)),
    "breakdowns": Factor("breakdowns"),
}


def parse(text):
    return profiles.parse(text, FAKE)


def test_the_registry_and_the_named_profiles():
    assert list(profiles.FACTORS) == ["dwell-scatter"]
    assert sorted(profiles.NAMED) == ["baseline", "realistic"] and profiles.DEFAULT == "realistic"
    p = profiles.parse("baseline")
    assert p is profiles.BASELINE and p.canonical == "baseline" and p.factors == () and p.entries == ()
    r = profiles.parse("realistic")
    assert r is profiles.REALISTIC and profiles.default() is r and r.pinned_seed == 0
    assert r.entries == (profiles.Entry("dwell-scatter", (), "2026-12-13", None),)
    assert r.factors == (("dwell-scatter", ()),)


def test_the_real_factor_parses():
    assert profiles.parse("dwell-scatter").canonical == "dwell-scatter"
    assert profiles.parse("dwell-scatter:scale=1.0").canonical == "dwell-scatter"
    assert profiles.parse("dwell-scatter:scale=0.50:seed=07").canonical == "dwell-scatter:scale=0.5:seed=7"
    # A custom profile carries no dates: on for all time.
    assert profiles.parse("dwell-scatter").entries == (profiles.Entry("dwell-scatter", ()),)
    for text in ("dwell-scatter:scale=2.01", "dwell-scatter:scale=-0.5", "dwell-scatter:start=20261213"):
        with pytest.raises(profiles.BadProfile):
            profiles.parse(text)
    for text in ("signal-delays,dwell-scatter", "storm"):
        with pytest.raises(profiles.UnknownName) as e:
            profiles.parse(text)
        assert e.value.name == text.split(",")[0]


def test_an_entry_applies_on_service_dates_in_start_to_end():
    e = profiles.Entry("dwell-scatter", (), "2026-12-13", "2027-01-01")
    assert [e.applies(d) for d in ("2026-12-12", "2026-12-13", "2026-12-31", "2027-01-01")] == [
        False, True, True, False]
    assert profiles.Entry("dwell-scatter").applies("1970-01-01") and profiles.Entry("dwell-scatter").applies("2099-12-31")
    assert profiles.Entry("dwell-scatter", (), None, "2027-01-01").applies("2026-01-01")


E = profiles.Entry


@pytest.mark.parametrize("entries", [
    (E("dwell-scatter", (), "2026-12-13"), E("dwell-scatter", (("scale", "2"),), "2027-01-01")),   # first has no end
    (E("dwell-scatter", (), "2026-12-13", "2027-02-01"), E("dwell-scatter", (("scale", "2"),), "2027-01-01")),
    (E("dwell-scatter", (), None, "2027-01-01"), E("dwell-scatter", (("scale", "2"),))),            # second has no start
    (E("dwell-scatter", (), "2027-01-01", "2026-12-13"),),                                           # start after end
    (E("dwell-scatter", (), "2027-01-01", "2027-01-01"),),                                           # empty
    (E("dwell-scatter", (("scale", "2"),), "2027-01-01"), E("dwell-scatter", (), "2026-12-13", "2027-01-01")),
    (E("storm", (), "2026-12-13"),),
    (E("dwell-scatter", (("scale", "1"),), "2026-12-13"),),        # a default is left out
    (E("dwell-scatter", (("scale", "2.0"),), "2026-12-13"),),      # not canonical
    (E("dwell-scatter", (("scale", "3"),), "2026-12-13"),),        # out of range
    (E("dwell-scatter", (("seed", "3"),), "2026-12-13"),),         # a named profile pins its seed, not a factor's
    (E("dwell-scatter", (), "2026-13-01"),),
    (E("dwell-scatter", (), "20261213"),),
])
def test_bad_definitions_do_not_load(entries):
    with pytest.raises((profiles.BadProfile, ValueError)):
        profiles.named("test", entries)


def test_good_definitions_load():
    p = profiles.named("test", (
        E("dwell-scatter", (), "2026-12-13", "2027-01-01"),
        E("dwell-scatter", (("scale", "1.5"),), "2027-01-01", "2027-02-01"),
        E("dwell-scatter", (), "2027-03-01"),
    ))
    assert p.canonical == "test" and len(p.entries) == 3


def test_canonical_form_is_order_insensitive():
    a = parse("signal-delays,dwell-scatter")
    b = parse("dwell-scatter,signal-delays")
    assert a == b and a.canonical == "dwell-scatter,signal-delays" and a.pinned_seed == 0
    assert parse("signal-delays,breakdowns,dwell-scatter").canonical == "breakdowns,dwell-scatter,signal-delays"


def test_canonical_settings():
    assert parse("dwell-scatter:scale=1.50:mode=peak").canonical == "dwell-scatter:mode=peak:scale=1.5"
    assert parse("dwell-scatter:mode=peak:scale=1.5") == parse("dwell-scatter:scale=1.50:mode=peak")
    # A setting equal to its default is left out.
    assert parse("dwell-scatter:scale=1.000:mode=even").canonical == "dwell-scatter"
    assert parse("signal-delays:count=003").canonical == "signal-delays"
    assert parse("signal-delays:count=007").canonical == "signal-delays:count=7"
    for text, want in (("0.250", "0.25"), ("2.0", "2"), ("00.5", "0.5"), ("10", "10"), ("0.0", "0"), ("0", "0")):
        assert parse(f"dwell-scatter:scale={text}").canonical == f"dwell-scatter:scale={want}", text
    # seed has no default and is kept, written without leading zeros.
    p = parse("breakdowns:seed=007,dwell-scatter:seed=0")
    assert p.canonical == "breakdowns:seed=7,dwell-scatter:seed=0"


def test_factor_seed_override():
    p = parse("breakdowns:seed=7,dwell-scatter")
    assert p.factor_seed("breakdowns", 42) == 7
    assert p.factor_seed("dwell-scatter", 42) == 42
    assert parse("breakdowns:seed=4294967295").factor_seed("breakdowns", 0) == 4294967295


@pytest.mark.parametrize("text", [
    "", ",", "dwell-scatter,", ",dwell-scatter", "dwell-scatter,,breakdowns",
    "Baseline", "BASELINE", "base line", "baseline ", "dwell_scatter", "dwell-scatter;breakdowns",
    "-dwell", "dwell-", "dwell--scatter", "1dwell", "a" * 33, "é",
    "baseline,dwell-scatter", "dwell-scatter,baseline", "baseline:seed=1",
    "dwell-scatter,dwell-scatter", "breakdowns:seed=1:seed=2",
    "dwell-scatter:scale", "dwell-scatter:scale=", "dwell-scatter:=1", "dwell-scatter:scale=1=2",
    "dwell-scatter:Scale=1", "dwell-scatter:scale=" + "1" * 33, "dwell-scatter:speed=1",
    "dwell-scatter:scale=11", "dwell-scatter:scale=-1", "dwell-scatter:scale=x", "dwell-scatter:scale=1.",
    "dwell-scatter:scale=.5", "dwell-scatter:mode=odd", "signal-delays:count=1.5", "signal-delays:count=101",
    "breakdowns:seed=-1", "breakdowns:seed=4294967296", "breakdowns:seed=x",
])
def test_bad_strings(text):
    with pytest.raises(profiles.BadProfile):
        parse(text)


def test_unknown_names():
    for text, name in (("storm", "storm"), ("dwell-scatter,storm", "storm"), ("storm:seed=1", "storm")):
        with pytest.raises(profiles.UnknownName) as e:
            parse(text)
        assert e.value.name == name


def test_length_limit():
    many = {f"f{i:03d}": Factor(f"f{i:03d}") for i in range(100)}
    names = sorted(many)
    ok = ",".join(names[:64])                    # 64 * 4 + 63 = 319 characters
    assert len(ok) > 256
    with pytest.raises(profiles.BadProfile):
        profiles.parse(ok, many)
    fits = ",".join(names[:51])                  # 51 * 4 + 50 = 254
    assert profiles.parse(fits, many).canonical == fits
