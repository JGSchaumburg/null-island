#!/usr/bin/env python3
"""Call every endpoint of a running Null Island service and check what it answers (CI check 6).

    python3 tools/image/check.py BASE_URL --manifest src/null_island/viewer/vendor.json \
        --pinned <sha256 of baseline vehicle-positions at 2027-03-01T08:00:00Z>

Waits up to --wait seconds for /healthz, then fetches every endpoint of specs/api/endpoints.md for a
fixed `at`, the viewer page and its files, and every file in the viewer's manifest under
/viewer/vendor/. Each must answer 200 with its content type. The `baseline` VehiclePositions bytes
must match --pinned, `realistic` must differ from them, and the default profile must be `realistic`.
The page must be `no-cache` and name each of its own /viewer/ files with a `?v=` version, and a versioned
file must be cached `immutable` (specs/api/endpoints.md#caching). Every request is sent with
`Accept-Encoding: identity`, as urllib sends it, so each body and the pin are the uncompressed bytes. Then each
feed is fetched again accepting gzip and must come back gzip-encoded, varying by Accept-Encoding, and decode to
those bytes (specs/api/endpoints.md#compression).

Prints one line per request, `<status> <content type> <bytes> <path>`, and an `::error::` line per
failure, then exits 1 if there was any. Standard library only, so it also runs inside the image.
"""
import argparse
import gzip
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

AT = "2027-03-01T08:00:00Z"
TODS_DATE = "2027-03-01"   # the start date of the TODS export it fetches
FEEDS = ("vehicle-positions", "trip-updates", "alerts")
PROTOBUF = "application/x-protobuf"
GEOJSON = "application/geo+json"
VENDOR_TYPES = {".js": "text/javascript", ".css": "text/css", ".proto": "text/plain", ".pbf": PROTOBUF}


def fetch(base, path, headers=None):
    """(status, media type without parameters, headers, body) for a GET of base + path, the body as sent."""
    request = urllib.request.Request(base + path, headers={"Accept-Encoding": "identity", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return r.status, r.headers.get_content_type(), r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get_content_type(), e.headers, e.read()


def wait(base, seconds):
    deadline = time.monotonic() + seconds
    while True:
        try:
            if fetch(base, "/healthz")[0] == 200:
                return True
        except OSError:
            pass
        if time.monotonic() > deadline:
            return False
        time.sleep(0.5)


def requests(manifest):
    """Every (path, content type) to check."""
    now = int(time.time())
    out = [("/healthz", "text/plain"), ("/version", "application/json"),
           ("/gtfs/schedule.zip", "application/zip"), (f"/gtfs/tods.zip?date={TODS_DATE}", "application/zip"),
           ("/world/map.geojson", GEOJSON), ("/world/alignments.geojson", GEOJSON), ("/world/streets.geojson", GEOJSON),
           ("/", "text/html"), ("/viewer/viewer.js", "text/javascript"), ("/viewer/viewer.css", "text/css"),
           ("/viewer/buildings.geojson", GEOJSON)]
    for feed in FEEDS:
        out += [(f"/gtfs-rt/{feed}?at={AT}", PROTOBUF), (f"/gtfs-rt/{feed}?at={AT}&format=json", "application/json")]
    out.append((f"/gtfs-rt/vehicle-positions?at={AT}&from={now}&speed=10", PROTOBUF))
    out.append((f"/gtfs-rt/vehicle-positions?at={AT}&non_revenue=1", PROTOBUF))   # the non-revenue flag
    for profile in ("baseline", "realistic"):
        p = f"/p/{profile}"
        out += [(f"{p}/", "text/html"), (p, "text/html"), (f"{p}/version", "application/json"),
                (f"{p}/gtfs/schedule.zip", "application/zip"), (f"{p}/gtfs/tods.zip?date={TODS_DATE}", "application/zip"),
                (f"{p}/world/map.geojson", GEOJSON),
                (f"{p}/world/alignments.geojson", GEOJSON), (f"{p}/world/streets.geojson", GEOJSON)]
        out += [(f"{p}/gtfs-rt/{feed}?at={AT}", PROTOBUF) for feed in FEEDS]
    for entry in manifest:
        path = entry["path"]
        out.append(("/viewer/vendor/" + urllib.parse.quote(path), VENDOR_TYPES[path[path.rfind("."):]]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base", help="the service's base URL, e.g. http://127.0.0.1:8080")
    ap.add_argument("--manifest", required=True, help="the viewer's vendor.json")
    ap.add_argument("--pinned", required=True, help="sha256 of baseline vehicle-positions at " + AT)
    ap.add_argument("--wait", type=float, default=120, help="seconds to wait for /healthz (default 120)")
    args = ap.parse_args(argv)
    base = args.base.rstrip("/")
    with open(args.manifest, encoding="utf-8") as fh:
        manifest = json.load(fh)["files"]

    failures = []

    def fail(message):
        failures.append(message)
        print(f"::error::{message}", flush=True)

    if not wait(base, args.wait):
        fail(f"{base}/healthz did not answer 200 within {args.wait:g} s")
        return 1

    bodies = {}
    for path, media_type in requests(manifest):
        status, got, headers, body = fetch(base, path)
        print(f"{status} {got} {len(body)} {path}", flush=True)
        bodies[path] = (headers, body)
        if status != 200:
            fail(f"{path} answered {status}")
        elif got != media_type:
            fail(f"{path} has content type {got}, expected {media_type}")
        elif not body:
            fail(f"{path} has an empty body")

    page = bodies["/"][1].decode("utf-8", "replace")
    for entry in manifest:
        if entry["path"].endswith((".js", ".css")) and f"/viewer/vendor/{entry['path']}" not in page:
            fail(f"the viewer page does not link /viewer/vendor/{entry['path']}")

    # The page is always revalidated; its files are addressed by content and cached forever.
    if bodies["/"][0].get("Cache-Control") != "no-cache":
        fail(f"the viewer page has Cache-Control {bodies['/'][0].get('Cache-Control')}, expected no-cache")
    refs = re.findall(r'(?:src|href)="(/viewer/[^"]*)"', page)
    unversioned = [u for u in refs if not re.search(r"\?v=[0-9a-f]{12}$", u)]
    if not refs or unversioned:
        fail(f"the viewer page names /viewer/ files without a version: {unversioned or 'none at all'}")
    script = next((u for u in refs if u.startswith("/viewer/viewer.js?v=")), None)
    if script is None:
        fail("the viewer page does not load a versioned /viewer/viewer.js")
    else:
        status, _, headers, _ = fetch(base, script)
        print(f"{status} {headers.get('Cache-Control')} {script}", flush=True)
        if status != 200 or "immutable" not in (headers.get("Cache-Control") or ""):
            fail(f"{script} answered {status} with Cache-Control {headers.get('Cache-Control')}, expected immutable")

    # The profiles: baseline's bytes are pinned (specs/behaviors/determinism.md#history-is-frozen),
    # realistic differs from them, and the default profile is realistic.
    vp = "/gtfs-rt/vehicle-positions?at=" + AT
    baseline = bodies["/p/baseline" + vp][1]
    got = hashlib.sha256(baseline).hexdigest()
    print(f"baseline vehicle-positions at {AT}: {got}")
    if got != args.pinned:
        fail(f"baseline bytes changed: {got}, pinned {args.pinned}")
    if bodies["/p/realistic" + vp][1] == baseline:
        fail("realistic is the same as baseline")
    if bodies[vp][1] != bodies["/p/realistic" + vp][1]:
        fail("the default profile's bytes differ from realistic's")
    if bodies[vp][0].get("Null-Island-Profile") != "realistic":
        fail("the default profile is not realistic")
    # The feeds with gzip decode to the bytes sent without it.
    for path in [f"/gtfs-rt/{feed}?at={AT}{fmt}" for feed in FEEDS for fmt in ("", "&format=json")]:
        status, _, headers, wire = fetch(base, path, {"Accept-Encoding": "gzip"})
        plain = bodies[path][1]
        encoded = headers.get("Content-Encoding") == "gzip"
        print(f"{status} gzip {len(wire)} of {len(plain)} {path}", flush=True)
        if status != 200 or "Accept-Encoding" not in (headers.get("Vary") or ""):
            fail(f"{path} with gzip answered {status} with Vary {headers.get('Vary')}")
        elif len(plain) >= 1024 and not encoded:
            fail(f"{path} was not sent with gzip to a client that accepts it")
        elif (gzip.decompress(wire) if encoded else wire) != plain:
            fail(f"{path} with gzip decodes to other bytes than without it")
    version = json.loads(bodies["/version"][1])
    print(f"version: feed {version['feed_version']}, service {version['service_version']}")

    print(f"{len(bodies)} requests, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
