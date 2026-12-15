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

Moved on purpose on 2026-12-13, under the world-building phase (specs/behaviors/determinism.md#the-world-building-phase):
every VehiclePositions and TripUpdates digest, frozen and forecast, when routes 9, 10 and 11 joined the downtown grid
(specs/world/transit-network.md#downtown-bus-routes). Their vehicles and trips are in every moment pinned here. The
entities of the routes that were there before did not change (tests/test_downtown_routes.py), and every Alerts digest held.

Moved on purpose on 2026-12-15, under the world-building phase, by fleet-numbers-in-realtime: every VehiclePositions
and TripUpdates digest, frozen and forecast, and every non-revenue digest, 46 in all, when vehicle.id became the unit
that works the block and label its fleet number (specs/behaviors/non-revenue.md#fleet-numbers-in-the-realtime-feeds).
The owner: "yeah real fleet numbers, i don't care about changing pinned digests at this stage". Each old feed, with
its block ids and labels replaced by units and fleet numbers and its entities sorted again by entity id, is byte for
byte the new feed. Every Alerts digest held.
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
        ("baseline", "2026-12-01T08:00:00Z", "vehicle-positions"): "30b5d8baf69b214f189ba39afe5b89801d7267cc13b09a2ccfb1db53b33f8983",
        ("baseline", "2026-12-01T08:00:00Z", "trip-updates"): "ba546f78aed93b561d282e441caf99a027a4e792fa52bfc05bc6e72b21dc7545",
        ("baseline", "2026-12-12T23:30:00Z", "vehicle-positions"): "25ad120e0e42b36ee6a7fc9cd2c492c9b69549bb90c3bf094b29a5cfc4455b19",
        ("baseline", "2026-12-12T23:30:00Z", "trip-updates"): "96ebc61dcebe8a105de2e5dfb698f6f684f40d3d2c1aba0d2fca0977579b4449",
        ("realistic", "2026-12-01T08:00:00Z", "vehicle-positions"): "30b5d8baf69b214f189ba39afe5b89801d7267cc13b09a2ccfb1db53b33f8983",
        ("realistic", "2026-12-01T08:00:00Z", "trip-updates"): "ba546f78aed93b561d282e441caf99a027a4e792fa52bfc05bc6e72b21dc7545",
        ("realistic", "2026-12-12T23:30:00Z", "vehicle-positions"): "25ad120e0e42b36ee6a7fc9cd2c492c9b69549bb90c3bf094b29a5cfc4455b19",
        ("realistic", "2026-12-12T23:30:00Z", "trip-updates"): "96ebc61dcebe8a105de2e5dfb698f6f684f40d3d2c1aba0d2fca0977579b4449",
    },
    # Pinned with the disruption framework: a weekday afternoon peak before any record starts, with Alerts.
    "2026-12-13": {
        ("baseline", "2026-12-11T17:00:00Z", "vehicle-positions"): "5f27e8fcb559a45d14589d9c220b59688e793eae6718883d944f6027f3bac939",
        ("baseline", "2026-12-11T17:00:00Z", "trip-updates"): "1f637720012ea32a34ba1083c13804af7582c22c49ba319140d0c7d801d87917",
        ("baseline", "2026-12-11T17:00:00Z", "alerts"): "fa5a3aa011dee403fe6c09dfc29f788894f6b02432a66d09fa80c3da597e3c87",
        ("realistic", "2026-12-11T17:00:00Z", "vehicle-positions"): "5f27e8fcb559a45d14589d9c220b59688e793eae6718883d944f6027f3bac939",
        ("realistic", "2026-12-11T17:00:00Z", "trip-updates"): "1f637720012ea32a34ba1083c13804af7582c22c49ba319140d0c7d801d87917",
        ("realistic", "2026-12-11T17:00:00Z", "alerts"): "fa5a3aa011dee403fe6c09dfc29f788894f6b02432a66d09fa80c3da597e3c87",
    },
}

# (profile, moment, feed): digest, for moments after the day they were pinned (2026-12-12 unless noted).
FORECAST = {
    ("baseline", "2026-12-13T08:00:00Z", "vehicle-positions"): "80d55ae902da3512cbb29f4eb493f56e1f693f354c9795eea057343a82dfc316",
    ("baseline", "2026-12-13T08:00:00Z", "trip-updates"): "f12b1d37e8d28ed035b864912653b138e404ac4b248fe09047e24eea4beef469",
    ("baseline", "2027-03-01T08:00:00Z", "vehicle-positions"): "2e6f51ac96d549d340defbe45348246a18caf057b1ce4572ad06440f1b6ea5df",
    ("baseline", "2027-03-01T08:00:00Z", "trip-updates"): "e454b77f5c87899b00d5a3600af2ab1485f77ea6bb9d4f8debbcc3f703ee407e",
    ("realistic", "2026-12-13T08:00:00Z", "vehicle-positions"): "525cb9290891ca637647f52d6503cef5f37a69ac8f3adb2a62aa29074b0d95fe",
    ("realistic", "2026-12-13T08:00:00Z", "trip-updates"): "42c3253e500b50c1bb0ffb9bfd092428af3ec24586ce7bdeab008e3529b0c6c9",
    ("realistic", "2027-03-01T08:00:00Z", "vehicle-positions"): "8ae6c2711e64badbfb1419dcb581e87083a2bf5e1116cb051de9076eb5d7c3fb",
    ("realistic", "2027-03-01T08:00:00Z", "trip-updates"): "55285b1d19b80e146fcc1909d71ba2dca0b25e5d399376e2bd0ad20c3aa87347",
    # Pinned on 2026-12-13: the first weekday peaks of realistic's disruption records (the R1 slow zone and
    # its alert, and route 7's afternoon congestion), and the baseline at the same moments.
    ("baseline", "2026-12-14T08:00:00Z", "vehicle-positions"): "32eca9d097a44559288bb44834d07b5511c10ba121e8708020c5700912f009d9",
    ("baseline", "2026-12-14T08:00:00Z", "trip-updates"): "431886c7b243b75bcac0ecf8c8baa6a5a019a707e2f02640f0adba52d810b832",
    ("baseline", "2026-12-14T08:00:00Z", "alerts"): "c4003a62fa14ea2f94ce2f0e0c6ee67a488e941719a6dfb833f07a2cac3e1ef0",
    ("baseline", "2026-12-14T17:00:00Z", "vehicle-positions"): "75aff83e2096131fb701d94f0129717e3406cf3944a97cd6b4a28d76afb1ccca",
    ("baseline", "2026-12-14T17:00:00Z", "trip-updates"): "2d9219d2aeef46ee86389e7ec537ace800832875b0ee4eeaf39ba4dd3afdbf36",
    ("baseline", "2026-12-14T17:00:00Z", "alerts"): "bf39a41817e4a5a39ef0c7b947dd947aba696855aa95041929fadcb23797c07b",
    ("realistic", "2026-12-14T08:00:00Z", "vehicle-positions"): "6dbe5f79de76247c33100f218ef1993498d87e2d5cf9fafccb1324cd232cc15e",
    ("realistic", "2026-12-14T08:00:00Z", "trip-updates"): "09398b8e072ff90ec6587bf2f29fb77987818326072cd574ad81a63a3d618d53",
    ("realistic", "2026-12-14T08:00:00Z", "alerts"): "3844c5956ec6ab7ceaea7abefd9c68045580960037b9dccb980b4402429bbf7a",
    ("realistic", "2026-12-14T17:00:00Z", "vehicle-positions"): "6eb2422df2ac1c9713646cd75b4c5758487f6e7764c2077cc745a4db8123f981",
    ("realistic", "2026-12-14T17:00:00Z", "trip-updates"): "07ae782959f41dc903fb2a86a95fd187789fad9e40e54f0b77dee671e983e5b3",
    ("realistic", "2026-12-14T17:00:00Z", "alerts"): "5700a455649f6f048c25d147cb8dcb969e0112bcf67b759b7a6272fd3e36c6c2",
    # Pinned on 2026-12-13: the first weekday midday of realistic's cancellations, with route 3 trips
    # CANCELED and Bridgehead SKIPPED on the R2 and their two alerts, and the baseline at the same moment.
    ("baseline", "2026-12-15T12:20:00Z", "vehicle-positions"): "f2d2b3bedb7cab237e07992a4761758306544e2a568e25212cf7fddeb5e3a89a",
    ("baseline", "2026-12-15T12:20:00Z", "trip-updates"): "9b1bc50a2d392977f53686eabccc7f72b7cf305f0fb59aec169930109607bb24",
    ("baseline", "2026-12-15T12:20:00Z", "alerts"): "aef1a7d44203a6063c9e3a380908b22e5e735b13d91ee66d72dac718b55742be",
    ("realistic", "2026-12-15T12:20:00Z", "vehicle-positions"): "d31633fdf416d3d151bfc47ff597847bf7ba8b8f1ebe794d3ea8928d4c8c6ceb",
    ("realistic", "2026-12-15T12:20:00Z", "trip-updates"): "7a6085f7a3798c9351652298c5a1918713b8a15bafb0359d90e1422ed2a5d0ee",
    ("realistic", "2026-12-15T12:20:00Z", "alerts"): "42f6cd59a629642fe307bca381516f5e87ee8d246bdd0e6423143c6b76932159",
    # Pinned on 2026-12-13: a weekday morning inside realistic's route 7 detour, with a bus on East 6th Avenue,
    # the TripModifications and Shape entities and both updates of each detoured trip, and its DETOUR alert,
    # and the baseline at the same moment.
    ("baseline", "2026-12-17T10:05:00Z", "vehicle-positions"): "303c208885ce331eaf1d5fb380774565be160b576b44e0b37fdf30027ff6df3b",
    ("baseline", "2026-12-17T10:05:00Z", "trip-updates"): "0d320d317097c24faeaf9f9d8dbdb7e793312db3fe1989e1f58003cc9e94d892",
    ("baseline", "2026-12-17T10:05:00Z", "alerts"): "95f9a298ed8294ef9a69db94b0ad8e341c3439a91a0f21094ef11f070d1ba95f",
    ("realistic", "2026-12-17T10:05:00Z", "vehicle-positions"): "24c7ecaf9da8f8e0492f3ccec9b5fb02321da18c766c1d4e5e12642404018746",
    ("realistic", "2026-12-17T10:05:00Z", "trip-updates"): "701d7d5773715185250bc610b72998d1b5e5f3524fa36a042e7bd5d333bccfcf",
    ("realistic", "2026-12-17T10:05:00Z", "alerts"): "a1edb4638ea1cb335d74318626ba8c29f662ce24adb7b18e543da8582c554b49",
    # Pinned on 2026-12-13: a weekday morning inside realistic's route 7 West 4th Avenue detour, with the Stop
    # entity of its temporary stop at West 5th Avenue and Equator Street, the TripModifications and Shape
    # entities, predictions at the temporary stop, and its DETOUR alert, and the baseline at the same moment.
    ("baseline", "2027-01-06T10:05:00Z", "vehicle-positions"): "adf7c5cbdcb119320cbda551935f8cffee83c00c0c09f19a659c7f975d6da302",
    ("baseline", "2027-01-06T10:05:00Z", "trip-updates"): "d0255710fb26fbb73d6a185af2a551c6c9d3c38703063b1e03b71d7d6a1ae799",
    ("baseline", "2027-01-06T10:05:00Z", "alerts"): "262e154fe392eab39708463b2f46b990e86a79656cb44393c388f3484b535055",
    ("realistic", "2027-01-06T10:05:00Z", "vehicle-positions"): "1756d76b65c83af98f1579cebbd960a9c4029c610750c28b55fa745152beaa87",
    ("realistic", "2027-01-06T10:05:00Z", "trip-updates"): "6254361eea24f1bddcf64964201735cad819ae6488e539f2fe8ddd2ff4bd9233",
    ("realistic", "2027-01-06T10:05:00Z", "alerts"): "9bea12718f103bfe9d47c827a828b390a6ea58dd2f36fc8571b8f0ed9c6baf82",
}

PINS = {key: digest for pins in FROZEN.values() for key, digest in pins.items()} | FORECAST

# (profile, moment): digest of VehiclePositions with the non-revenue flag, non_revenue=1
# (specs/behaviors/non-revenue.md#the-non-revenue-flag). Pinned on 2026-12-15, all forecasts: a weekday before
# the first trip, when only pull-outs are out, a midday with layovers, and 23:30 with pull-ins. The flag moves
# no pin above: without it the feeds are byte for byte what they were.
NON_REVENUE = {
    ("baseline", "2027-03-01T04:50:00Z"): "69067b09abaa58ee1245d29d137319d9b8c3d1045f289d206f6b3a9defa4fd60",
    ("baseline", "2027-03-01T12:00:00Z"): "26aed668ff30513f0366583ead455f612d79e7ab834b0a14e0cb1d1cdb5d8b86",
    ("baseline", "2027-03-01T23:30:00Z"): "b13e731bdf98c72308a25602c2ced1b97473628629f546d6cce6b0a750637501",
    ("realistic", "2027-03-01T04:50:00Z"): "69067b09abaa58ee1245d29d137319d9b8c3d1045f289d206f6b3a9defa4fd60",
    ("realistic", "2027-03-01T12:00:00Z"): "1c4529e04041c59006760917eaf180bd6b89fa81661fe36eb363fb0630a12a67",
    ("realistic", "2027-03-01T23:30:00Z"): "519e175b1d3c9e4e38aaed612d23bbd1497bf8c55b1ff890a86d98eef977245e",
}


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


@pytest.mark.parametrize("key", sorted(NON_REVENUE))
def test_the_non_revenue_forecast_holds(model, key):
    profile, iso = key
    t = calendar.timegm(datetime.datetime.fromisoformat(iso).timetuple())
    got = realtime.feed(model, "vehicle-positions", t, profiles.parse(profile), non_revenue=True)
    assert hashlib.sha256(got).hexdigest() == NON_REVENUE[key]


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
