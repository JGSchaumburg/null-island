#!/usr/bin/env python3
"""How late SimTA runs over one whole service day under a profile, by mode, against another profile.

    python tools/factor_stats.py                              # realistic against baseline, Monday 2027-03-01
    python tools/factor_stats.py --profile dwell-scatter:scale=2 --date 2027-03-06 --seed 1

Prints a Markdown table, one row per mode and profile. It reads the same actual timeline the realtime
feeds report (realtime.Model.runs), so it counts every stop event of the day, not samples of the feed.
A stop event is the departure lateness at each stop of a trip but the last, and the arrival lateness at
the last, as in specs/behaviors/dwell-scatter.md#expected-envelope. A cancelled trip is not a trip run, and a
skipped stop is not a stop event.

Columns: trips run, stop events, mean lateness, 95th percentile, the worst, the share on time within
60 seconds, the share on time by the common one minute early to five minutes late rule, and the trips
that were ever five minutes or more late. A factor's module may add its own columns (number of
incidents, trips cancelled) with a function day_stats(runs) that returns {column: value} for a list of
realtime.Run; the script calls it for each mode under each profile that has the factor on that date.

Standard library and the null_island package only. Nothing is written.
"""
import argparse
import datetime
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODES = ("subway", "rail", "bus")
BASE_COLUMNS = ("Trips", "Stop events", "Mean", "95th pct", "Worst", "On time (60 s)",
                "On time (-1 to +5 min)", "Trips 5+ min late")


def day_runs(model, profile, seed, date):
    """Every trip of the service date as it runs under the profile: {mode: [Run]}, and the active parts."""
    from null_island import realtime
    perturb = model.perturbation(profile, seed)
    active = perturb.active(date) if perturb is not None else ()
    on = (perturb, active) if active else None
    out = {}
    for sid in model.active(date):
        for block in model.blocks.get(sid, ()):
            for run in model.runs(block, date, on):
                out.setdefault(run.x.mode, []).append(run)
    return out, (perturb, active)


def percentile(sorted_values, p):
    """The value at rank floor(p * n) of a sorted list, as the dwell scatter envelope measures it."""
    return sorted_values[min(len(sorted_values) - 1, int(p * len(sorted_values)))]


def stats(runs):
    """The base columns for a list of runs. Cancelled trips and skipped stops are left out."""
    runs = [r for r in runs if not r.cancelled]
    events = sorted(e for r in runs for i, e in enumerate(r.late) if r.skip is None or not r.skip[i])
    n = len(events)
    if not n:
        return dict.fromkeys(BASE_COLUMNS, "")
    return {
        "Trips": f"{len(runs):,}",
        "Stop events": f"{n:,}",
        "Mean": f"{sum(events) / n:.0f} s",
        "95th pct": f"{percentile(events, 0.95)} s",
        "Worst": f"{events[-1]} s",
        "On time (60 s)": f"{100 * sum(1 for e in events if e <= 60) / n:.0f}%",
        "On time (-1 to +5 min)": f"{100 * sum(1 for e in events if -60 <= e <= 300) / n:.0f}%",
        "Trips 5+ min late": f"{sum(1 for r in runs if max(r.late) >= 300):,}",
    }


def table(model, profiles_and_seeds, date):
    """The Markdown table for (profile, seed) pairs on a service date (an ordinal)."""
    rows, extra = [], []
    for profile, seed in profiles_and_seeds:
        by_mode, (perturb, active) = day_runs(model, profile, seed, date)
        hooks = [perturb.parts[k][1].day_stats for k in active
                 if hasattr(perturb.parts[k][1], "day_stats")] if perturb else []
        for mode in MODES:
            runs = by_mode.get(mode, [])
            row = {"Mode": mode, "Profile": profile.canonical, **stats(runs)}
            for hook in hooks:
                for col, value in hook(runs).items():
                    row[col] = value
                    if col not in extra:
                        extra.append(col)
            rows.append(row)
    rows.sort(key=lambda r: MODES.index(r["Mode"]))
    cols = ("Mode", "Profile", *BASE_COLUMNS, *extra)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--profile", default="realistic", help="the profile to measure (default: realistic)")
    parser.add_argument("--against", default="baseline", help="the profile to compare with (default: baseline)")
    parser.add_argument("--date", default="2027-03-01", help="the service date, YYYY-MM-DD (default: 2027-03-01, a Monday)")
    parser.add_argument("--seed", type=int, help="the seed (default: each profile's pinned seed)")
    parser.add_argument("--root", default=str(ROOT), help="the repo root (default: the repo this script is in)")
    args = parser.parse_args(argv)

    from null_island import profiles, realtime, schedule, world
    try:
        date = datetime.date.fromisoformat(args.date)
        wanted = [profiles.parse(args.profile)]
        if args.against and args.against != args.profile:
            wanted.append(profiles.parse(args.against))
    except profiles.UnknownName as e:
        print(f"factor_stats: no named profile or factor called {e.name}; known: "
              f"{', '.join(sorted(profiles.NAMED) + sorted(profiles.FACTORS))}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"factor_stats: {e}", file=sys.stderr)
        return 2
    model = realtime.Model(schedule.build(world.load(args.root)))
    ordinal = date.toordinal()
    if not model.active(ordinal):
        print(f"factor_stats: no service runs on {args.date} (the calendar runs "
              f"{datetime.date.fromordinal(model.first_day)} to {datetime.date.fromordinal(model.last_day)})",
              file=sys.stderr)
        return 2
    pairs = [(p, p.pinned_seed if args.seed is None else args.seed) for p in wanted]
    print(f"Service date {args.date} ({date.strftime('%A')}), "
          + ", ".join(f"{p.canonical} seed {s}" for p, s in pairs) + ". Lateness in seconds.\n")
    print(table(model, pairs, ordinal))
    return 0


if __name__ == "__main__":
    sys.exit(main())
