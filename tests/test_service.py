"""The HTTP service: endpoints, time parameters, errors, caching and CORS as specs/api/endpoints.md says.

Most tests use Starlette's test client with a fake clock. One starts the real command twice on local
ports and fetches every endpoint from both.
"""
import calendar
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
from null_island import gtfs, realtime, service, world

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
        "/gtfs-rt/vehicle-positions": "application/x-protobuf",
        "/gtfs-rt/trip-updates": "application/x-protobuf",
        "/gtfs-rt/alerts": "application/x-protobuf",
        "/world/map.geojson": "application/geo+json",
        "/world/alignments.geojson": "application/geo+json",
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
        assert h.headers["content-length"] == str(len(r.content))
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
    assert r.headers["etag"] == f'"{version}"' and r.headers["cache-control"] == "public, max-age=300"


def test_version(client, svc):
    body = client.get("/version").json()
    assert body == {"feed_version": gtfs.feed_version(REPO), "service_version": svc.service_version,
                    "scenarios": ["baseline"]}


def test_not_found_and_method_not_allowed(client):
    for path in ("/", "/viewer/app.js", "/nope", "/world/other.geojson", "/gtfs-rt/vehicle-positions.pb"):
        r = client.get(path)
        assert r.status_code == 404 and r.json() == {"error": "not_found"}, path
        assert r.headers["access-control-allow-origin"] == "*"
    for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
        for path in ("/healthz", "/gtfs-rt/vehicle-positions", "/nope"):
            r = client.request(method, path)
            assert r.status_code == 405 and r.json() == {"error": "method_not_allowed"}
            assert r.headers["allow"] == "GET, HEAD"
            assert r.headers["access-control-allow-origin"] == "*"


def test_unknown_scenario(client):
    r = client.get("/gtfs-rt/vehicle-positions", params={"scenario": "storm", "at": AT})
    assert r.status_code == 404 and r.json()["error"] == "unknown_scenario"
    assert r.headers["access-control-allow-origin"] == "*"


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
    a = client.get("/gtfs-rt/vehicle-positions", params={"at": AT})
    for seed in ("0", "4294967295", "17"):
        r = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": seed})
        assert r.content == a.content
    for seed in ("-1", "4294967296", "x", "1.0", ""):
        bad(client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "seed": seed}), "seed")


def test_repeated_and_unknown_parameters(client):
    bad(client.get("/gtfs-rt/alerts?at=2027-03-01T07:30:00Z&at=2027-03-01T08:00:00Z"), "at")
    r = client.get("/gtfs-rt/alerts", params={"at": AT, "colour": "blue"})
    assert r.status_code == 200 and t_of(r) == AT_S


def test_check_order(client):
    bad(client.get("/gtfs-rt/alerts", params={"at": "x", "seed": "x", "format": "x"}), "at")
    bad(client.get("/gtfs-rt/alerts", params={"seed": "x", "format": "x"}), "seed")
    r = client.get("/gtfs-rt/alerts", params={"scenario": "storm", "seed": "x"})
    assert r.status_code == 404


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
    assert fixed.headers["etag"] == f'"{v}-{svc.service_version}-vehicle-positions-baseline-0-pb-{AT_S}"'
    js = client.get("/gtfs-rt/vehicle-positions", params={"at": AT, "format": "json", "seed": "9"})
    assert js.headers["etag"] == f'"{v}-{svc.service_version}-vehicle-positions-baseline-9-json-{AT_S}"'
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


def test_the_clock_is_read_once_per_request(client, svc):
    for params in ({}, {"at": AT}, {"from": str(AT_S), "speed": "3"}):
        before = svc.clock.reads
        client.get("/gtfs-rt/vehicle-positions", params=params)
        assert svc.clock.reads - before == 1


def test_the_response_is_the_pure_function(client, svc):
    for path in RT:
        name = path.rsplit("/", 1)[1]
        r = client.get(path, params={"at": AT})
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
