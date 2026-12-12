"""The null-island command.

    null-island validate [--root DIR]
    null-island gtfs [--root DIR] [--out FILE]

`validate` checks the world against every rule in specs/world/validation.md. It prints one line per
failure, `<code> <world id or record path>: <what is wrong>`, then a summary. Exits 1 on any failure.

`gtfs` validates the world, then writes the GTFS Schedule zip of specs/feeds/gtfs-schedule.md to
dist/gtfs/schedule.zip under the repo root, or to --out. It writes nothing if the world fails.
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
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
