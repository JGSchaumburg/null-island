"""History is frozen (specs/behaviors/determinism.md#history-is-frozen).

Fixed moments under every named profile, with the SHA-256 of their protobuf feeds as committed digests,
in two groups:

- FROZEN: moments on or before the day they were pinned, grouped by that day. They have happened, so
  they never change. A pull request that changes a named profile adds a dated entry that starts no
  earlier than the day it merges, so every frozen digest still holds. If one must change (a change to
  the world or to a factor's code), that is a change to history: say so in the pull request.
- FORECAST: moments after the day they were pinned. They are expected to change when a named profile
  gains a dated entry that reaches them; the pull request that adds it updates them and says why.
  baseline never gains an entry, so its forecast digests hold like frozen ones. A forecast pin can move
  to FROZEN, under the day it moves, once its moment has passed.

Moments before 2026-12-13, when realistic's dwell scatter starts, give the baseline's bytes under realistic.
Its disruption records (the R1 slow zone with its alert, and route 7's afternoon congestion) start on
2026-12-14 (specs/behaviors/disruption.md#the-frozen-history-guard). Its cancellations (route 3's midday
operator shortage and the closure of Bridgehead on the R2, each with an alert) start on 2026-12-15. Its detour
(route 7 off East 4th Avenue near Origin, with its alert) runs from 2026-12-16 to 2026-12-22, and its second
(route 7 off West 4th Avenue, with a temporary stop and its alert) from 2027-01-04 to 2027-01-08.
"""
import calendar
import datetime
import hashlib

import pytest

from conftest import REPO
from null_island import profiles, realtime, schedule, world

# Pinned on -> {(profile, moment, feed): digest}. A moment's day is never after the day it was pinned.
FROZEN = {
    "2026-12-12": {
        ("baseline", "2026-12-01T08:00:00Z", "vehicle-positions"): "6b79328b2138fe342614521c6bbe367ed338a90e24b652922513c5d5c63d9752",
        ("baseline", "2026-12-01T08:00:00Z", "trip-updates"): "d0a3c1c08c9b8f3872c875f00020e2fc3186b8969e256ebc51de0bab92c5dc31",
        ("baseline", "2026-12-12T23:30:00Z", "vehicle-positions"): "7fd78d382e9de5687bb0a52d826828c3ab20e9e9ecfd1ce01dba307312d9904c",
        ("baseline", "2026-12-12T23:30:00Z", "trip-updates"): "2b56c61ca74cb2fac791c462b364057712fd34e83e481fa4d7d654769d16cbae",
        ("realistic", "2026-12-01T08:00:00Z", "vehicle-positions"): "6b79328b2138fe342614521c6bbe367ed338a90e24b652922513c5d5c63d9752",
        ("realistic", "2026-12-01T08:00:00Z", "trip-updates"): "d0a3c1c08c9b8f3872c875f00020e2fc3186b8969e256ebc51de0bab92c5dc31",
        ("realistic", "2026-12-12T23:30:00Z", "vehicle-positions"): "7fd78d382e9de5687bb0a52d826828c3ab20e9e9ecfd1ce01dba307312d9904c",
        ("realistic", "2026-12-12T23:30:00Z", "trip-updates"): "2b56c61ca74cb2fac791c462b364057712fd34e83e481fa4d7d654769d16cbae",
    },
    # Pinned with the disruption framework: a weekday afternoon peak before any record starts, with Alerts.
    "2026-12-13": {
        ("baseline", "2026-12-11T17:00:00Z", "vehicle-positions"): "53d930a737f4b962357a8679367006078a4b431b67248baa5bf750444a34e0db",
        ("baseline", "2026-12-11T17:00:00Z", "trip-updates"): "2bc0d95a6567df6df07afae0b2b5a7f0c8526954b42606b81d44c58e81089610",
        ("baseline", "2026-12-11T17:00:00Z", "alerts"): "fa5a3aa011dee403fe6c09dfc29f788894f6b02432a66d09fa80c3da597e3c87",
        ("realistic", "2026-12-11T17:00:00Z", "vehicle-positions"): "53d930a737f4b962357a8679367006078a4b431b67248baa5bf750444a34e0db",
        ("realistic", "2026-12-11T17:00:00Z", "trip-updates"): "2bc0d95a6567df6df07afae0b2b5a7f0c8526954b42606b81d44c58e81089610",
        ("realistic", "2026-12-11T17:00:00Z", "alerts"): "fa5a3aa011dee403fe6c09dfc29f788894f6b02432a66d09fa80c3da597e3c87",
    },
}

# (profile, moment, feed): digest, for moments after the day they were pinned (2026-12-12 unless noted).
FORECAST = {
    ("baseline", "2026-12-13T08:00:00Z", "vehicle-positions"): "33eb1530e34412e42f4a79f22428c2ce1a90d3454f18ecba4e9df290fd1399d8",
    ("baseline", "2026-12-13T08:00:00Z", "trip-updates"): "7284bf49b4aea6c5b08aa346c0a49af2b6cd0fed1ba9a17788b77534b4baea25",
    ("baseline", "2027-03-01T08:00:00Z", "vehicle-positions"): "c16d175c0626e0df7631e86927d7bafd157f5dc464a2c11ea35cd5693dcb2feb",
    ("baseline", "2027-03-01T08:00:00Z", "trip-updates"): "fbcf096b1aa46e7783cea03dfabe146fa59ea7fd276d5e53cfde6ad61034c1b6",
    ("realistic", "2026-12-13T08:00:00Z", "vehicle-positions"): "d6fcdf67c8c8cf361f51fef6d6cb20507ae31c76f187a1811fe6a4d93d2afb7b",
    ("realistic", "2026-12-13T08:00:00Z", "trip-updates"): "6eb03b660e99438b2b1be2a3bbeccd58ec6d84465e986c4b356e9fe996317f8e",
    ("realistic", "2027-03-01T08:00:00Z", "vehicle-positions"): "0b484146ff483f7cabeacd589da4b0d830716643b1ab4328f779b2a6a850ed1c",
    ("realistic", "2027-03-01T08:00:00Z", "trip-updates"): "94ce9449d08486c5ce0b2c8de0e7f5a215657a7a4a9530759690b34a632447ba",
    # Pinned on 2026-12-13: the first weekday peaks of realistic's disruption records (the R1 slow zone and
    # its alert, and route 7's afternoon congestion), and the baseline at the same moments.
    ("baseline", "2026-12-14T08:00:00Z", "vehicle-positions"): "081a6f2128f39b79037eb4ded94e650496b6e24ed8df6dfb78510e00b56b2381",
    ("baseline", "2026-12-14T08:00:00Z", "trip-updates"): "8800592ecd14dcd33d4c2494dfa0cb0a4ffb671f96b0e90a95683d3ce02cfba7",
    ("baseline", "2026-12-14T08:00:00Z", "alerts"): "c4003a62fa14ea2f94ce2f0e0c6ee67a488e941719a6dfb833f07a2cac3e1ef0",
    ("baseline", "2026-12-14T17:00:00Z", "vehicle-positions"): "9358b4cefc9d837ea9d27cc6954ec3c614399a80ce59aaf45d73957ad7c3f4ca",
    ("baseline", "2026-12-14T17:00:00Z", "trip-updates"): "b4cb9c394c23ee897c929cae7d48a0d82b636dcb4043719cf4704e8d3a3a26f8",
    ("baseline", "2026-12-14T17:00:00Z", "alerts"): "bf39a41817e4a5a39ef0c7b947dd947aba696855aa95041929fadcb23797c07b",
    ("realistic", "2026-12-14T08:00:00Z", "vehicle-positions"): "1f0707936b90d1764e213d76d29a389300c4bea8b37041a029363bb3457c0b13",
    ("realistic", "2026-12-14T08:00:00Z", "trip-updates"): "3ae0ba04ab20ae4c23feb398e5921a38e6cca8c89b20bec07c6b116e0d7c80b5",
    ("realistic", "2026-12-14T08:00:00Z", "alerts"): "3844c5956ec6ab7ceaea7abefd9c68045580960037b9dccb980b4402429bbf7a",
    ("realistic", "2026-12-14T17:00:00Z", "vehicle-positions"): "52c9fe651a6643e306747260feed15d53721ff41d0fe34f414a549f8cd71905f",
    ("realistic", "2026-12-14T17:00:00Z", "trip-updates"): "2448abc2b3be601ce93adb90cd9a0941722874085098a01a0c2a89c518edb074",
    ("realistic", "2026-12-14T17:00:00Z", "alerts"): "5700a455649f6f048c25d147cb8dcb969e0112bcf67b759b7a6272fd3e36c6c2",
    # Pinned on 2026-12-13: the first weekday midday of realistic's cancellations, with route 3 trips
    # CANCELED and Bridgehead SKIPPED on the R2 and their two alerts, and the baseline at the same moment.
    ("baseline", "2026-12-15T12:20:00Z", "vehicle-positions"): "064bdc9dd1afbfd449dcd55ed31bce81a7770ddb2e7681f6eaa923a1092aa450",
    ("baseline", "2026-12-15T12:20:00Z", "trip-updates"): "c8c8df6e5ac4d6d66659b2fd0b0be621a4417a60c10ac7fb9e2bc2cc80b10cfb",
    ("baseline", "2026-12-15T12:20:00Z", "alerts"): "aef1a7d44203a6063c9e3a380908b22e5e735b13d91ee66d72dac718b55742be",
    ("realistic", "2026-12-15T12:20:00Z", "vehicle-positions"): "9f3995de9f53a148d43b3f19bc6aa2190822f3a868fe2627f4e4ad627d437c61",
    ("realistic", "2026-12-15T12:20:00Z", "trip-updates"): "0b8e01076b386399d277cad844b8620c594dd27408a3c1d077860ffc9fb25d48",
    ("realistic", "2026-12-15T12:20:00Z", "alerts"): "42f6cd59a629642fe307bca381516f5e87ee8d246bdd0e6423143c6b76932159",
    # Pinned on 2026-12-13: a weekday morning inside realistic's route 7 detour, with a bus on East 6th Avenue,
    # the TripModifications and Shape entities and both updates of each detoured trip, and its DETOUR alert,
    # and the baseline at the same moment.
    ("baseline", "2026-12-17T10:05:00Z", "vehicle-positions"): "8cc62a65795fdad82eb1e2d4947b4c885ede288bd0fc708a67b99626efcd9fb6",
    ("baseline", "2026-12-17T10:05:00Z", "trip-updates"): "08af645863207ffbb7d9b78dde5b7735aa5725d412ba4441784823d7fa587a2a",
    ("baseline", "2026-12-17T10:05:00Z", "alerts"): "95f9a298ed8294ef9a69db94b0ad8e341c3439a91a0f21094ef11f070d1ba95f",
    ("realistic", "2026-12-17T10:05:00Z", "vehicle-positions"): "13044e73e6a4d7738c88954a6565a1747fe1376eb24f164e23e7071c796fe9e4",
    ("realistic", "2026-12-17T10:05:00Z", "trip-updates"): "0039840c45331c4adfdd665c656f8716586aa6f440a8fbcb227c2e7b266c7cb7",
    ("realistic", "2026-12-17T10:05:00Z", "alerts"): "a1edb4638ea1cb335d74318626ba8c29f662ce24adb7b18e543da8582c554b49",
    # Pinned on 2026-12-13: a weekday morning inside realistic's route 7 West 4th Avenue detour, with the Stop
    # entity of its temporary stop at West 5th Avenue and Equator Street, the TripModifications and Shape
    # entities, predictions at the temporary stop, and its DETOUR alert, and the baseline at the same moment.
    ("baseline", "2027-01-06T10:05:00Z", "vehicle-positions"): "37703338e60fd0a0450042c98f70171235cf781a8259824108d15d2ff6c19840",
    ("baseline", "2027-01-06T10:05:00Z", "trip-updates"): "7da4b0646aeeb7bff2507a35d94b633c412453ed901d40ac40792f4f8a3e646d",
    ("baseline", "2027-01-06T10:05:00Z", "alerts"): "262e154fe392eab39708463b2f46b990e86a79656cb44393c388f3484b535055",
    ("realistic", "2027-01-06T10:05:00Z", "vehicle-positions"): "fa8a2b4bb417f492d4fbc20df663fdbce3fb3bfbf7e70810330f9df6982d0755",
    ("realistic", "2027-01-06T10:05:00Z", "trip-updates"): "ab7d55c97d23b58eb430fc5b03e1860586af8af42b25eb8c21896d8701b81480",
    ("realistic", "2027-01-06T10:05:00Z", "alerts"): "9bea12718f103bfe9d47c827a828b390a6ea58dd2f36fc8571b8f0ed9c6baf82",
}

PINS = {key: digest for pins in FROZEN.values() for key, digest in pins.items()} | FORECAST


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def test_every_named_profile_is_pinned():
    assert {p for p, _, _ in PINS} == set(profiles.NAMED)


def digest(model, key):
    profile, iso, name = key
    t = calendar.timegm(datetime.datetime.fromisoformat(iso).timetuple())
    return hashlib.sha256(realtime.feed(model, name, t, profiles.parse(profile))).hexdigest()


def test_frozen_pins_are_not_in_the_future_of_their_pin_day():
    for pinned_on, pins in FROZEN.items():
        for _, iso, _ in pins:
            assert iso[:10] <= pinned_on, f"{iso} is after {pinned_on}, when it was pinned: it is a forecast"
    frozen = [key for pins in FROZEN.values() for key in pins]
    assert len(set(frozen)) == len(frozen) and not set(frozen) & set(FORECAST), "a pin is in both groups"


@pytest.mark.parametrize("key", sorted(key for pins in FROZEN.values() for key in pins))
def test_history_is_frozen(model, key):
    assert digest(model, key) == PINS[key]


@pytest.mark.parametrize("key", sorted(FORECAST))
def test_the_forecast_holds(model, key):
    assert digest(model, key) == FORECAST[key]


def test_before_the_start_realistic_is_the_baseline():
    for (profile, iso, name), pinned in PINS.items():
        if profile == "realistic" and iso < "2026-12-13":
            assert pinned == PINS[("baseline", iso, name)]
        if profile == "realistic" and iso >= "2026-12-13":
            assert pinned != PINS[("baseline", iso, name)]


def guard(d):
    """The frozen pins a world's disruption records reach without having been part of them
    (specs/behaviors/disruption.md#the-frozen-history-guard): every record in a pinned profile that starts on
    or before a frozen moment's day must have been added on or before the day that moment was pinned."""
    records = d.records()
    out = []
    for pinned_on, pins in FROZEN.items():
        for profile, iso, _ in pins:
            for r in records:
                if profile in r.window.profiles and r.window.start <= iso[:10] and not r.added <= pinned_on:
                    out.append(f"{r.id} starts on {r.window.start} and reaches the frozen moment {iso} of {profile}, "
                               f"pinned on {pinned_on}, before it was added on {r.added}")
    return out


def test_no_record_reaches_a_frozen_pin_it_was_not_part_of(model):
    assert guard(model.disruptions) == []
    d = model.disruptions
    assert {r.id for r in d.cancellations.values()} <= {r.id for r in d.records()}
    for r in d.records():
        assert r.window.start >= r.added, f"{r.id} starts before it was added"


def test_the_guard_refuses_a_back_dated_record(w):
    # Added today, starting a week ago: rule D3 refuses it, and so does the guard, whatever added says.
    w.edit_record("world/disruptions/delays/r1-slow-zone.toml", lambda r: r.update(start="2026-12-07"))
    assert "D3" in w.codes()
    w.edit_record("world/disruptions/delays/r1-slow-zone.toml", lambda r: r.update(added="2026-12-14", start="2026-12-14"))
    assert guard(schedule.build(world.load(w.root)).disruptions) == []
    w.edit_record("world/disruptions/delays/r1-slow-zone.toml", lambda r: r.update(added="2026-12-13", start="2026-12-07"))
    assert guard(schedule.build(world.load(w.root)).disruptions)
