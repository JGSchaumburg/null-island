"""The HTTP service: endpoints, time parameters, errors, caching and CORS as specs/api/endpoints.md says.

Most tests use Starlette's test client with a fake clock. One starts the real command twice on local
ports and fetches every endpoint from both.
"""
import calendar
import gzip
import datetime
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest
from google.transit import gtfs_realtime_pb2 as rt
from starlette.testclient import TestClient

from conftest import REPO
from null_island import geojson, gtfs, profiles, realtime, service, streets, world

AT = "2027-03-01T07:30:00Z"
AT_S = calendar.timegm((2027, 3, 1, 7, 30, 0))
RT = ["/gtfs-rt/vehicle-positions", "/gtfs-rt/trip-updates", "/gtfs-rt/alerts"]


class Clock:
    """A wall clock the test sets, which counts how often it is read."""

    def __init__(self, seconds):
        self.ns = int(seconds * 1_000_000_000)
        self.reads = 0

    def __call__(self):
        self.reads += 1
        return self.ns


@pytest.fixture(scope="module")
def app():
    return service.create_app(REPO, clock=Clock(AT_S + 2.5))


@pytest.fixture(scope="module")
def svc(app):
    return app.app.state.service


@pytest.fixture
def client(app, svc):
    svc.clock.ns = int((AT_S + 2.5) * 1e9)
    return TestClient(app)


def t_of(response):
    msg = rt.FeedMessage()
    msg.ParseFromString(response.content)
    return msg.header.timestamp


def bad(response, parameter):
    assert response.status_code == 400, response.text
    body = response.json()
    assert body["error"] == "bad_parameter" and body["parameter"] == parameter and body["message"]
    assert response.headers["access-control-allow-origin"] == "*"


# -- endpoints


def test_every_endpoint(client):
    want = {
        "/gtfs/schedule.zip": "application/zip",
        "/gtfs/tods.zip": "application/zip",
        "/gtfs-rt/vehicle-positions": "application/x-protobuf",
        "/gtfs-rt/trip-updates": "application/x-protobuf",
        "/gtfs-rt/alerts": "application/x-protobuf",
        "/world/map.geojson": "application/geo+json",
        "/world/alignments.geojson": "application/geo+json",
        "/world/streets.geojson": "application/geo+json",
        "/version": "application/json",
        "/healthz": "text/plain",
    }
    for path, ctype in want.items():
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.headers["content-type"].split(";")[0] == ctype, path
        assert r.headers["access-control-allow-origin"] == "*"
        h = client.head(path)
        assert h.status_code == 200 and h.content == b""
        assert h.headers["content-type"] == r.headers["content-type"]
        assert h.headers["content-length"] == r.headers["content-length"]   # as its GET, gzip or not
    assert client.get("/healthz").text == "ok"


def test_files_are_the_build_byte_for_byte(client):
    w = world.load(REPO)
    version = gtfs.feed_version(REPO)
    r = client.get("/gtfs/schedule.zip")
    assert r.content == gtfs.build(w)
    for name in ("map.geojson", "alignments.geojson"):
        f = client.get(f"/world/{name}")
        assert f.content == (REPO / "world" / name).read_bytes()
        assert f.headers["etag"] == f'"{version}"'
        assert f.headers["cache-control"] == "public, max-age=300"
    f = client.get("/world/streets.geojson")
    assert f.content == streets.build(w).geojson().encode()
    assert f.headers["etag"] == f'"{version}"' and f.headers["cache-control"] == "public, max-age=300"
    assert f.content.decode() == geojson.dumps(json.loads(f.content)["features"])   # canonical form
    assert r.headers["etag"] == f'"{version}"' and r.headers["cache-control"] == "public, max-age=300"


def test_version(client, svc):
    body = client.get("/version").json()
    assert body == {"feed_version": gtfs.feed_version(REPO), "service_version": svc.service_version,
                    "profile": "realistic", "profile_source": "default", "seed": 0, "default_profile": "realistic",
                    "profiles": ["baseline", "realistic"],
                    "factors": ["bus-3-operator-shortage", "bus-7-east-4th-closure", "bus-7-west-4th-closure",
                                "bus-7-west-congestion", "dwell-scatter", "r1-slow-zone", "r2-bridgehead-closure"],
                    "named_profiles": {
                        "baseline": {"pinned_seed": 0, "entries": []},
                        "realistic": {"pinned_seed": 0, "entries": [
                            {"factor": "dwell-scatter", "settings": {}, "start": "2026-12-13", "end": None},
                            {"factor": "bus-3-operator-shortage", "settings": {}, "start": "2026-12-15",
                             "end": None},
                            {"factor": "bus-7-east-4th-closure", "settings": {}, "start": "2026-12-16",
                             "end": "2026-12-23"},
                            {"factor": "bus-7-west-4th-closure", "settings": {}, "start": "2027-01-04",
                             "end": "2027-01-09"},
                            {"factor": "bus-7-west-congestion", "settings": {}, "start": "2026-12-14", "end": None},
                            {"factor": "r1-slow-zone", "settings": {}, "start": "2026-12-14",
                             "end": "2027-02-01"},
                            {"factor": "r2-bridgehead-closure", "settings": {}, "start": "2026-12-15",
                             "end": "2026-12-19"}]}}}


def test_not_found_and_method_not_allowed(client):
    for path in ("/viewer/app.js", "/viewer/vendor/nope.js", "/p/baseline/viewer/viewer.js", "/nope",
                 "/world/other.geojson", "/gtfs-rt/vehicle-positions.pb"):
        r = client.get(path)
        assert r.status_code == 404 and r.json() == {"error": "not_found"}, path
        assert r.headers["access-control-allow-origin"] == "*"
    for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
        for path in ("/healthz", "/gtfs-rt/vehicle-positions", "/nope"):
            r = client.request(method, path)
            assert r.status_code == 405 and r.json() == {"error": "method_not_allowed"}
            assert r.headers["allow"] == "GET, HEAD"
            assert r.headers["access-control-allow-origin"] == "*"


def test_unknown_profile(client):
    r = client.get("/gtfs-rt/vehicle-positions", params={"profile": "storm", "at": AT})
    assert r.status_code == 400
    assert r.json() == {"error": "unknown_factor", "parameter": "profile", "source": "query", "name": "storm",
                        "message": "no profile or factor named storm", "profiles": ["baseline", "realistic"],
                        "factors": ["bus-3-operator-shortage", "bus-7-east-4th-closure", "bus-7-west-4th-closure",
                                    "bus-7-west-congestion", "dwell-scatter", "r1-slow-zone",
                                    "r2-bridgehead-closure"]}
    assert r.headers["access-control-allow-origin"] == "*"


# -- choosing the profile


def cookie(value):
    return {"Cookie": f"{service.COOKIE}={value}"}


def test_profile_by_query_prefix_cookie_and_default(client):
    plain = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "profile": "baseline"})
    for path, kw, source in (
        ("/gtfs-rt/vehicle-positions", {"params": {"at": AT, "profile": "baseline"}}, "query"),
        ("/p/baseline/gtfs-rt/vehicle-positions", {"params": {"at": AT}}, "path"),
        ("/gtfs-rt/vehicle-positions", {"params": {"at": AT}, "headers": cookie("baseline")}, "cookie"),
    ):
        r = client.get(path, **kw)
        assert r.status_code == 200 and r.content == plain.content, source
        assert r.headers["null-island-profile"] == "baseline", source
        assert r.headers["null-island-profile-source"] == source
        assert r.headers["null-island-seed"] == "0"
    # The default is realistic, which is not on schedule at AT.
    r = client.get("/gtfs-rt/vehicle-positions", params={"at": AT})
    assert r.headers["null-island-profile"] == "realistic" and r.headers["null-island-profile-source"] == "default"
    assert r.content != plain.content
    assert r.content == client.get("/p/realistic/gtfs-rt/vehicle-positions", params={"at": AT}).content
    r = client.get("/p/baseline/gtfs-rt/trip-updates", params={"at": AT, "seed": "17", "format": "json"})
    assert r.headers["null-island-seed"] == "17" and r.headers["content-type"] == "application/json"
    assert r.content == client.get("/gtfs-rt/trip-updates", params={"at": AT, "format": "json",
                                                                  "profile": "baseline"}).content


def test_every_profiled_path_under_the_prefix(client):
    for path in (*RT, "/version"):
        r = client.get("/p/baseline" + path, params={"at": AT})
        assert r.status_code == 200, path
        assert r.headers["null-island-profile-source"] == "path"
        h = client.head("/p/baseline" + path, params={"at": AT})
        assert h.status_code == 200 and h.headers["null-island-profile"] == "baseline"


def test_files_under_the_prefix_are_the_same(client):
    for path in ("/gtfs/schedule.zip", "/world/map.geojson", "/world/alignments.geojson", "/world/streets.geojson"):
        plain, prefixed = client.get(path), client.get("/p/baseline" + path)
        assert prefixed.status_code == 200 and prefixed.content == plain.content, path
        for h in ("etag", "cache-control", "content-type"):
            assert prefixed.headers[h] == plain.headers[h], (path, h)
        assert "null-island-profile" not in prefixed.headers and "Cookie" not in prefixed.headers.get("vary", "")
        # The profile is checked there too, and otherwise ignored.
        r = client.get("/p/storm" + path)
        assert r.status_code == 400 and r.json()["error"] == "unknown_factor" and r.json()["source"] == "path"
        bad(client.get("/p/Baseline" + path), "profile")
        # No query parameter or cookie is read there.
        assert client.get(path, params={"profile": "storm"}).status_code == 200
        assert client.get(path, headers=cookie("storm")).status_code == 200
    assert client.get("/p/baseline/world/other.geojson").status_code == 404


def test_paths_not_under_the_prefix(client):
    for path in ("/p/baseline/healthz", "/p/baseline/nope", "/p//gtfs-rt/alerts", "/p/storm/nope",
                 "/p/baseline/viewer/viewer.js"):
        r = client.get(path)
        assert r.status_code == 404 and r.json() == {"error": "not_found"}, path
    # /p/<profile>/ serves the map viewer page (specs/api/endpoints.md#the-profile-prefix).
    for path in ("/p/baseline/", "/p/baseline"):
        assert client.get(path).headers["content-type"].startswith("text/html"), path


def test_prefix_and_query_together_are_a_400(client):
    for value in ("baseline", "storm"):
        r = client.get("/p/baseline/gtfs-rt/alerts", params={"at": AT, "profile": value})
        bad(r, "profile")
        assert r.json()["source"] == "path"
    bad(client.get("/p/baseline/version", params={"profile": "baseline"}), "profile")


def test_the_prefix_is_percent_decoded(client):
    r = client.get("/p/storm%2Cbaseline/gtfs-rt/alerts", params={"at": AT})
    assert r.status_code == 400 and r.json()["name"] == "storm"
    assert client.get("/p/baselin%65/gtfs-rt/alerts", params={"at": AT}).headers["null-island-profile"] == "baseline"


def test_profile_errors(client):
    for value in ("", "Baseline", "baseline,storm", "baseline:seed=1", "a,,b", "x" * 257):
        r = client.get("/gtfs-rt/alerts", params={"at": AT, "profile": value})
        bad(r, "profile")
        assert r.json()["source"] == "query"
    bad(client.get("/gtfs-rt/alerts?profile=baseline&profile=baseline&at=" + AT), "profile")
    r = client.get("/gtfs-rt/alerts", params={"at": AT, "profile": "dwell-scatter,signal-delays"})
    assert r.status_code == 400 and r.json()["error"] == "unknown_factor" and r.json()["name"] == "signal-delays"
    for value in ("dwell-scatter:scale=2.5", "dwell-scatter:scale=-1", "dwell-scatter:scale=x",
                  "dwell-scatter:speed=1", "realistic:scale=1", "realistic,dwell-scatter"):
        bad(client.get("/gtfs-rt/trip-updates", params={"at": AT, "profile": value}), "profile")
    r = client.get("/gtfs-rt/trip-updates", params={"at": AT, "profile": "dwell-scatter:scale=2.0"})
    assert r.status_code == 200 and r.headers["null-island-profile"] == "dwell-scatter:scale=2"


def test_the_cookie_only_fills_a_gap(client):
    # An explicit profile wins and the cookie is not even checked.
    for path, params in (("/gtfs-rt/alerts", {"at": AT, "profile": "baseline"}),
                         ("/p/baseline/gtfs-rt/alerts", {"at": AT})):
        r = client.get(path, params=params, headers=cookie("storm"))
        assert r.status_code == 200 and r.headers["null-island-profile-source"] in ("query", "path")
    r = client.get("/gtfs-rt/alerts", params={"at": AT}, headers=cookie("storm"))
    assert r.status_code == 400 and r.json()["source"] == "cookie" and r.json()["name"] == "storm"
    bad(client.get("/gtfs-rt/alerts", params={"at": AT}, headers=cookie("Baseline")), "profile")
    # The value is percent-decoded.
    r = client.get("/gtfs-rt/alerts", params={"at": AT}, headers=cookie("storm%2Cbaseline"))
    assert r.status_code == 400 and r.json()["name"] == "storm"
    # Other cookies are not the profile.
    r = client.get("/gtfs-rt/alerts", params={"at": AT}, headers={"Cookie": "other=storm"})
    assert r.headers["null-island-profile-source"] == "default"


def test_caching_by_where_the_profile_came_from(client, svc):
    v = f"{svc.feed_version}-{svc.service_version}"
    # Every feed response varies by Accept-Encoding (#compression); only those without an explicit profile by the cookie.
    explicit = client.get("/p/baseline/gtfs-rt/vehicle-positions", params={"at": AT, "seed": "3"})
    assert explicit.headers["cache-control"] == "public, max-age=86400" and explicit.headers["vary"] == "Accept-Encoding"
    assert explicit.headers["etag"] == f'"{v}-vehicle-positions-baseline-3-pb-{AT_S}"'
    query = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "profile": "baseline"})
    assert query.headers["cache-control"] == "public, max-age=86400" and query.headers["vary"] == "Accept-Encoding"
    default = client.get("/gtfs-rt/vehicle-positions", params={"at": AT})
    assert default.headers["cache-control"] == "public, max-age=86400"
    assert default.headers["vary"] == "Cookie, Accept-Encoding"
    assert default.headers["etag"] == f'"{v}-vehicle-positions-realistic-0-pb-{AT_S}"'
    cooked = client.get("/gtfs-rt/vehicle-positions", params={"at": AT}, headers=cookie("realistic"))
    assert cooked.headers["cache-control"] == "private, max-age=86400"
    assert cooked.headers["vary"] == "Cookie, Accept-Encoding"
    assert cooked.headers["etag"] == default.headers["etag"]
    svc.clock.ns = int((AT_S + 1.2) * 1e9)
    now = client.get("/gtfs-rt/alerts", headers=cookie("baseline"))
    assert now.headers["cache-control"] == "private, max-age=3" and "etag" not in now.headers


def test_version_reports_the_profile(client):
    body = client.get("/p/baseline/version", params={"seed": "9"}).json()
    assert (body["profile"], body["profile_source"], body["seed"]) == ("baseline", "path", 9)
    r = client.get("/version", headers=cookie("baseline"))
    assert r.json()["profile_source"] == "cookie" and r.headers["vary"] == "Cookie"
    assert r.headers["null-island-profile"] == "baseline" and r.headers["null-island-seed"] == "0"
    r = client.get("/version", params={"profile": "baseline", "at": "ignored"})
    assert r.json()["profile_source"] == "query" and "vary" not in r.headers and "cache-control" not in r.headers
    bad(client.get("/version", params={"seed": "x"}), "seed")
    assert client.get("/version", params={"profile": "storm"}).json()["error"] == "unknown_factor"


def test_cors_exposes_what_produced_the_response(client):
    for path in ("/gtfs-rt/alerts", "/version", "/healthz", "/nope"):
        r = client.get(path)
        assert r.headers["access-control-expose-headers"] == (
            "ETag, Null-Island-Profile, Null-Island-Profile-Source, Null-Island-Seed"), path


def test_scenario_is_not_a_parameter(client):
    r = client.get("/gtfs-rt/vehicle-positions", params={"scenario": "storm", "at": AT})
    assert r.status_code == 200 and r.headers["null-island-profile"] == "realistic"


def test_json_format(client):
    pb = client.get("/gtfs-rt/trip-updates", params={"at": AT})
    js = client.get("/gtfs-rt/trip-updates", params={"at": AT, "format": "json"})
    assert js.headers["content-type"] == "application/json"
    body = js.json()
    assert body["header"]["gtfs_realtime_version"] == "2.0"
    assert len(body["entity"]) == len(rt.FeedMessage.FromString(pb.content).entity)
    assert "stop_time_update" in body["entity"][0]["trip_update"]
    assert client.get("/gtfs-rt/trip-updates", params={"at": AT, "format": "pb"}).content == pb.content
    bad(client.get("/gtfs-rt/trip-updates", params={"at": AT, "format": "xml"}), "format")


# -- time parameters


def test_nothing_means_now(client, svc):
    svc.clock.ns = int((AT_S + 7.9) * 1e9)
    assert t_of(client.get("/gtfs-rt/alerts")) == AT_S + 5


def test_at_forms(client):
    for at in (AT, "2027-03-01T07:30:00+00:00", "2027-03-01T09:30:00+02:00", "2027-03-01T02:30:00-05:00",
               str(AT_S), "2027-03-01T07:30:04.999Z", str(AT_S + 4)):
        r = client.get("/gtfs-rt/alerts", params={"at": at})
        assert r.status_code == 200 and t_of(r) == AT_S, at
    assert t_of(client.get("/gtfs-rt/alerts", params={"at": str(AT_S + 5)})) == AT_S + 5
    for at in ("2027-03-01T07:30:00", "2027-03-01", "yesterday", "1.5e9", "", "2027-13-01T00:00:00Z", "1803886200.5"):
        bad(client.get("/gtfs-rt/alerts", params={"at": at}), "at")


def test_speed_and_from(client, svc):
    start = AT_S + 1000                    # the real instant the demo started
    svc.clock.ns = (start + 12) * 10**9    # 12 real seconds later
    p = {"at": AT, "from": str(start), "speed": "10"}
    assert t_of(client.get("/gtfs-rt/alerts", params=p)) == AT_S + 120
    p = {"from": "2027-03-01T07:46:40Z", "speed": "2.5"}   # at defaults to from
    assert t_of(client.get("/gtfs-rt/alerts", params=p)) == start + 30
    p = {"at": AT, "from": str(start), "speed": "0"}
    assert t_of(client.get("/gtfs-rt/alerts", params=p)) == AT_S
    p = {"at": AT, "from": str(start + 100), "speed": "1"}  # from in the future: time runs up to at
    assert t_of(client.get("/gtfs-rt/alerts", params=p)) == AT_S - 90


def test_speed_errors(client):
    bad(client.get("/gtfs-rt/alerts", params={"speed": "10"}), "from")
    bad(client.get("/gtfs-rt/alerts", params={"at": AT, "speed": "10"}), "from")
    bad(client.get("/gtfs-rt/alerts", params={"from": str(AT_S)}), "from")
    for v in ("-1", "1000.01", "abc", "1e3", "+5", "", "nan", "inf", ".5"):
        bad(client.get("/gtfs-rt/alerts", params={"speed": v, "from": str(AT_S)}), "speed")
    assert client.get("/gtfs-rt/alerts", params={"speed": "1000", "from": str(AT_S)}).status_code == 200
    bad(client.get("/gtfs-rt/alerts", params={"from": "soon", "speed": "1"}), "from")


def test_seed(client):
    a = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "profile": "baseline"})
    for seed in ("0", "4294967295", "17"):
        r = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": seed, "profile": "baseline"})
        assert r.content == a.content
    # The default, realistic, draws: its pinned seed is 0, and another seed gives other bytes.
    d = client.get("/gtfs-rt/vehicle-positions", params={"at": AT})
    assert d.content == client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": "0"}).content
    assert d.content != client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": "17"}).content
    for seed in ("-1", "4294967296", "x", "1.0", ""):
        bad(client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": seed}), "seed")


def test_repeated_and_unknown_parameters(client):
    bad(client.get("/gtfs-rt/alerts?at=2027-03-01T07:30:00Z&at=2027-03-01T08:00:00Z"), "at")
    r = client.get("/gtfs-rt/alerts", params={"at": AT, "colour": "blue"})
    assert r.status_code == 200 and t_of(r) == AT_S


def test_check_order(client):
    bad(client.get("/gtfs-rt/alerts", params={"at": "x", "seed": "x", "format": "x"}), "at")
    bad(client.get("/gtfs-rt/alerts", params={"seed": "x", "format": "x"}), "seed")
    r = client.get("/gtfs-rt/alerts", params={"profile": "storm", "seed": "x"})
    assert r.status_code == 400 and r.json()["error"] == "unknown_factor"
    bad(client.get("/gtfs-rt/alerts", params={"at": "x", "profile": "storm"}), "at")
    bad(client.get("/gtfs-rt/alerts", params={"profile": "Baseline", "seed": "x"}), "profile")


def test_calendar_range(client, svc):
    bad(client.get("/gtfs-rt/alerts", params={"at": "2025-12-31T23:59:59Z"}), "at")
    bad(client.get("/gtfs-rt/alerts", params={"at": "2100-01-01T00:00:00Z"}), "at")
    assert client.get("/gtfs-rt/alerts", params={"at": "2026-01-01T00:00:00Z"}).status_code == 200
    assert client.get("/gtfs-rt/alerts", params={"at": "2099-12-31T23:59:59Z"}).status_code == 200
    # Out of range through speed: reported against at.
    svc.clock.ns = (AT_S + 10**9) * 10**9
    bad(client.get("/gtfs-rt/alerts", params={"at": AT, "from": str(AT_S), "speed": "1000"}), "at")


# -- caching and the clock


def test_cache_headers(client, svc):
    fixed = client.get("/gtfs-rt/vehicle-positions", params={"at": AT})
    assert fixed.headers["cache-control"] == "public, max-age=86400"
    v = svc.feed_version
    assert fixed.headers["etag"] == f'"{v}-{svc.service_version}-vehicle-positions-realistic-0-pb-{AT_S}"'
    js = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "format": "json", "seed": "9"})
    assert js.headers["etag"] == f'"{v}-{svc.service_version}-vehicle-positions-realistic-9-json-{AT_S}"'
    frozen = client.get("/gtfs-rt/alerts", params={"at": AT, "from": str(AT_S), "speed": "0"})
    assert frozen.headers["cache-control"] == "public, max-age=86400" and "etag" in frozen.headers

    svc.clock.ns = int((AT_S + 1.2) * 1e9)            # 3.8 s to the next step
    now = client.get("/gtfs-rt/alerts")
    assert now.headers["cache-control"] == "public, max-age=3" and "etag" not in now.headers
    svc.clock.ns = int((AT_S + 4.9) * 1e9)
    assert client.get("/gtfs-rt/alerts").headers["cache-control"] == "public, max-age=0"
    svc.clock.ns = (AT_S + 2) * 10**9                 # at + 0.5 * 2 s = at + 1: 4 sim s, 8 real s to go
    r = client.get("/gtfs-rt/alerts", params={"at": AT, "from": str(AT_S), "speed": "0.5"})
    assert r.headers["cache-control"] == "public, max-age=8" and "etag" not in r.headers
    r = client.get("/gtfs-rt/alerts", params={"at": AT, "from": str(AT_S), "speed": "1000"})
    assert r.headers["cache-control"] == "public, max-age=0"
    for path in ("/version", "/healthz"):
        assert "etag" not in client.get(path).headers


# -- compression (specs/api/endpoints.md#compression)

GZIP = {"Accept-Encoding": "gzip"}
IDENTITY = {"Accept-Encoding": "identity"}


def raw_get(client, path, headers, method="GET"):
    """A request whose body is not decoded, so the bytes on the wire can be checked."""
    with client.stream(method, path, headers=headers) as r:
        return r, b"".join(r.iter_raw())


def test_the_page_viewer_and_world_files_are_sent_with_gzip(client):
    w = world.load(REPO)
    files = {"/world/map.geojson": (REPO / "world" / "map.geojson").read_bytes(),
             "/world/alignments.geojson": (REPO / "world" / "alignments.geojson").read_bytes(),
             "/world/streets.geojson": streets.build(w).geojson().encode(),
             "/p/baseline/world/map.geojson": (REPO / "world" / "map.geojson").read_bytes()}
    for path in ("/", "/p/baseline/", "/viewer/viewer.js", "/viewer/viewer.css", "/viewer/buildings.geojson"):
        files[path] = client.get(path, headers=IDENTITY).content
    for path, body in files.items():
        r, wire = raw_get(client, path, GZIP)
        assert r.status_code == 200, path
        assert r.headers["content-encoding"] == "gzip", path
        assert r.headers["content-length"] == str(len(wire)), path
        assert "Accept-Encoding" in r.headers["vary"], path
        assert gzip.decompress(wire) == body, path
        assert len(wire) < len(body) / (3 if len(body) > 100_000 else 2), (path, len(wire), len(body))
        # The same bytes every time: no name and no time in the gzip header.
        assert raw_get(client, path, GZIP)[1] == wire, path
        assert wire[4:8] == b"\0\0\0\0", path
        plain, raw = raw_get(client, path, IDENTITY)
        assert "content-encoding" not in plain.headers and raw == body, path
        assert "Accept-Encoding" in plain.headers["vary"], path
        # ETag and Cache-Control do not depend on the encoding.
        for h in ("etag", "cache-control", "content-type"):
            assert plain.headers.get(h) == r.headers.get(h), (path, h)
        # HEAD answers with the headers of its GET.
        head, nothing = raw_get(client, path, GZIP, "HEAD")
        assert nothing == b"" and head.headers["content-encoding"] == "gzip", path
        assert head.headers["content-length"] == str(len(wire)), path


def test_accept_encoding_is_read_with_its_q_values(client):
    for value, gz in (("gzip", True), ("deflate, gzip;q=0.5", True), ("*", True), ("gzip;q=0", False),
                      ("br", False), ("identity", False), ("GZIP", True), ("*;q=0", False)):
        r, _ = raw_get(client, "/world/map.geojson", {"Accept-Encoding": value})
        assert (r.headers.get("content-encoding") == "gzip") is gz, value


def test_the_version_zip_and_small_or_error_bodies_are_not_compressed(client):
    for path in ("/version", "/healthz", "/gtfs/schedule.zip"):
        r, wire = raw_get(client, path, GZIP)
        assert r.status_code == 200 and "content-encoding" not in r.headers, path
        assert "Accept-Encoding" not in r.headers.get("vary", ""), path
    # An empty Alerts feed is under 1,024 bytes: sent as it is, and still varies by Accept-Encoding.
    r, wire = raw_get(client, "/p/baseline/gtfs-rt/alerts", GZIP)
    assert r.status_code == 200 and len(wire) < service.COMPRESS_MIN and "content-encoding" not in r.headers
    assert r.headers["vary"] == "Accept-Encoding"
    # A feed's error is sent as it is.
    r, wire = raw_get(client, "/gtfs-rt/vehicle-positions?at=nonsense", GZIP)
    assert r.status_code == 400 and "content-encoding" not in r.headers and "vary" not in r.headers
    assert json.loads(wire)["parameter"] == "at"
    r, wire = raw_get(client, "/viewer/no-such-file.js", GZIP)
    assert r.status_code == 404 and "content-encoding" not in r.headers and json.loads(wire)["error"] == "not_found"
    r, wire = raw_get(client, "/viewer/vendor/no-such.js", GZIP)
    assert r.status_code == 404 and "content-encoding" not in r.headers


# The feeds at a weekday morning, each format, with and without the prefix and the non-revenue flag.
MORNING = "2027-03-01T08:01:00Z"
FEED_REQUESTS = [f"{path}?at={MORNING}{fmt}" for path in RT for fmt in ("", "&format=json")] + [
    f"/p/baseline/gtfs-rt/trip-updates?at={MORNING}", f"/gtfs-rt/vehicle-positions?at={MORNING}&profile=baseline",
    "/gtfs-rt/vehicle-positions?at=2027-03-01T12:00:00Z&non_revenue=1",
    "/gtfs-rt/vehicle-positions?at=2027-03-01T12:00:00Z&non_revenue=1&format=json",
    f"/gtfs-rt/vehicle-positions?at={MORNING}&from={AT_S}&speed=60"]


def asgi_get(app, path, headers=(), method="GET"):
    """(status, header list, body) from one ASGI request with exactly these request headers, none added."""
    import asyncio
    target, _, query = path.partition("?")
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": target, "raw_path": target.encode(), "query_string": query.encode(), "root_path": "",
             "headers": [(k.lower().encode(), v.encode()) for k, v in headers], "client": ("127.0.0.1", 1),
             "server": ("127.0.0.1", 80)}
    out = {"body": b""}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"], out["headers"] = message["status"], [(k.decode(), v.decode()) for k, v in message["headers"]]
        else:
            out["body"] += message.get("body", b"")

    asyncio.run(app(scope, receive, send))
    return out["status"], out["headers"], out["body"]


def today(app):
    """The service as it answered before the feeds were compressed: the same app without the gzip wrapper."""
    return service.Edges(app.app.app)


def test_the_feeds_are_sent_with_gzip(app, client):
    for path in FEED_REQUESTS:
        r, wire = raw_get(client, path, GZIP)
        assert r.status_code == 200, path
        plain, raw = raw_get(client, path, IDENTITY)
        if len(raw) < service.COMPRESS_MIN:   # Alerts in protobuf, a few hundred bytes: sent as it is
            assert "/alerts" in path and "content-encoding" not in r.headers and wire == raw, path
            assert r.headers["vary"] == plain.headers["vary"] and "Accept-Encoding" in r.headers["vary"], path
            continue
        assert r.headers["content-encoding"] == "gzip", path
        assert r.headers["content-length"] == str(len(wire)), path
        assert "Accept-Encoding" in r.headers["vary"].split(", "), path
        assert gzip.decompress(wire) == raw, path
        assert len(wire) < len(raw) / 2, (path, len(wire), len(raw))
        # The same bytes every time: no name and no time in the gzip header.
        assert raw_get(client, path, GZIP)[1] == wire and wire[4:8] == b"\0\0\0\0", path
        # The headers but the encoding and the length do not depend on it.
        assert plain.headers["vary"] == r.headers["vary"], path
        assert {k: v for k, v in r.headers.items() if k not in ("content-encoding", "content-length")} == \
            {k: v for k, v in plain.headers.items() if k != "content-length"}, path
        # HEAD answers with the headers of its GET.
        head, nothing = raw_get(client, path, GZIP, "HEAD")
        assert nothing == b"" and head.headers["content-encoding"] == "gzip", path
        assert head.headers["content-length"] == str(len(wire)), path


def test_a_feed_without_gzip_is_the_bytes_and_headers_of_before_but_vary(app, svc):
    old = today(app)
    for path in FEED_REQUESTS:
        status, before, body = asgi_get(old, path)
        assert status == 200 and not any(k == "content-encoding" for k, v in before), path
        for headers in ((), (("Accept-Encoding", "identity"),), (("Accept-Encoding", "gzip;q=0"),),
                        (("Accept-Encoding", "br"),), (("Accept-Encoding", "*;q=0"),)):
            got_status, got, got_body = asgi_get(app, path, headers)
            assert (got_status, got_body) == (200, body), (path, headers)
            # Every header as before, in order, but Vary, which names Accept-Encoding after what it named.
            assert [h for h in got if h[0] != "vary"] == [h for h in before if h[0] != "vary"], (path, headers)
            vary = [v for k, v in before if k == "vary"]
            assert [v for k, v in got if k == "vary"] == [", ".join(vary + ["Accept-Encoding"])], (path, headers)
    # The bytes are the pure function, exactly as before.
    name_t = calendar.timegm((2027, 3, 1, 8, 1, 0))
    for name in realtime.FEEDS:
        assert asgi_get(app, f"/gtfs-rt/{name}?at={MORNING}")[2] == realtime.feed(svc.model, name, name_t,
                                                                                   profiles.default())


def test_etag_and_if_none_match_for_compressed_and_plain_feeds(client, svc):
    v = f"{svc.feed_version}-{svc.service_version}"
    t = calendar.timegm((2027, 3, 1, 12, 0, 0))
    for path, etag in (("/gtfs-rt/trip-updates?at=2027-03-01T12:00:00Z", f'"{v}-trip-updates-realistic-0-pb-{t}"'),
                       ("/gtfs-rt/vehicle-positions?at=2027-03-01T12:00:00Z&non_revenue=1",
                        f'"{v}-vehicle-positions-realistic-0-pb-non_revenue-{t}"'),
                       ("/gtfs-rt/vehicle-positions?at=2027-03-01T12:00:00Z",
                        f'"{v}-vehicle-positions-realistic-0-pb-{t}"')):
        gz, wire = raw_get(client, path, GZIP)
        plain, raw = raw_get(client, path, IDENTITY)
        # The ETag names the content, not its encoding (#compression).
        assert gz.headers["etag"] == plain.headers["etag"] == etag, path
        assert gz.headers["content-encoding"] == "gzip" and gzip.decompress(wire) == raw, path
        # The service never answers 304: a conditional request gets the full body, in its encoding, with Vary.
        for enc, want in ((GZIP, wire), (IDENTITY, raw)):
            r, body = raw_get(client, path, {**enc, "If-None-Match": etag})
            assert r.status_code == 200 and body == want and r.headers["etag"] == etag, path
            assert "Accept-Encoding" in r.headers["vary"], path
    # The flagged positions compress the same way, and differ from the public feed.
    flagged = raw_get(client, "/gtfs-rt/vehicle-positions?at=2027-03-01T12:00:00Z&non_revenue=1", GZIP)[1]
    public = raw_get(client, "/gtfs-rt/vehicle-positions?at=2027-03-01T12:00:00Z", GZIP)[1]
    assert gzip.decompress(flagged) != gzip.decompress(public)


def test_the_feed_compression_cache_is_bounded_and_keeps_the_files(app, client):
    compress = app.app
    raw_get(client, "/world/map.geojson", GZIP)
    files = dict(compress.cache)
    for i in range(service.FEED_GZIP_CACHE_MAX + 10):
        raw_get(client, f"/gtfs-rt/alerts?at={AT_S + 5 * i}&profile=realistic&format=json", GZIP)
    assert len(compress.feed_cache) == service.FEED_GZIP_CACHE_MAX
    assert compress.cache == files   # the feeds never push the page, viewer or world files out
    # The most recently sent are the ones kept.
    last = AT_S + 5 * (service.FEED_GZIP_CACHE_MAX + 9)
    newest = raw_get(client, f"/gtfs-rt/alerts?at={last}&profile=realistic&format=json", IDENTITY)[1]
    assert newest in compress.feed_cache


def test_the_clock_is_read_once_per_request(client, svc):
    for params in ({}, {"at": AT}, {"from": str(AT_S), "speed": "3"}):
        before = svc.clock.reads
        client.get("/gtfs-rt/vehicle-positions", params=params)
        assert svc.clock.reads - before == 1


def test_the_response_is_the_pure_function(client, svc):
    for path in RT:
        name = path.rsplit("/", 1)[1]
        r = client.get(path, params={"at": AT})
        assert r.content == realtime.feed(svc.model, name, AT_S, profiles.default())
        r = client.get(path, params={"at": AT, "profile": "baseline"})
        assert r.content == realtime.feed(svc.model, name, AT_S)


def test_a_moving_clock_changes_only_on_the_step(client, svc):
    bodies = set()
    for tenth in range(0, 50):
        svc.clock.ns = AT_S * 10**9 + tenth * 10**8
        bodies.add(client.get("/gtfs-rt/vehicle-positions").content)
    assert len(bodies) == 1
    svc.clock.ns = (AT_S + 5) * 10**9
    assert client.get("/gtfs-rt/vehicle-positions").content not in bodies


def test_a_bad_world_does_not_start(w):
    w.remove("world/transit/routes/bus-7.toml")
    with pytest.raises(RuntimeError):
        service.create_app(w.root)


# -- the real command


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.status, r.headers.get_content_type(), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get_content_type(), e.read()


def start(port):
    exe = os.path.join(os.path.dirname(sys.executable), "null-island")
    cmd = [exe] if os.path.exists(exe) else [sys.executable, "-m", "null_island.cli"]
    return subprocess.Popen([*cmd, "serve", "--root", str(REPO), "--port", str(port)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_the_command_serves_every_endpoint():
    ports = [free_port(), free_port()]
    procs = [start(p) for p in ports]
    try:
        deadline = time.monotonic() + 120
        for p, proc in zip(ports, procs):
            while True:
                assert proc.poll() is None, proc.stderr.read()
                try:
                    if fetch(f"http://127.0.0.1:{p}/healthz")[0] == 200:
                        break
                except OSError:
                    pass
                assert time.monotonic() < deadline, "the service did not start"
                time.sleep(0.2)
        paths = ["/gtfs/schedule.zip", "/world/map.geojson", "/world/alignments.geojson", "/version", "/healthz",
                 *(f"{p}?at={AT}" for p in RT), f"{RT[0]}?at={AT}&format=json"]
        for path in paths:
            one = fetch(f"http://127.0.0.1:{ports[0]}{path}")
            two = fetch(f"http://127.0.0.1:{ports[1]}{path}")
            assert one[0] == 200, path
            assert one == two, f"two processes differ on {path}"
        assert fetch(f"http://127.0.0.1:{ports[0]}{RT[0]}")[0] == 200
        assert fetch(f"http://127.0.0.1:{ports[0]}{RT[0]}?at={AT}&from={int(time.time())}&speed=60")[0] == 200
        assert fetch(f"http://127.0.0.1:{ports[0]}/nope")[0] == 404
    finally:
        for proc in procs:
            proc.terminate()
        logs = [proc.communicate(timeout=30)[0] for proc in procs]
    lines = [line for line in logs[0].splitlines() if '"GET ' in line]
    assert len([line for line in lines if "/healthz" not in line]) == 11, "one log line per request on stdout"
