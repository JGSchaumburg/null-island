"""History is frozen (specs/behaviors/determinism.md#history-is-frozen).

Fixed moments under every named profile, with the SHA-256 of their protobuf feeds as committed digests.
These digests never change. A pull request that changes a named profile adds a dated entry that starts
no earlier than the day it merges, so every digest here still holds. If one must change (a change to the
world or to a factor's code), that is a change to history: say so in the pull request.

Moments before 2026-12-13, when realistic's dwell scatter starts, give the baseline's bytes under realistic.
"""
import calendar
import datetime
import hashlib

import pytest

from conftest import REPO
from null_island import profiles, realtime, schedule, world

FROZEN = {
    ("baseline", "2026-12-01T08:00:00Z", "vehicle-positions"): "6b79328b2138fe342614521c6bbe367ed338a90e24b652922513c5d5c63d9752",
    ("baseline", "2026-12-01T08:00:00Z", "trip-updates"): "d0a3c1c08c9b8f3872c875f00020e2fc3186b8969e256ebc51de0bab92c5dc31",
    ("baseline", "2026-12-12T23:30:00Z", "vehicle-positions"): "7fd78d382e9de5687bb0a52d826828c3ab20e9e9ecfd1ce01dba307312d9904c",
    ("baseline", "2026-12-12T23:30:00Z", "trip-updates"): "2b56c61ca74cb2fac791c462b364057712fd34e83e481fa4d7d654769d16cbae",
    ("baseline", "2026-12-13T08:00:00Z", "vehicle-positions"): "33eb1530e34412e42f4a79f22428c2ce1a90d3454f18ecba4e9df290fd1399d8",
    ("baseline", "2026-12-13T08:00:00Z", "trip-updates"): "7284bf49b4aea6c5b08aa346c0a49af2b6cd0fed1ba9a17788b77534b4baea25",
    ("baseline", "2027-03-01T08:00:00Z", "vehicle-positions"): "c16d175c0626e0df7631e86927d7bafd157f5dc464a2c11ea35cd5693dcb2feb",
    ("baseline", "2027-03-01T08:00:00Z", "trip-updates"): "fbcf096b1aa46e7783cea03dfabe146fa59ea7fd276d5e53cfde6ad61034c1b6",
    ("realistic", "2026-12-01T08:00:00Z", "vehicle-positions"): "6b79328b2138fe342614521c6bbe367ed338a90e24b652922513c5d5c63d9752",
    ("realistic", "2026-12-01T08:00:00Z", "trip-updates"): "d0a3c1c08c9b8f3872c875f00020e2fc3186b8969e256ebc51de0bab92c5dc31",
    ("realistic", "2026-12-12T23:30:00Z", "vehicle-positions"): "7fd78d382e9de5687bb0a52d826828c3ab20e9e9ecfd1ce01dba307312d9904c",
    ("realistic", "2026-12-12T23:30:00Z", "trip-updates"): "2b56c61ca74cb2fac791c462b364057712fd34e83e481fa4d7d654769d16cbae",
    ("realistic", "2026-12-13T08:00:00Z", "vehicle-positions"): "d6fcdf67c8c8cf361f51fef6d6cb20507ae31c76f187a1811fe6a4d93d2afb7b",
    ("realistic", "2026-12-13T08:00:00Z", "trip-updates"): "6eb03b660e99438b2b1be2a3bbeccd58ec6d84465e986c4b356e9fe996317f8e",
    ("realistic", "2027-03-01T08:00:00Z", "vehicle-positions"): "0b484146ff483f7cabeacd589da4b0d830716643b1ab4328f779b2a6a850ed1c",
    ("realistic", "2027-03-01T08:00:00Z", "trip-updates"): "94ce9449d08486c5ce0b2c8de0e7f5a215657a7a4a9530759690b34a632447ba",
}


@pytest.fixture(scope="module")
def model():
    return realtime.Model(schedule.build(world.load(REPO)))


def test_every_named_profile_is_pinned():
    assert {p for p, _, _ in FROZEN} == set(profiles.NAMED)


@pytest.mark.parametrize("key", sorted(FROZEN))
def test_history_is_frozen(model, key):
    profile, iso, name = key
    t = calendar.timegm(datetime.datetime.fromisoformat(iso).timetuple())
    assert hashlib.sha256(realtime.feed(model, name, t, profiles.parse(profile))).hexdigest() == FROZEN[key]


def test_before_the_start_realistic_is_the_baseline():
    for (profile, iso, name), digest in FROZEN.items():
        if profile == "realistic" and iso < "2026-12-13":
            assert digest == FROZEN[("baseline", iso, name)]
        if profile == "realistic" and iso >= "2026-12-13":
            assert digest != FROZEN[("baseline", iso, name)]
