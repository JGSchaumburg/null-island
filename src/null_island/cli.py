"""The null-island command.

    null-island validate [--root DIR]

Checks the world against every rule in specs/world/validation.md. Prints one line per failure,
`<code> <world id or record path>: <what is wrong>`, then a summary. Exits 1 on any failure.
"""
import argparse
import sys

from . import validate, world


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


def main(argv=None):
    parser = argparse.ArgumentParser(prog="null-island", description="Tools for the Null Island world.")
    sub = parser.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check the world against every rule in specs/world/validation.md")
    v.add_argument("--root", help="the repo root (default: the nearest one at or above the current directory)")
    v.set_defaults(func=cmd_validate)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
