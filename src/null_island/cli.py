"""The null-island command.

    null-island validate [--root DIR]
    null-island gtfs [--root DIR] [--out FILE]
    null-island tods [--root DIR] [--date YYYY-MM-DD] [--out FILE] [--applied FILE]
    null-island serve [--root DIR] [--host HOST] [--port PORT]
    null-island viewer-assets [--root DIR]
    null-island streets [--root DIR] [--route ROUTE] [--depot DEPOT]
    null-island traffic --route ROUTE --period PERIOD [--date YYYY-MM-DD] [--profile PROFILE] [--root DIR]

`validate` checks the world against every rule in specs/world/validation.md. It prints one line per
failure, `<code> <world id or record path>: <what is wrong>`, then a summary. Exits 1 on any failure.

`gtfs` validates the world, then writes the GTFS Schedule zip of specs/feeds/gtfs-schedule.md to
dist/gtfs/schedule.zip under the repo root, or to --out. It writes nothing if the world fails.

`tods` validates the world, then writes the TODS 2.1.0 export of specs/behaviors/non-revenue.md#the-operations-feeds
to dist/gtfs/tods.zip under the repo root, or to --out: the same bytes /gtfs/tods.zip serves for that --date, the
first of the seven service dates its vehicle assignments cover (default 2027-03-01, a Monday). --applied also writes
the schedule zip with the supplements applied by the standard's rules, for the GTFS validator.

`serve` validates the world, builds the schedule in memory and serves the endpoints of
specs/api/endpoints.md over plain HTTP on --port, or the PORT environment variable, default 8080.
The map viewer is at /. It needs the pinned third-party files that `viewer-assets` fetches.

`viewer-assets` downloads the map viewer's pinned third-party files into dist/viewer/vendor/ under the
repo root and checks each against its SHA-384 hash (specs/screens/map-viewer.md#assets). Files already
there with the right hash are kept. Exits 1 if any file could not be fetched or did not match.

`streets` prints the counts of the street model of specs/world/streets.md: roads, intersections, segments and
the segments each bus route runs on. With --route (such as bus-7) it prints that route's segments and the
intersections it crosses, in order, in each direction, with metres along the shape. With --depot (such as
waypoint-garage) it prints each pull-out and pull-in of that bus depot (specs/behaviors/non-revenue.md#the-vehicle-day):
its gate and stop, its length, its planned time in each service and period, and its segments and intersections.

`traffic` prints, for a bus route and a period on a service date, each segment's speed and each mid-trip
intersection's wait in force, in order along the route in each direction, each with the record that decided it
(specs/behaviors/traffic.md#the-typical-day): the typical day, and the slowdowns and waits records the profile
picks on that date, which replace it for the passes they affect. It draws nothing.
"""
import argparse
import os
import sys

from . import gtfs, validate, world


def cmd_validate(args):
    try:
        w = world.load(args.root)
    except FileNotFoundError as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    problems = validate.run(w)
    print(f"world: {validate.summary(w)}")
    for p in problems:
        print(p)
    if problems:
        codes = sorted({p.code for p in problems}, key=list(validate.RULES).index)
        print(f"world: FAIL, {len(problems)} problems ({', '.join(codes)})")
        return 1
    print(f"world: PASS, {len(validate.RULES)} rules")
    return 0


def cmd_gtfs(args):
    try:
        w = world.load(args.root)
    except FileNotFoundError as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    problems = validate.run(w)
    if problems:
        for p in problems:
            print(p)
        print(f"gtfs: not built, the world has {len(problems)} problems (run null-island validate)")
        return 1
    texts = gtfs.files(w)
    data = gtfs.zip_bytes(texts)
    out = args.out or os.path.join(w.root, "dist", "gtfs", "schedule.zip")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(data)
    rows = {name: text.count("\n") - 1 for name, text in texts.items()}
    version = texts["feed_info.txt"].splitlines()[1].split(",")[5]
    print(f"gtfs: feed_version {version}; " + "; ".join(f"{n} {c}" for n, c in rows.items()))
    print(f"gtfs: wrote {out}, {len(data)} bytes")
    return 0


def cmd_tods(args):
    import datetime

    from . import realtime, schedule, tods

    try:
        w = world.load(args.root)
    except FileNotFoundError as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    try:
        start = datetime.date.fromisoformat(args.date)
    except ValueError:
        print(f"null-island: --date must be YYYY-MM-DD, not {args.date}", file=sys.stderr)
        return 2
    problems = validate.run(w)
    if problems:
        for p in problems:
            print(p)
        print(f"tods: not built, the world has {len(problems)} problems (run null-island validate)")
        return 1
    export = tods.Export(realtime.Model(schedule.build(w)))
    if args.date != start.isoformat() or not export.in_range(start):
        print(f"null-island: --date {args.date} is not a date in the calendar", file=sys.stderr)
        return 2
    texts = export.files(start)
    writes = [(args.out or os.path.join(w.root, "dist", "gtfs", "tods.zip"), gtfs.zip_bytes(texts))]
    if args.applied:
        writes.append((args.applied, gtfs.zip_bytes(tods.apply(gtfs.files(w), texts))))
    for out, data in writes:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(data)
    rows = {name: text.count("\n") - 1 for name, text in texts.items()}
    print(f"tods: TODS {tods.VERSION} from {start.isoformat()}; " + "; ".join(f"{n} {c}" for n, c in rows.items()))
    for out, data in writes:
        print(f"tods: wrote {out}, {len(data)} bytes")
    return 0


def cmd_serve(args):
    import time

    import uvicorn

    from . import service

    began = time.perf_counter()
    try:
        app = service.create_app(args.root)
    except (FileNotFoundError, RuntimeError) as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    port = args.port if args.port is not None else int(os.environ.get("PORT", "8080"))
    missing = app.app.state.service.viewer.missing
    if missing:
        print(f"serve: the map viewer lacks {len(missing)} pinned files; run null-island viewer-assets",
              file=sys.stderr, flush=True)
    print(f"serve: built in {time.perf_counter() - began:.1f} s; listening on http://{args.host}:{port}",
          file=sys.stderr, flush=True)
    uvicorn.run(app, host=args.host, port=port, log_level="info", access_log=True, server_header=False)
    return 0


def cmd_viewer_assets(args):
    from .viewer import fetch_vendor

    try:
        root = world.find_root(args.root or ".")
    except FileNotFoundError as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    failed = fetch_vendor(root)
    print(f"viewer-assets: {'FAIL, ' + str(failed) + ' files' if failed else 'all files present and checked'}")
    return 1 if failed else 0


def cmd_streets(args):
    from . import streets

    try:
        w = world.load(args.root)
    except FileNotFoundError as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    st = streets.build(w)
    grid = sum(1 for i in st.intersections.values() if all(r.startswith("grid-") for r in i.roads))
    used = {s for p in st.patterns.values() for s in p.segments}
    detour = {s for p in st.detours.values() for s in p.segments}
    print(f"streets: {len(st.roads)} roads; {len(st.intersections)} intersections, {grid} on the downtown grid; "
          f"{len(st.segments)} segments; {len(used)} with a scheduled bus, {len(detour - used)} more on detour paths")
    for sid, path in st.patterns.items():
        print(f"  {sid}: {len(path.runs)} segments, {len(path.mid_trip())} intersections mid-trip, {path.length:.0f} m")
    for rid, path in st.detours.items():
        print(f"  detour {rid}: {len(path.runs)} segments, {len(path.mid_trip())} intersections mid-trip, "
              f"{path.length:.0f} m")
    for sid, why in st.unmatched.items():
        print(f"  {sid}: not matched: {why}")
    if args.depot:
        bad = print_depot(w, st, args.depot)
        if bad:
            return bad
    if args.route:
        shapes = [s for s in st.patterns if s.startswith(f"route/{args.route}/")]
        if not shapes:
            print(f"null-island: no bus route {args.route!r}", file=sys.stderr)
            return 2
        for sid in shapes:
            path = st.patterns[sid]
            print(f"{sid}")
            events = [(r.start_m, 1, f"segment {r.segment}{'' if r.forward else ' (against its coordinates)'}")
                      for r in path.runs] + [(c.at_m, 0, f"intersection {c.intersection}") for c in path.crossings]
            for at, _, text in sorted(events):
                print(f"  {at:8.1f} m  {text}")
    return 1 if st.unmatched else 0


def _count(n, noun):
    return f"{n} {noun}{'' if n == 1 else 's'}"


def print_depot(w, st, slug):
    """Print a bus depot's deadheads. Returns 0, or 2 when it is not a bus depot."""
    from . import deadheads, traffic

    if validate.run(w):
        print("null-island: the world has problems (run null-island validate)", file=sys.stderr)
        return 1
    d = deadheads.build(w, tr=traffic.Traffic(w, st))
    depot = f"depot/{slug}"
    if depot not in d.gates:
        print(f"null-island: no bus depot {slug!r}", file=sys.stderr)
        return 2
    names = {f"stop/{r['id']}": r["name"] for r in w.records("stops")}
    services = [s["id"] for s in d.traffic.services]
    periods = [p for _, _, p in d.periods]
    out_s, in_s = d.longest(depot)
    print(f"{depot}: {_count(len(d.gates[depot]), 'gate')}, {_count(len(d.terminals.get(depot, ())), 'terminal')}; "
          f"longest pull-out {out_s} s, longest pull-in {in_s} s")
    for stop in d.terminals.get(depot, ()):
        for dh in (d.pull_out(depot, stop), d.pull_in(depot, stop)):
            if dh is None:
                print(f"  {stop} {names.get(stop, '')}: no road joins it to the depot")
                continue
            times = {(s, p): d.running_time(dh, s, p) for s in services for p in periods}
            if len(set(times.values())) == 1:
                when = f"{next(iter(times.values()))} s in every service and period"
            else:
                when = "; ".join(f"{s} {p} {t} s" for (s, p), t in times.items())
            ends = f"{dh.gate} to {stop}" if dh.kind == "pull-out" else f"{stop} to {dh.gate}"
            print(f"{dh.kind} {ends} ({names.get(stop, '')}): {dh.length:.0f} m, {when}; "
                  f"{_count(len(dh.path.runs), 'segment')}, {_count(len(dh.path.mid_trip()), 'intersection')} "
                  f"mid-path; "
                  f"joins the streets {dh.start.offset:.1f} m from {dh.start.ident} and leaves them "
                  f"{dh.end.offset:.1f} m from {dh.end.ident}")
            events = [(r.start_m, 1, f"segment {r.segment}{'' if r.forward else ' (against its coordinates)'}")
                      for r in dh.path.runs] + [(c.at_m, 0, f"intersection {c.intersection}")
                                                for c in dh.path.crossings]
            for at, _, text in sorted(events):
                print(f"  {at:8.1f} m  {text}")
    return 0


def _share(f):
    return f"{float(f) * 100:g}%"


def describe_speed(seg):
    """One line of what is in force on a segment (traffic.SegmentTraffic)."""
    t = seg.typical
    text = "no speed (rule T5)" if t is None else f"{t.kmh} km/h, street-speeds/{t.record} ({t.level})"
    s = seg.slowdown
    if s is not None:
        speed = f"{s.low_kmh} km/h" if s.low_kmh == s.high_kmh else f"{s.low_kmh} to {s.high_kmh} km/h"
        passes = "every pass" if s.frequency >= 1 else f"{_share(s.frequency)} of passes"
        text += f"; slowed to {speed} on {passes}, slowdowns/{s.record} ({s.level})"
    return text


def describe_wait(x):
    """One line of what is in force at an intersection (traffic.IntersectionTraffic)."""
    t = x.typical
    if t is None:
        text = "no signal"
    elif t.cycle is not None:
        red = float(t.frequency) * t.cycle
        text = (f"signal, red {red:g} s of each {t.cycle} s cycle from {t.offset or 0} s, "
                f"signals/{t.record} ({t.level})")
    else:
        text = f"signal, held {_share(t.frequency)} of passes for {t.low} to {t.high} s, signals/{t.record} ({t.level})"
    wt = x.wait
    if wt is not None:
        text += (f"; held {_share(wt.frequency)} of passes for {wt.low} to {wt.high} s instead, "
                 f"waits/{wt.record} ({wt.level})")
    return text


def cmd_traffic(args):
    import datetime

    from . import profiles, schedule, traffic

    try:
        w = world.load(args.root)
    except FileNotFoundError as e:
        print(f"null-island: {e}", file=sys.stderr)
        return 2
    problems = validate.run(w)
    if problems:
        for p in problems:
            print(p)
        print(f"traffic: the world has {len(problems)} problems (run null-island validate)")
        return 1
    try:
        datetime.date.fromisoformat(args.date)
    except ValueError:
        print(f"null-island: --date {args.date!r} is not YYYY-MM-DD", file=sys.stderr)
        return 2
    if args.period not in {p["id"] for p in w.records("periods")}:
        print(f"null-island: no period {args.period!r}", file=sys.stderr)
        return 2
    d = schedule.build(w).disruptions
    try:
        profile = profiles.parse(args.profile, {**profiles.FACTORS,
                                                **{n: profiles.Factor(n) for n in d.factor_names()}})
    except ValueError as e:
        print(f"null-island: --profile: {e}", file=sys.stderr)
        return 2
    t = traffic.Traffic(w, d=d)
    shapes = [s for s in t.places.st.patterns if s.startswith(f"route/{args.route}/")]
    if not shapes:
        print(f"null-island: no bus route {args.route!r}", file=sys.stderr)
        return 2
    picked = frozenset(d.picked(profile, profiles.NAMED))
    service = t.service_on(args.date)
    print(f"traffic: {args.route} in {args.period} on {args.date} ({service or 'no service'}), "
          f"profile {profile.canonical}")
    for sid in shapes:
        path = t.places.st.patterns[sid]
        segs = [t.segment(r.segment, args.period, args.date, picked) for r in path.runs]
        ints = [t.intersection(c.intersection, args.period, args.date, picked) for c in path.mid_trip()]
        speeds = sorted({s.typical.kmh for s in segs if s.typical is not None})
        print(f"{sid}: {len(segs)} segments at {', '.join(f'{k}' for k in speeds) or 'no'} km/h, "
              f"{sum(s.slowdown is not None for s in segs)} slowed; {len(ints)} intersections mid-trip, "
              f"{sum(x.typical is not None for x in ints)} with a signal, {sum(x.wait is not None for x in ints)} "
              f"with a wait")
        events = [(r.start_m, 1, f"segment {r.segment}: {describe_speed(s)}") for r, s in zip(path.runs, segs)]
        events += [(c.at_m, 0, f"intersection {c.intersection}: {describe_wait(x)}")
                   for c, x in zip(path.mid_trip(), ints)]
        for at, _, text in sorted(events):
            print(f"  {at:8.1f} m  {text}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="null-island", description="Tools for the Null Island world.")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check the world against every rule in specs/world/validation.md")
    v.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    v.set_defaults(func=cmd_validate)
    g = sub.add_parser("gtfs", help="build the GTFS Schedule zip of specs/feeds/gtfs-schedule.md")
    g.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    g.add_argument("--out", help="where to write the zip (default: dist/gtfs/schedule.zip under the repo root)")
    g.set_defaults(func=cmd_gtfs)
    o = sub.add_parser("tods", help="build the TODS 2.1.0 export of specs/behaviors/non-revenue.md")
    o.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    o.add_argument("--date", default="2027-03-01",
                   help="the first of the seven service dates of the vehicle assignments (default: 2027-03-01)")
    o.add_argument("--out", help="where to write the zip (default: dist/gtfs/tods.zip under the repo root)")
    o.add_argument("--applied", help="also write the schedule zip with the supplements applied here")
    o.set_defaults(func=cmd_tods)
    r = sub.add_parser("serve", help="serve the feeds and the endpoints of specs/api/endpoints.md")
    r.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    r.add_argument("--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1)")
    r.add_argument("--port", type=int, help="port to listen on (default: $PORT, else 8080)")
    r.set_defaults(func=cmd_serve)
    a = sub.add_parser("viewer-assets", help="download and check the map viewer's pinned third-party files")
    a.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    a.set_defaults(func=cmd_viewer_assets)
    t = sub.add_parser("streets", help="print the street model of specs/world/streets.md")
    t.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    t.add_argument("--route", help="also print this bus route's segments and intersections, such as bus-7")
    t.add_argument("--depot", help="also print this bus depot's pull-outs and pull-ins, such as waypoint-garage")
    t.set_defaults(func=cmd_streets)
    f = sub.add_parser("traffic", help="print the speed and wait in force along a bus route, with the deciding records")
    f.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    f.add_argument("--route", required=True, help="a bus route, such as bus-7")
    f.add_argument("--period", required=True, help="a period id, such as pm-peak")
    f.add_argument("--date", default="2027-03-01", help="a service date YYYY-MM-DD (default: 2027-03-01, a Monday)")
    f.add_argument("--profile", default="realistic", help="the profile whose records apply (default: realistic)")
    f.set_defaults(func=cmd_traffic)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
