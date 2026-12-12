#!/bin/sh
# Run MobilityData's canonical GTFS validator, at the pinned version, on a built GTFS Schedule zip.
#
#     tools/gtfs-validator/run.sh [ZIP] [OUT]
#
# ZIP defaults to dist/gtfs/schedule.zip and OUT to dist/gtfs/validator. The reports land in OUT:
# report.json, report.html and system_errors.json. Then gate.py applies the gate in
# specs/feeds/gtfs-schedule.md#validator-gate: it prints the notices by severity and code and exits 1 on
# any notice of severity ERROR whose code is not in allowed-notices.txt, or on any system error.
#
# It runs the validator's container image with Docker. To run the release jar instead, set
# GTFS_VALIDATOR_JAR to the path of gtfs-validator-$VERSION-cli.jar and have Java 17 or later on PATH
# (or set JAVA). The jar must match JAR_SHA256, the digest of the release asset. CI uses the jar. Keep the jar out of the Java installation's parent directory: the validator finds its
# rules by scanning the class path and skips jars it takes for part of the Java runtime.
#
# Raising VERSION is its own pull request, so a new notice is never mixed with a world change.
set -eu

VERSION=9.0.1
JAR_SHA256=59616efa88ea0abe83feb00bc961f925e7ac6ea5629bf5e0ca8a1cc6cc4e2ccb
JAR_URL="https://github.com/MobilityData/gtfs-validator/releases/download/v$VERSION/gtfs-validator-$VERSION-cli.jar"
IMAGE="ghcr.io/mobilitydata/gtfs-validator:$VERSION"

zip=${1:-dist/gtfs/schedule.zip}
out=${2:-dist/gtfs/validator}
[ -f "$zip" ] || { echo "run.sh: no zip at $zip (build it with: null-island gtfs)" >&2; exit 2; }
mkdir -p "$out"
zip_dir=$(cd "$(dirname "$zip")" && pwd)
out_dir=$(cd "$out" && pwd)
rm -f "$out_dir/report.json" "$out_dir/report.html" "$out_dir/system_errors.json"

if [ -n "${GTFS_VALIDATOR_JAR:-}" ]; then
    case "$GTFS_VALIDATOR_JAR" in
        *"gtfs-validator-$VERSION-cli.jar") ;;
        *) echo "run.sh: GTFS_VALIDATOR_JAR is not gtfs-validator-$VERSION-cli.jar" >&2; exit 2 ;;
    esac
    echo "$JAR_SHA256  $GTFS_VALIDATOR_JAR" | sha256sum -c --quiet - \
        || { echo "run.sh: $GTFS_VALIDATOR_JAR does not match the release digest; download $JAR_URL" >&2; exit 2; }
    "${JAVA:-java}" -jar "$GTFS_VALIDATOR_JAR" -i "$zip_dir/$(basename "$zip")" -o "$out_dir" -svu -q
else
    docker run --rm -v "$zip_dir:/in:ro" -v "$out_dir:/out" "$IMAGE" \
        -i "/in/$(basename "$zip")" -o /out -svu -q
fi

here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/gate.py" "$out_dir/report.json" --system-errors "$out_dir/system_errors.json" --version "$VERSION"
