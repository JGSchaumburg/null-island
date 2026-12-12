"""Dwell scatter, the first disruption factor: specs/behaviors/dwell-scatter.md.

Each vehicle dwells a little longer or shorter than scheduled at each intermediate stop. The deviation is
one keyed draw per (trip, service date, stop sequence), turned into whole seconds by a triangular
distribution whose bounds depend on the mode. Only exact IEEE 754 operations and a square root are used,
so any language that follows the spec gets the same seconds.

    from null_island import dwell_scatter
    dwell_scatter.deviation(0.064, "bus", 1.0)       # -4 seconds

How lateness carries along a trip and into the next trip of the block is realtime's job (Model.runs);
this module only says how many seconds each dwell is off.
"""
import math

from . import keyed_random

NAME = "dwell-scatter"

# The bounds of the deviation from the scheduled dwell, in seconds at scale 1, by mode: (shortest, longest).
# The most likely deviation is 0. specs/behaviors/dwell-scatter.md#the-distribution says why these numbers.
RANGE = {"subway": (-5, 15), "rail": (-8, 24), "bus": (-8, 24)}

SCALE_DEFAULT = "1"
SCALE_MIN = "0"
SCALE_MAX = "2"


def triangular(u, lo, hi):
    """The triangular distribution on [lo, hi] with its mode at 0, by inversion of u in [0, 1).

    lo <= 0 <= hi. Evaluated in IEEE 754 double arithmetic in exactly this order."""
    if lo == hi:
        return 0.0
    if u < (0.0 - lo) / (hi - lo):
        return lo + math.sqrt(u * (hi - lo) * (0.0 - lo))
    return hi - math.sqrt((1.0 - u) * (hi - lo) * hi)


def bounds(mode, scale):
    """(lo, hi): the mode's range times the scale, as doubles."""
    shortest, longest = RANGE[mode]
    return scale * shortest, scale * longest


def deviation(u, mode, scale):
    """Whole seconds added to the scheduled dwell: the triangular draw, rounded half up."""
    lo, hi = bounds(mode, scale)
    return math.floor(triangular(u, lo, hi) + 0.5)


def scale_of(settings):
    return float(dict(settings).get("scale", SCALE_DEFAULT))


def extra(x, date, seed, settings):
    """The deviation at each stop of a trip on a service date (YYYYMMDD), as a tuple of whole seconds.

    x is a realtime.TripTimes. The first and last stops have no dwell and get 0. Each intermediate stop's
    draw is keyed (seed, "dwell-scatter", trip id, service date, stop sequence)."""
    scale = scale_of(settings)
    n = len(x.arr)
    out = [0] * n
    if scale == 0:
        return tuple(out)
    keys = keyed_random.Prefix(seed, NAME, x.trip.trip_id, date)
    for i in range(1, n - 1):
        out[i] = deviation(keys.uniforms(i + 1)[0], x.mode, scale)
    return tuple(out)


def cap(x, settings):
    """The largest deviation any one stop of this trip can get: the upper bound, rounded half up."""
    return math.floor(bounds(x.mode, scale_of(settings))[1] + 0.5)
