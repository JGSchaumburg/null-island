#!/usr/bin/env python3
"""Apply the validator gate of specs/feeds/gtfs-schedule.md to a GTFS validator JSON report.

    python3 tools/gtfs-validator/gate.py REPORT [--allow FILE] [--system-errors FILE] [--version V]

REPORT is the validator's report.json. The gate passes when every notice of severity ERROR has a code
in the allowlist (--allow, default allowed-notices.txt beside this script) and the system errors
report, if given, holds no notices. With --version, the report must come from that validator version.

It prints every notice code by severity with its count, marks the allowed ones, and exits 0 if the gate
passes, 1 if it fails, and 2 if a file cannot be read. Standard library only.
"""
import argparse
import json
import os
import re
import sys

SEVERITIES = ["ERROR", "WARNING", "INFO"]
CODE = re.compile(r"^[a-z0-9_]+$")
DEFAULT_ALLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "allowed-notices.txt")


class GateError(Exception):
    """A file the gate needs is missing or malformed."""


def read_allowlist(path):
    """Return {code: reason} from an allowlist file: one code per line, `# reason` after it."""
    allowed = {}
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError as e:
        raise GateError(f"cannot read allowlist {path}: {e.strerror}")
    for number, line in enumerate(lines, 1):
        code, _, reason = line.partition("#")
        code = code.strip()
        if not code:
            continue
        if not CODE.match(code):
            raise GateError(f"{path}:{number}: not a notice code: {code!r}")
        if not reason.strip():
            raise GateError(f"{path}:{number}: {code} has no reason; write it after a #")
        allowed[code] = reason.strip()
    return allowed


def read_json(path, what):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as e:
        raise GateError(f"cannot read {what} {path}: {e.strerror}")
    except ValueError as e:
        raise GateError(f"{what} {path} is not JSON: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("notices"), list):
        raise GateError(f"{what} {path} has no notices list")
    return data


def gate(report, allowed, system_errors=None, version=None):
    """Return (passed, lines): the outcome and the summary to print."""
    lines = []
    failures = []
    got_version = report.get("summary", {}).get("validatorVersion", "unknown")
    if version is not None and got_version != version:
        failures.append(f"report is from validator {got_version}, not the pinned {version}")

    notices = sorted(report["notices"],
                     key=lambda n: (SEVERITIES.index(n["severity"]) if n["severity"] in SEVERITIES else 9,
                                    n["code"]))
    total = sum(n.get("totalNotices", 0) for n in notices)
    lines.append(f"gtfs-validator {got_version}: {len(notices)} notice codes, {total} notices")
    allowed_seen = set()
    blocking = []
    for n in notices:
        mark = ""
        if n["severity"] == "ERROR":
            if n["code"] in allowed:
                allowed_seen.add(n["code"])
                mark = "  (allowed)"
            else:
                blocking.append(n)
                mark = "  (fails the gate)"
        lines.append(f"  {n['severity']:<7} {n['code']} {n.get('totalNotices', '?')}{mark}")
    for code in sorted(set(allowed) - allowed_seen):
        lines.append(f"  note: allowed code {code} was not reported")

    if blocking:
        failures.append("ERROR notices not in the allowlist: " + ", ".join(n["code"] for n in blocking))
    if system_errors is not None and system_errors["notices"]:
        codes = sorted({n.get("code", "?") for n in system_errors["notices"]})
        failures.append("the validator reported system errors: " + ", ".join(codes))

    if failures:
        lines.extend(f"gate: FAIL, {f}" for f in failures)
    elif allowed_seen:
        lines.append("gate: PASS, the only ERROR notices are allowed: " + ", ".join(sorted(allowed_seen)))
    else:
        lines.append("gate: PASS, no notices of severity ERROR")
    return not failures, lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("report", help="the validator's report.json")
    parser.add_argument("--allow", default=DEFAULT_ALLOW, help="allowlist file (default: %(default)s)")
    parser.add_argument("--system-errors", help="the validator's system_errors.json")
    parser.add_argument("--version", help="the pinned validator version the report must come from")
    args = parser.parse_args(argv)
    try:
        allowed = read_allowlist(args.allow)
        report = read_json(args.report, "report")
        system_errors = read_json(args.system_errors, "system errors report") if args.system_errors else None
    except GateError as e:
        print(f"gate: {e}", file=sys.stderr)
        return 2
    passed, lines = gate(report, allowed, system_errors, args.version)
    print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
