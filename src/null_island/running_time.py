"""Running-time delays: specs/behaviors/disruption.md#running-time-delays.

A `delays` record adds whole seconds to the running time of the segments of its stretch, on its routes, in
its direction, services and periods. When `low_s` and `high_s` differ, each segment's seconds are one keyed
draw per (trip, service date, stop sequence of the segment's first stop), uniform from low to high
inclusive. Only exact operations are used.

    from null_island import running_time
    running_time.seconds(0.17210493118001413, 60, 120)      # 70

How the seconds turn into lateness is the framework's (realtime.Model.runs); this module only says how
many seconds each segment of one trip gets.
"""
import math

from . import keyed_random


def seconds(u, low, high):
    """Whole seconds from low to high inclusive, from a uniform u in [0, 1)."""
    return low + math.floor(u * (high - low + 1))


class Delay:
    """One delays record, ready to apply to trips. rec is a disruptions.DelayRecord."""

    def __init__(self, rec):
        self.rec = rec
        self._masks = {}          # (pattern shape id, service id) -> segments of the stretch, by index

    def _stretch(self, x):
        """The segments of the trip's stretch, as a tuple of booleans, before the time-of-day rule."""
        trip = x.trip
        key = (trip.pattern.shape_id, trip.service_id)
        got = self._masks.get(key)
        if got is None:
            rec = self.rec
            n = len(x.arr)
            ok = (trip.route_id in rec.routes
                  and (rec.direction is None or trip.direction_id == rec.direction)
                  and (rec.services is None or trip.service_id in rec.services))
            if not ok:
                got = (False,) * (n - 1)
            elif rec.between is None:
                got = (True,) * (n - 1)
            else:
                places = [st.stop.place for st in trip.stop_times]
                ends = rec.places(trip.route_id)
                if not all(p in places for p in ends):
                    got = (False,) * (n - 1)
                else:
                    i, j = sorted(places.index(p) for p in ends)
                    got = tuple(i <= k < j for k in range(n - 1))
            self._masks[key] = got
        return got

    def segments(self, x):
        """The indices of the segments of one trip that get a delay: in the stretch, departing in a period."""
        mask = self._stretch(x)
        periods = self.rec.periods
        return tuple(k for k, on in enumerate(mask)
                     if on and (periods is None or any(a <= x.dep[k] < b for a, b in periods)))

    def running(self, x, date, seed):
        """Seconds added to each segment of a trip on a service date (YYYYMMDD), as a tuple of n - 1."""
        out = [0] * (len(x.arr) - 1)
        segs = self.segments(x)
        if not segs:
            return out
        low, high = self.rec.low, self.rec.high
        if low == high:
            for k in segs:
                out[k] = low
            return out
        keys = keyed_random.Prefix(seed, self.rec.id, x.trip.trip_id, date)
        for k in segs:
            out[k] = seconds(keys.uniforms(k + 1)[0], low, high)
        return out

    def bound(self, x):
        """The most this record adds to one trip's lateness: high_s on each segment it can delay."""
        return self.rec.high * len(self.segments(x))
