"""The null-island command.

    null-island validate [--root DIR]
    null-island gtfs [--root DIR] [--out FILE]
    null-island serve [--root DIR] [--host HOST] [--port PORT]
    null-island viewer-assets [--root DIR]
    null-island streets [--root DIR] [--route ROUTE]

`validate` checks the world against every rule in specs/world/validation.md. It prints one line per
failure, `<code> <world id or record path>: <what is wrong>`, then a summary. Exits 1 on any failure.

`gtfs` validates the world, then writes the GTFS Schedule zip of specs/feeds/gtfs-schedule.md to
dist/gtfs/schedule.zip under the repo root, or to --out. It writes nothing if the world fails.

`serve` validates the world, builds the schedule in memory and serves the endpoints of
specs/api/endpoints.md over plain HTTP on --port, or the PORT environment variable, default 8080.
The map viewer is at /. It needs the pinned third-party files that `viewer-assets` fetches.

`viewer-assets` downloads the map viewer's pinned third-party files into dist/viewer/vendor/ under the
repo root and checks each against its SHA-384 hash (specs/screens/map-viewer.md#assets). Files already
there with the right hash are kept. Exits 1 if any file could not be fetched or did not match.

`streets` prints the counts of the street model of specs/world/streets.md: roads, intersections, segments and
the segments each bus route runs on. With --route (such as bus-7) it prints that route's segments and the
intersections it crosses, in order, in each direction, with metres along the shape.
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
    t.set_defaults(func=cmd_streets)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
