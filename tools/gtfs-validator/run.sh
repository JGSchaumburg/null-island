#!/bin/sh
# Run MobilityData's canonical GTFS validator, at the pinned version, on a built GTFS Schedule zip.
#
#     tools/gtfs-validator/run.sh [ZIP] [OUT]
#
# ZIP defaults to dist/gtfs/schedule.zip and OUT to dist/gtfs/validator. The reports land in OUT:
# report.json, report.html and system_errors.json. The script prints the notices by severity and exits
# 1 if any has severity ERROR (the gate in specs/feeds/gtfs-schedule.md#validator-gate).
#
# It runs the validator's container image with Docker. To run the release jar instead, set
# GTFS_VALIDATOR_JAR to the path of gtfs-validator-$VERSION-cli.jar and have Java 17 or later on PATH
# (or set JAVA). Keep the jar out of the Java installation's parent directory: the validator finds its
# rules by scanning the class path and skips jars it takes for part of the Java runtime.
#
# Raising VERSION is its own pull request, so a new notice is never mixed with a world change.
set -eu

VERSION=9.0.1
IMAGE="ghcr.io/mobilitydata/gtfs-validator:$VERSION"

zip=${1:-dist/gtfs/schedule.zip}
out=${2:-dist/gtfs/validator}
[ -f "$zip" ] || { echo "run.sh: no zip at $zip (build it with: null-island gtfs)" >&2; exit 2; }
mkdir -p "$out"
zip_dir=$(cd "$(dirname "$zip")" && pwd)
out_dir=$(cd "$out" && pwd)

if [ -n "${GTFS_VALIDATOR_JAR:-}" ]; then
    case "$GTFS_VALIDATOR_JAR" in
        *"gtfs-validator-$VERSION-cli.jar") ;;
        *) echo "run.sh: GTFS_VALIDATOR_JAR is not gtfs-validator-$VERSION-cli.jar" >&2; exit 2 ;;
    esac
    "${JAVA:-java}" -jar "$GTFS_VALIDATOR_JAR" -i "$zip_dir/$(basename "$zip")" -o "$out_dir" -svu -q
else
    docker run --rm -v "$zip_dir:/in:ro" -v "$out_dir:/out" "$IMAGE" \
        -i "/in/$(basename "$zip")" -o /out -svu -q
fi

python3 - "$out_dir/report.json" "$VERSION" <<'EOF'
import json, sys
report = json.load(open(sys.argv[1]))
notices = sorted(report["notices"], key=lambda n: (["ERROR", "WARNING", "INFO"].index(n["severity"]), n["code"]))
print(f"gtfs-validator {sys.argv[2]}: {len(notices)} notice codes")
for n in notices:
    print(f"  {n['severity']:<7} {n['code']} {n['totalNotices']}")
errors = [n for n in notices if n["severity"] == "ERROR"]
print("gate: FAIL, notices of severity ERROR" if errors else "gate: PASS, no notices of severity ERROR")
sys.exit(1 if errors else 0)
EOF
