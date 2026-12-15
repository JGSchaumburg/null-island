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
        ("baseline", "2026-12-01T08:00:00Z", "vehicle-positions"): "33bc44ef4c630b936529334dd53f05b434c9366cd80e0857926c5443310bae26",
        ("baseline", "2026-12-01T08:00:00Z", "trip-updates"): "248f77c987c33554dd4281bd1d9eefea837034158d59bf3e8c256c0fe8e37c96",
        ("baseline", "2026-12-12T23:30:00Z", "vehicle-positions"): "b3d57006f7a66d90db1678a1f37baa5e9186dfdef0774f989c7be183602f0de5",
        ("baseline", "2026-12-12T23:30:00Z", "trip-updates"): "ca9eb0af14d5a307b62f48075d73c2a6417e3f94b63af07f09709886d0544814",
        ("realistic", "2026-12-01T08:00:00Z", "vehicle-positions"): "33bc44ef4c630b936529334dd53f05b434c9366cd80e0857926c5443310bae26",
        ("realistic", "2026-12-01T08:00:00Z", "trip-updates"): "248f77c987c33554dd4281bd1d9eefea837034158d59bf3e8c256c0fe8e37c96",
        ("realistic", "2026-12-12T23:30:00Z", "vehicle-positions"): "b3d57006f7a66d90db1678a1f37baa5e9186dfdef0774f989c7be183602f0de5",
        ("realistic", "2026-12-12T23:30:00Z", "trip-updates"): "ca9eb0af14d5a307b62f48075d73c2a6417e3f94b63af07f09709886d0544814",
    },
    # Pinned with the disruption framework: a weekday afternoon peak before any record starts, with Alerts.
    "2026-12-13": {
        ("baseline", "2026-12-11T17:00:00Z", "vehicle-positions"): "47c8aecbcc935e41380a39fea90b89ba5d6909d62545bf50696418141e8d1a55",
        ("baseline", "2026-12-11T17:00:00Z", "trip-updates"): "8ae2d04c023c54c203ea4d02dffdda14cff338538ca59190f068cfb0f32fc322",
        ("baseline", "2026-12-11T17:00:00Z", "alerts"): "fa5a3aa011dee403fe6c09dfc29f788894f6b02432a66d09fa80c3da597e3c87",
        ("realistic", "2026-12-11T17:00:00Z", "vehicle-positions"): "47c8aecbcc935e41380a39fea90b89ba5d6909d62545bf50696418141e8d1a55",
        ("realistic", "2026-12-11T17:00:00Z", "trip-updates"): "8ae2d04c023c54c203ea4d02dffdda14cff338538ca59190f068cfb0f32fc322",
        ("realistic", "2026-12-11T17:00:00Z", "alerts"): "fa5a3aa011dee403fe6c09dfc29f788894f6b02432a66d09fa80c3da597e3c87",
    },
}

# (profile, moment, feed): digest, for moments after the day they were pinned (2026-12-12 unless noted).
FORECAST = {
    ("baseline", "2026-12-13T08:00:00Z", "vehicle-positions"): "ed7e11d3e28e2574bf7c1daba79ece8508634bacce34b4a69e1af78b145a2058",
    ("baseline", "2026-12-13T08:00:00Z", "trip-updates"): "e1c65d899187b0276af79edf6402e6c7c093230d086b6a4e4485324ab7dc36cf",
    ("baseline", "2027-03-01T08:00:00Z", "vehicle-positions"): "e68e530c645a61bbcd098da0a38329edfcdb08dbc8318664f4a82cc88f4845f2",
    ("baseline", "2027-03-01T08:00:00Z", "trip-updates"): "ced144cdef37697cf074ca7052c03f29ffd4b9bd097915d4c9566289dde6e8ac",
    ("realistic", "2026-12-13T08:00:00Z", "vehicle-positions"): "4e1d0b15da40fdf178314616dd8dd42715cfb698cdc4e9af63332e03cdb1a168",
    ("realistic", "2026-12-13T08:00:00Z", "trip-updates"): "56ec677384bdc731c88287cea1b8d7a4f1f3ced7871ee5d3e5d74949f71a58a6",
    ("realistic", "2027-03-01T08:00:00Z", "vehicle-positions"): "c060582c4938fbaeb03385ad2d678c4dec3bdbad8cd38f06132b8ea6eae5ab17",
    ("realistic", "2027-03-01T08:00:00Z", "trip-updates"): "1c81489572eb0e0d429c3329ca8acdd46d990a632b31482a73c9a76caf9e5c55",
    # Pinned on 2026-12-13: the first weekday peaks of realistic's disruption records (the R1 slow zone and
    # its alert, and route 7's afternoon congestion), and the baseline at the same moments.
    ("baseline", "2026-12-14T08:00:00Z", "vehicle-positions"): "ccd799dc4bc716956e40ca4b92fa970da658fd020122d833be3bfa8edab640ad",
    ("baseline", "2026-12-14T08:00:00Z", "trip-updates"): "332516856efd97724f3273c2a11083460d28c2de33317cbd5f05af8331de35a7",
    ("baseline", "2026-12-14T08:00:00Z", "alerts"): "c4003a62fa14ea2f94ce2f0e0c6ee67a488e941719a6dfb833f07a2cac3e1ef0",
    ("baseline", "2026-12-14T17:00:00Z", "vehicle-positions"): "e146d5d29947a2d955bd57b1460b53862e020681f827b493a9a463c9f297c674",
    ("baseline", "2026-12-14T17:00:00Z", "trip-updates"): "55d5bb3e36518370c7739b04893c3b44755901481c92df3be5bb9cbe1893e108",
    ("baseline", "2026-12-14T17:00:00Z", "alerts"): "bf39a41817e4a5a39ef0c7b947dd947aba696855aa95041929fadcb23797c07b",
    ("realistic", "2026-12-14T08:00:00Z", "vehicle-positions"): "1b5fc19a9b7ed8388049ac379b9e0e211e5e3001695542ed07efa78b25c78eaa",
    ("realistic", "2026-12-14T08:00:00Z", "trip-updates"): "cb56de2b3f85607fcf4faa3fc112296f5e22dfbacd207ff05e25ac9212dd8058",
    ("realistic", "2026-12-14T08:00:00Z", "alerts"): "3844c5956ec6ab7ceaea7abefd9c68045580960037b9dccb980b4402429bbf7a",
    ("realistic", "2026-12-14T17:00:00Z", "vehicle-positions"): "c19f44432261793e178c7237a119df5667f6726d6f3e0916ab5b4f7604caa170",
    ("realistic", "2026-12-14T17:00:00Z", "trip-updates"): "4d4276481ae2535fec877c331c5b32dd8f5f92ca35e7945970ded05caa008df4",
    ("realistic", "2026-12-14T17:00:00Z", "alerts"): "5700a455649f6f048c25d147cb8dcb969e0112bcf67b759b7a6272fd3e36c6c2",
    # Pinned on 2026-12-13: the first weekday midday of realistic's cancellations, with route 3 trips
    # CANCELED and Bridgehead SKIPPED on the R2 and their two alerts, and the baseline at the same moment.
    ("baseline", "2026-12-15T12:20:00Z", "vehicle-positions"): "a07ed506df299272619a993763566166b78120f0ae0d485aefb969a424a4f71b",
    ("baseline", "2026-12-15T12:20:00Z", "trip-updates"): "dbb12ffa4a2b8247072064c66fd864c6f3c02db335044269789259ced92d5851",
    ("baseline", "2026-12-15T12:20:00Z", "alerts"): "aef1a7d44203a6063c9e3a380908b22e5e735b13d91ee66d72dac718b55742be",
    ("realistic", "2026-12-15T12:20:00Z", "vehicle-positions"): "de35c1a2f4bb3807b747a65eb02b72ae5103f0cd27130388612aff3d42c58127",
    ("realistic", "2026-12-15T12:20:00Z", "trip-updates"): "08e3886639aa5686eb12e2a76e5d446ce8a55b6780af96f3d36d54c52e84480c",
    ("realistic", "2026-12-15T12:20:00Z", "alerts"): "42f6cd59a629642fe307bca381516f5e87ee8d246bdd0e6423143c6b76932159",
    # Pinned on 2026-12-13: a weekday morning inside realistic's route 7 detour, with a bus on East 6th Avenue,
    # the TripModifications and Shape entities and both updates of each detoured trip, and its DETOUR alert,
    # and the baseline at the same moment.
    ("baseline", "2026-12-17T10:05:00Z", "vehicle-positions"): "e02199eae5488ec17b0c4c271a4242f2d102e4938951a8dcc007fd45369710da",
    ("baseline", "2026-12-17T10:05:00Z", "trip-updates"): "c1b80e2f62f3d2afcc8d6aa9d4fcb2f9a150cc0f798ebd0fc8585e6e74310eb8",
    ("baseline", "2026-12-17T10:05:00Z", "alerts"): "95f9a298ed8294ef9a69db94b0ad8e341c3439a91a0f21094ef11f070d1ba95f",
    ("realistic", "2026-12-17T10:05:00Z", "vehicle-positions"): "bbb8e3bbe7b20b7945a6dd34f10d1d20f39beb7cdd239242d323cd35488229da",
    ("realistic", "2026-12-17T10:05:00Z", "trip-updates"): "17e79a6c755dea082c2226800cb2525ec93e15eaa0ce20ee64008c42ce24705a",
    ("realistic", "2026-12-17T10:05:00Z", "alerts"): "a1edb4638ea1cb335d74318626ba8c29f662ce24adb7b18e543da8582c554b49",
    # Pinned on 2026-12-13: a weekday morning inside realistic's route 7 West 4th Avenue detour, with the Stop
    # entity of its temporary stop at West 5th Avenue and Equator Street, the TripModifications and Shape
    # entities, predictions at the temporary stop, and its DETOUR alert, and the baseline at the same moment.
    ("baseline", "2027-01-06T10:05:00Z", "vehicle-positions"): "1be21ba9825adbaac3d4bb1ec6e1f70cf8d73d0893f0bdea8cee4630ab9c05c6",
    ("baseline", "2027-01-06T10:05:00Z", "trip-updates"): "56a5ffa03e71a2e3b26c27208647c8815d8f179ad40605766de7a2497aad9f2d",
    ("baseline", "2027-01-06T10:05:00Z", "alerts"): "262e154fe392eab39708463b2f46b990e86a79656cb44393c388f3484b535055",
    ("realistic", "2027-01-06T10:05:00Z", "vehicle-positions"): "1086534d930c19d11724c5c020b3789a88b102d924c75fc00b211fd4a60ae806",
    ("realistic", "2027-01-06T10:05:00Z", "trip-updates"): "9d42d09a92870ef500db7eff28b2f0bd04ad044437ac962332ebdf232bb84d2b",
    ("realistic", "2027-01-06T10:05:00Z", "alerts"): "9bea12718f103bfe9d47c827a828b390a6ea58dd2f36fc8571b8f0ed9c6baf82",
}

PINS = {key: digest for pins in FROZEN.values() for key, digest in pins.items()} | FORECAST

# (profile, moment): digest of VehiclePositions with the non-revenue flag, non_revenue=1
# (specs/behaviors/non-revenue.md#the-non-revenue-flag). Pinned on 2026-12-15, all forecasts: a weekday before
# the first trip, when only pull-outs are out, a midday with layovers, and 23:30 with pull-ins. The flag moves
# no pin above: without it the feeds are byte for byte what they were.
NON_REVENUE = {
    ("baseline", "2027-03-01T04:50:00Z"): "e099b90d2a5f866f8410c2c1031212ae3cfd6af87539e6f13775e89c78a59441",
    ("baseline", "2027-03-01T12:00:00Z"): "9e6f8b2c51723e21061e9d427f92c227b2c8f64b26160d5fa0d9db69e802e081",
    ("baseline", "2027-03-01T23:30:00Z"): "711c2db794530e65a2ee4009ecf199795100047324227057579f60847b04bd45",
    ("realistic", "2027-03-01T04:50:00Z"): "e099b90d2a5f866f8410c2c1031212ae3cfd6af87539e6f13775e89c78a59441",
    ("realistic", "2027-03-01T12:00:00Z"): "947b137a48134b163d3854e35d57788d32706d0cb19d5be668c4ebd6d5989399",
    ("realistic", "2027-03-01T23:30:00Z"): "1bf449177b4b12299fba7f2c944e12f0ccce71f1b72ab21a7bb99cbc01d9dbd9",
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
