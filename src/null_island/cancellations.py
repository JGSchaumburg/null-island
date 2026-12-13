"""Cancellations and skipped stops: specs/behaviors/disruption.md#cancellations.

A `cancellations` record picks trips by route, direction, service and the period of their scheduled first
departure. With `rate` below 1, a matching trip is picked when one keyed draw per (trip, service date) is
below the rate. A record without `stops` cancels the trips it picks whole. A record with `stops` makes them
skip those stops and still run.

    from null_island import cancellations
    cancellations.picked(0.1, 0.0123)      # True

What a cancelled trip or a skipped stop does to the timeline is the framework's (realtime.Model.runs); this
module only says which trips and stops one record touches.
"""
from . import keyed_random


def picked(rate, u):
    """Whether a trip is picked by a record's rate, from its uniform u in [0, 1)."""
    return u < rate


class Cancel:
    """One cancellations record, ready to apply to trips. rec is a disruptions.CancelRecord."""

    def __init__(self, rec):
        self.rec = rec
        self._masks = {}          # (pattern shape id, service id) -> stops skipped, by index, or None

    def _match(self, x):
        """None when the record cannot touch the trip's pattern and service; otherwise the stops it skips, as a
        tuple of booleans, or () for a whole-trip cancellation. Before the time-of-day rule and the draw."""
        trip = x.trip
        key = (trip.pattern.shape_id, trip.service_id)
        if key not in self._masks:
            rec = self.rec
            ok = (trip.route_id in rec.routes
                  and (rec.direction is None or trip.direction_id == rec.direction)
                  and (rec.services is None or trip.service_id in rec.services))
            got = None
            if ok and rec.stops is None:
                got = ()
            elif ok:
                places = set(rec.places(trip.route_id))
                n = len(trip.stop_times)
                mask = tuple(0 < i < n - 1 and st.stop.place in places for i, st in enumerate(trip.stop_times))
                got = mask if any(mask) else None
            self._masks[key] = got
        return self._masks[key]

    def affects(self, x, date, seed):
        """Whether the record touches one trip on a service date (YYYYMMDD): it matches, its scheduled first
        departure is inside a period, and its draw is below the rate."""
        if self._match(x) is None:
            return False
        periods = self.rec.periods
        if periods is not None and not any(a <= x.dep[0] < b for a, b in periods):
            return False
        rate = self.rec.rate
        return rate >= 1 or picked(rate, keyed_random.uniform(seed, self.rec.id, x.trip.trip_id, date))

    def cancels(self, x, date, seed):
        """Whether the record cancels the whole trip."""
        return self.rec.stops is None and self.affects(x, date, seed)

    def skips(self, x, date, seed):
        """The stops of the trip it skips, as a tuple of booleans, or None when it skips none."""
        if self.rec.stops is None or not self.affects(x, date, seed):
            return None
        return self._match(x)

    def day_stats(self, runs):
        """Columns for tools/factor_stats.py: trips cancelled and stops skipped among a mode's runs."""
        return {"Trips cancelled": f"{sum(1 for r in runs if r.cancelled):,}",
                "Stops skipped": f"{sum(sum(r.skip) for r in runs if r.skip):,}"}
