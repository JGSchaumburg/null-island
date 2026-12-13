"""Headless check of the map viewer against the real service (specs/architecture.md, CI check 9).

Not part of the default test run. It needs the `browser` extra, Playwright's Chromium and the viewer's
pinned files:

    pip install -e '.[dev,browser]'
    python -m playwright install chromium
    null-island viewer-assets
    pytest tests/test_viewer_browser.py --viewer

It starts `null-island serve` on a free port, opens the page in headless Chromium with WebGL drawn in
software, and checks what specs/screens/map-viewer.md says the page shows. Frame rates here say nothing
about a laptop or a phone; the test only prints the median frame time as a floor for this machine.
"""
import json
import math
import os
import random
import re
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif("not config.getoption('--viewer')",
                                reason="needs --viewer, the browser extra, Chromium and null-island viewer-assets")

REPO = Path(__file__).resolve().parents[1]
WEEKDAY_0800 = "2027-03-01T08:00:00Z"   # a Monday
WEEKDAY_0300 = "2027-03-01T03:00:00Z"
SOFTWARE_GL = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
NETWORK_LAYERS = ["route-subway", "route-rail", "route-bus", "stations", "bus-stops", "buildings",
                  "label-station"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    vendor = REPO / "dist" / "viewer" / "vendor"
    assert vendor.is_dir(), "run null-island viewer-assets first"
    port = free_port()
    exe = os.path.join(os.path.dirname(sys.executable), "null-island")
    cmd = [exe] if os.path.exists(exe) else [sys.executable, "-m", "null_island.cli"]
    log = open(tmp_path_factory.mktemp("serve") / "serve.log", "w")
    proc = subprocess.Popen([*cmd, "serve", "--root", str(REPO), "--port", str(port)], stdout=log, stderr=log)
    url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 120
    while True:
        assert proc.poll() is None, "the service exited"
        try:
            with urllib.request.urlopen(f"{url}/healthz", timeout=5) as r:
                if r.status == 200:
                    break
        except OSError:
            pass
        assert time.monotonic() < deadline, "the service did not start"
        time.sleep(0.2)
    yield url
    proc.terminate()
    proc.wait(timeout=30)
    log.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=SOFTWARE_GL)
        yield b
        b.close()


class Page:
    """One page load, with its console errors and every URL it requested."""

    def __init__(self, browser, url, width=1024, height=700, **options):
        self.page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1, **options)
        self.errors, self.requests = [], []
        self.page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("request", lambda r: self.requests.append(r.url))
        self.page.goto(url)
        self.page.wait_for_function("window.__viewer && (window.__viewer.ready || window.__viewer.errors.length)",
                                    timeout=120000)

    def updates(self, n):
        self.page.wait_for_function(f"window.__viewer.updates >= {n} || window.__viewer.errors.length",
                                    timeout=120000)

    def js(self, expr):
        return self.page.evaluate(expr)

    def clean(self, base):
        assert self.errors == [] and self.js("window.__viewer.errors") == []
        others = [u for u in self.requests if not u.startswith(base + "/") and not u.startswith(("data:", "blob:"))]
        assert others == [], f"requests to other hosts: {others}"
        # Every file the page loads from /viewer/ is addressed by its content (specs/api/endpoints.md#caching).
        unversioned = [u for u in self.requests if u.startswith(base + "/viewer/") and "?v=" not in u]
        assert unversioned == [], f"/viewer/ requests without a version: {unversioned}"

    def close(self):
        self.page.close()


def feed_count(base, at, prefix=""):
    with urllib.request.urlopen(f"{base}{prefix}/gtfs-rt/vehicle-positions?at={at}&format=json", timeout=30) as r:
        return len(json.load(r).get("entity", []))


def test_weekday_morning_draws_every_vehicle_in_the_feed(base, browser):
    expected = feed_count(base, WEEKDAY_0800)
    assert expected > 0
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}")
    try:
        p.updates(1)
        p.page.wait_for_timeout(1500)   # a few frames drawn
        drawn = p.js("window.__viewer.state.fleet.list.length")
        assert drawn == expected == p.js("window.__viewer.feedCount")
        layers = p.js("window.__viewer.state.map.getStyle().layers.map((l) => l.id)")
        assert set(NETWORK_LAYERS) <= set(layers)
        assert p.js("window.__viewer.state.map.queryRenderedFeatures({layers: ['stations']}).length") > 0
        assert p.js("window.__viewer.state.map.queryRenderedFeatures({layers: ['route-bus']}).length") > 0
        check = p.js("window.__viewer.state.fleet.check(performance.now())")
        assert check["vehicles"] == expected and check["maxOffShapeM"] < 0.5
        assert p.js("window.__viewer.producedBy.profile") == "realistic"
        assert "Mon 2027-03-01 08:00:00 UTC" == p.js("document.getElementById('clock').textContent")
        assert "profile realistic" in p.js("document.getElementById('status').textContent")
        assert p.js("!document.getElementById('note-buildings').hidden")
        # Hovering over a vehicle shows its details; tapping a station shows the station.
        x, y = p.js("(() => { const f = window.__viewer.state.fleet; const m = window.__viewer.state.map;"
                    " const pt = m.project([f.positions[0], f.positions[1]]); return [pt.x, pt.y]; })()")
        p.page.mouse.move(x, y)
        p.page.wait_for_timeout(300)
        details = p.js("document.getElementById('details').hidden ? '' : document.getElementById('details').textContent")
        assert "trip" in details and "vehicle" in details
        # A station on screen with no vehicle drawn within 20 px of it.
        name, x, y = p.js("""(() => {
          const st = window.__viewer.state, m = st.map, f = st.fleet;
          const vs = f.list.map((v, i) => m.project([f.positions[i * 2], f.positions[i * 2 + 1]]));
          for (const s of st.schedule.stops.values()) {
            if (s.type !== '1') continue;
            const pt = m.project([s.lon, s.lat]);
            if (pt.x < 300 || pt.y < 20 || pt.x > innerWidth - 20 || pt.y > innerHeight - 60) continue;
            if (vs.every((q) => Math.hypot(q.x - pt.x, q.y - pt.y) > 20)) return [s.name, pt.x, pt.y];
          }
        })()""")
        p.page.mouse.click(x, y)
        p.page.wait_for_timeout(300)
        assert name in p.js("document.getElementById('details').textContent")
        p.clean(base)
    finally:
        p.close()


def test_city_hall_is_drawn_by_its_parts_beside_the_station_label(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}#17/-0.0005/0.0009/-25/60")
    try:
        p.updates(1)
        p.page.wait_for_timeout(1500)
        drawn = p.js("[...new Set(window.__viewer.state.map.queryRenderedFeatures({layers: ['buildings-world']})"
                     ".map((f) => f.properties.id))]")
        assert "building/city-hall" not in drawn, "a building with parts is drawn by its parts alone"
        assert len([i for i in drawn if i.startswith("building-part/city-hall-")]) >= 20
        assert "building-part/city-hall-tower-dome" in drawn
        colours = p.js("window.__viewer.state.map.queryRenderedFeatures({layers: ['buildings-world']})"
                       ".map((f) => f.properties['building:colour'])")
        assert len(set(colours)) >= 3
        labels = p.js("window.__viewer.state.map.queryRenderedFeatures({layers: ['label-station']})"
                      ".map((f) => f.properties.name)")
        assert "City Hall" in labels
        p.clean(base)
    finally:
        p.close()


def test_vehicles_move_between_updates_at_a_multiple(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(3)
        before = p.js("window.__viewer.state.fleet.check(performance.now()) && window.__viewer.state.fleet.snapshot()")
        p.page.wait_for_timeout(400)
        after = p.js("window.__viewer.state.fleet.check(performance.now()) && window.__viewer.state.fleet.snapshot()")
        same = {v["id"]: v for v in before}
        moved = [v for v in after if v["id"] in same and abs(v["s"] - same[v["id"]]["s"]) > 0.5]
        assert len(moved) > len(after) // 3, f"only {len(moved)} of {len(after)} vehicles moved"
        check = p.js("window.__viewer.state.fleet.check(performance.now())")
        assert check["aheadOfLatestUpdate"] == 0 and check["behindPreviousDrawn"] == 0
        assert check["fasterThanBound"] == 0
        assert check["maxOffShapeM"] < 0.5
        frames = p.js("window.__viewer.frameMs.slice(5)")
        print(f"\nmedian frame time on this machine (software WebGL, a floor only): "
              f"{statistics.median(frames):.0f} ms over {len(frames)} frames")
        p.clean(base)
    finally:
        p.close()


def test_the_motion_rule_holds_through_a_detour(base, browser):
    # Route 7 bus #2 runs its detour on East 6th Avenue from 10:01:33 to 10:09:01 on 2026-12-17. The viewer slides
    # vehicles along their scheduled shapes until the disruption-viewer plan draws modified shapes, so it draws
    # this bus on East 4th Avenue, up to about 400 m from its feed position. The motion rule still holds: every
    # vehicle on its shape, never ahead of its newest update, never back, never too fast.
    p = Page(browser, f"{base}/?at=2026-12-17T10:01:00Z&speed=20")
    try:
        p.updates(3)
        p.js("window.__viewer.state.fleet.check(performance.now())")
        seen = 0
        for _ in range(12):
            p.page.wait_for_timeout(500)
            check = p.js("window.__viewer.state.fleet.check(performance.now())")
            assert check["aheadOfLatestUpdate"] == 0 and check["behindPreviousDrawn"] == 0
            assert check["fasterThanBound"] == 0 and check["maxOffShapeM"] < 0.5
            seen += p.js("window.__viewer.state.fleet.snapshot().filter((v) => v.id === 'route/bus-7/weekday/2'"
                         " && v.trip === 'route/bus-7/weekday/0/094500').length")
        assert seen == 12
        p.clean(base)
    finally:
        p.close()


R1_INBOUND = "line/rail-r1/weekday/1/074000"   # Headway Heights to Origin Terminal, via Farebox Lane
R1_VEHICLE = "line/rail-r1/weekday/2"            # its block, which turns around onto the 08:00 outbound
FAREBOX_LANE_M = 4428.8                          # Farebox Lane's shape_dist_traveled on that trip

# One update of a second Fleet, from the feed at a fixed moment, as the page would take it at real time `now`.
REPLAY = """async ([at, now]) => {
  const st = window.__viewer.state;
  const r = await fetch(`/gtfs-rt/vehicle-positions?at=${at}`);
  const feed = FeedMessage.toObject(FeedMessage.decode(new Uint8Array(await r.arrayBuffer())),
                                    { longs: Number, enums: String, defaults: false });
  if (!window.__replay) window.__replay = new Fleet(st.schedule);
  window.__replay.ingest(feed, now);
}"""

# One vehicle as drawn at real time `now`, with its distance from the Headway Line.
DRAWN = """([id, now]) => {
  const f = window.__replay || window.__viewer.state.fleet;
  f.interpolate(now);
  const i = f.list.findIndex((v) => v.id === id);
  if (i < 0) return null;
  const v = f.list[i], lon = f.positions[i * 2], lat = f.positions[i * 2 + 1];
  const sch = window.__viewer.state.schedule;
  const line = sch.shapes.get(sch.trips.get('%s').shape);
  return { trip: v.trip.id, s: v.drawnS, len: v.shape.length, off: distanceToShape(line, lon, lat), lon, lat };
}""" % R1_INBOUND


def test_a_train_runs_all_the_way_into_origin_terminal_at_a_multiple(base, browser):
    """At 60 times a train coming in from Farebox Lane is drawn on the line all the way into Origin
    Terminal, then held there on its next trip (specs/screens/map-viewer.md, a vehicle that finishes a trip)."""
    p = Page(browser, f"{base}/?at=2027-03-01T07:40:00Z&speed=60")
    try:
        p.updates(2)
        samples, deadline = [], time.monotonic() + 30
        while time.monotonic() < deadline:
            samples.append(p.page.evaluate(DRAWN, [R1_VEHICLE, p.js("performance.now()")]))
            if len([s for s in samples if s and s["trip"] != R1_INBOUND]) > 20:
                break
            p.page.wait_for_timeout(100)
        assert all(s is not None for s in samples), "the train left the drawing while it was in the feed"
        inbound = [s for s in samples if s["trip"] == R1_INBOUND]
        after = [s for s in samples if s["trip"] != R1_INBOUND]
        assert inbound and inbound[0]["s"] < FAREBOX_LANE_M, "the page loaded too late to see the train leave Farebox Lane"
        assert after, "the train never reached Origin Terminal"
        assert max(s["off"] for s in samples) < 1, "the train was drawn off the line"
        assert all(b["s"] >= a["s"] - 1e-6 for a, b in zip(inbound, inbound[1:])), "the train went backwards"
        # Sampled every 100 ms, about 6 simulated seconds: the last sample on the inbound trip is near the end.
        short = inbound[-1]["len"] - inbound[-1]["s"]
        assert short < 200, f"the train was last drawn {short:.0f} m short of Origin Terminal"
        held = after[0]
        assert all(math.hypot(s["lon"] - held["lon"], s["lat"] - held["lat"]) * 111320 < 1 for s in after)
        p.clean(base)
    finally:
        p.close()


def test_a_train_finishes_its_trip_before_it_takes_the_next(base, browser):
    """The same arrival replayed one update a simulated minute, as at 60 times, read at exact fractions of
    each interval: the train reaches the end of the inbound shape before it is drawn on the outbound one."""
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(1)
        seen, now = [], 0
        for minute in range(46, 56):
            now += 1000
            p.page.evaluate(REPLAY, [f"2027-03-01T07:{minute:02d}:00Z", now])
            for f in (0, 0.25, 0.5, 0.75, 1):
                d = p.page.evaluate(DRAWN, [R1_VEHICLE, now + 1000 * f])
                assert d is not None, f"the train is not drawn at 07:{minute}"
                assert d["off"] < 1, f"the train is drawn {d['off']:.1f} m off the line"
                seen.append(d)
        inbound = [d for d in seen if d["trip"] == R1_INBOUND]
        outbound = [d for d in seen if d["trip"] != R1_INBOUND]
        assert inbound and outbound
        assert inbound[0]["s"] < FAREBOX_LANE_M
        assert all(b["s"] >= a["s"] - 1e-6 for a, b in zip(inbound, inbound[1:]))
        assert inbound[-1]["len"] - inbound[-1]["s"] < 1, "the train did not reach the end of its trip"
        end = inbound[-1]
        assert all(d["s"] < 1 and math.hypot(d["lon"] - end["lon"], d["lat"] - end["lat"]) * 111320 < 1
                   for d in outbound), "the train is not held at Origin Terminal"
        p.clean(base)
    finally:
        p.close()


# Drive a fresh Fleet with real feed snapshots arriving at given real times, and sample the drawing every
# `stepMs` of real time. Each event is [at, arrivalMs]. Returns what the motion rule is checked against.
#
# The bound is computed from the feed alone, not from the Fleet: for each vehicle, the fastest it travels
# along its shape between two consecutive snapshots (into the terminal on its old trip's shape when its trip
# changes in place), times twice the page's speed (specs/screens/map-viewer.md, the bound).
DRIVE = """async ([events, stepMs, tailMs]) => {
  const sch = window.__viewer.state.schedule;
  const feeds = [];
  for (const [at, arrival] of events) {
    const r = await fetch(`/gtfs-rt/vehicle-positions?at=${at}`);
    const feed = FeedMessage.toObject(FeedMessage.decode(new Uint8Array(await r.arrayBuffer())),
                                      { longs: Number, enums: String, defaults: false });
    feeds.push([feed, arrival]);
  }
  // The feed's own pace, per vehicle.
  const vmax = new Map(), feedAt = new Map();
  for (const [feed] of feeds) {
    const t = Number(feed.header.timestamp);
    for (const e of feed.entity || []) {
      const vp = e.vehicle, trip = sch.trips.get(vp.trip.tripId), shape = sch.shapes.get(trip.shape);
      const id = vp.vehicle.id, lon = vp.position.longitude, lat = vp.position.latitude;
      const p = feedAt.get(id);
      let s = projectForward(shape, lon, lat, 0);
      if (p && p.trip === trip) s = projectForward(shape, lon, lat, p.s);
      if (p) {
        let along = null;
        if (p.trip === trip) along = s - p.s;
        else if (onRestOfShape(p.shape, lon, lat, p.s)) along = projectForward(p.shape, lon, lat, p.s) - p.s;
        if (along !== null) vmax.set(id, Math.max(vmax.get(id) || 0, along / (t - p.t)));
      }
      feedAt.set(id, { trip, shape, s, t });
    }
  }
  const f = new Fleet(sch);
  const out = { samples: 0, overBound: [], backward: [], maxOffM: 0, changes: [], drawnTimes: [], timeBackward: 0 };
  let k = 0, prev = new Map(), prevD = -Infinity;
  const end = feeds[feeds.length - 1][1] + tailMs;
  for (let now = feeds[0][1]; now <= end; now += stepMs) {
    while (k < feeds.length && feeds[k][1] <= now) { f.ingest(feeds[k][0], feeds[k][1]); k++; }
    f.interpolate(now);
    const D = f.drawnTime(now);
    if (D < prevD - 1e-9) out.timeBackward++;
    prevD = D;
    out.drawnTimes.push([now, D]);
    const cur = new Map();
    f.list.forEach((v, i) => {
      const lon = f.positions[i * 2], lat = f.positions[i * 2 + 1];
      const d = { trip: v.trip.id, shape: v.shape, s: v.drawnS, lon, lat, mode: v.route ? v.route.mode : 'bus' };
      out.maxOffM = Math.max(out.maxOffM, distanceToShape(v.shape, lon, lat));
      const p = prev.get(v.id);
      if (p) {
        const moved = Math.hypot(lon - p.lon, lat - p.lat) * 111320;
        const bound = 2 * SPEED * (vmax.get(v.id) || 0) * stepMs / 1000 + 0.5;
        if (moved > bound) out.overBound.push({ id: v.id, now, moved, bound, from: p.trip, to: d.trip });
        if (p.trip === d.trip && v.drawnS < p.s - 1e-6) out.backward.push({ id: v.id, now, from: p.s, to: v.drawnS });
        if (p.trip !== d.trip) out.changes.push({ id: v.id, now, from: p.trip, to: d.trip, mode: d.mode, moved,
                                                  short: p.shape.length - p.s });
      }
      cur.set(v.id, d);
    });
    prev = cur;
    out.samples++;
  }
  out.final = f.list.map((v, i) => ({ id: v.id, trip: v.trip.id, lon: f.positions[i * 2], lat: f.positions[i * 2 + 1],
                                      feedLon: v.vp.position.longitude, feedLat: v.vp.position.latitude }));
  out.overBoundCount = out.overBound.length;
  out.overBound = out.overBound.slice(0, 10);
  out.backwardCount = out.backward.length;
  out.backward = out.backward.slice(0, 10);
  return out;
}"""

UNEVEN_S = [0.3, 1.4, 0.6, 1.9, 0.2, 1.6]   # arrival spacings, repeated; one second on average, as at 60 times


def minute(m):
    return f"2027-03-01T{7 + m // 60:02d}:{m % 60:02d}:00Z"


def epoch(m):
    return int(datetime.fromisoformat(minute(m).replace("Z", "+00:00")).timestamp())


def arrivals(minutes, spacings_s):
    events, now = [], 1000.0
    for i, m in enumerate(minutes):
        events.append([minute(m), now])
        now += 1000 * spacings_s[i % len(spacings_s)]
    return events


def assert_motion_rule(out):
    assert out["overBoundCount"] == 0, f"{out['overBoundCount']} jumps beyond the bound, e.g. {out['overBound']}"
    assert out["backwardCount"] == 0, f"{out['backwardCount']} moves backward, e.g. {out['backward']}"
    assert out["timeBackward"] == 0, "the drawn time ran backward"
    assert out["maxOffM"] < 0.5


def test_vehicles_never_jump_when_updates_arrive_unevenly(base, browser):
    """Real snapshots a simulated minute apart, as at 60 times, arriving 0.2 to 1.9 s apart, sampled every
    20 ms: no vehicle moves further than the bound between samples or backward along its shape, and every
    vehicle that changes trip in place, among them two Headway Line trains into Origin Terminal and buses at
    their terminals, is drawn at the end of its old trip before it is drawn on the next."""
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(1)
        out = p.page.evaluate(DRIVE, [arrivals(range(44, 67), UNEVEN_S), 20, 3000])
        assert_motion_rule(out)
        changes = out["changes"]
        into_origin = [c for c in changes if "/rail-r1/weekday/1/" in c["from"]]
        buses = [c for c in changes if c["mode"] == "bus"]
        assert len(into_origin) >= 2 and len(buses) >= 1, changes
        late = [c for c in changes if c["short"] > 3 or c["moved"] > 3]
        assert late == [], f"drawn on the next trip before the end of the last: {late}"
        p.clean(base)
    finally:
        p.close()


def test_a_missed_update_slides_and_never_jumps(base, browser):
    """Updates a second apart with three missing: the vehicles reach the last update and wait, then catch up
    within the bound when the next arrives (specs/screens/map-viewer.md, missed)."""
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(1)
        events = [[minute(m), 1000.0 * (m - 49)] for m in range(50, 64) if m not in (54, 58, 59)]
        out = p.page.evaluate(DRIVE, [events, 20, 4000])
        assert_motion_rule(out)
        t53 = epoch(53)   # the last update before the first missed one
        waiting = [d for now, d in out["drawnTimes"] if 4000 <= now < 6000]
        assert max(waiting) <= t53 + 1e-6, "the drawn time passed the newest update"
        assert waiting[-1] == pytest.approx(t53), "the vehicles did not reach the last update while waiting"
        # Caught up by the end: about one interval behind the newest update again.
        assert out["drawnTimes"][-1][1] >= epoch(63) - 90
        p.clean(base)
    finally:
        p.close()


def test_a_long_gap_draws_every_vehicle_at_once(base, browser):
    """A tab hidden for 30 s at 60 times: the next update is 18 minutes ahead, more than four intervals, so
    every vehicle is drawn at its newest position at once (specs/screens/map-viewer.md, a long gap)."""
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(1)
        events = [[minute(50), 1000.0], [minute(51), 2000.0], [minute(52), 3000.0], [minute(70), 33000.0]]
        out = p.page.evaluate(DRIVE, [events, 20, 0])
        t52, t70 = epoch(52), epoch(70)
        assert max(d for now, d in out["drawnTimes"] if now < 33000) <= t52 + 1e-6
        assert out["drawnTimes"][-1][1] == pytest.approx(t70)
        assert out["timeBackward"] == 0
        off = [v for v in out["final"]
               if math.hypot(v["lon"] - v["feedLon"], v["lat"] - v["feedLat"]) * 111320 > 1]
        assert off == [], f"not drawn at the newest position after a long gap: {off[:5]}"
        p.clean(base)
    finally:
        p.close()


# Counts, in the page, each frame where a vehicle is drawn further from the last frame than it could travel,
# by the measure of the reported bug (over 150 m at over 3,000 m per real second), and what Fleet.check finds.
SAMPLER = """() => {
  const st = window.__viewer.state;
  const w = window.__jumps = { frames: 0, jumps: [], rail: 0, ahead: 0, behind: 0, fast: 0 };
  let last = new Map();
  const frame = () => {
    const f = st.fleet, now = performance.now();
    const c = f.check(now);
    w.ahead += c.aheadOfLatestUpdate; w.behind += c.behindPreviousDrawn; w.fast += c.fasterThanBound;
    const cur = new Map();
    f.list.forEach((v, i) => {
      const lon = f.positions[i * 2], lat = f.positions[i * 2 + 1];
      const p = last.get(v.id);
      if (p) {
        const d = Math.hypot(lon - p[0], lat - p[1]) * 111320, dt = (now - p[2]) / 1000;
        if (d > 150 && d / dt > 3000) w.jumps.push({ id: v.id, d, dt, mode: v.route ? v.route.mode : 'bus' });
      }
      if (v.route && v.route.mode === 'rail') w.rail++;
      cur.set(v.id, [lon, lat, now]);
    });
    last = cur;
    w.frames++;
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}"""


def test_no_vehicle_jumps_when_feed_responses_take_uneven_times(base, browser):
    """The page at 60 times with each feed response held a seeded random 0.1 to 0.9 s, as over a real network:
    no vehicle jumps in 30 s, and Fleet.check finds nothing ahead, behind or too fast."""
    rng = random.Random(29)
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        def slow(route):
            time.sleep(rng.uniform(0.1, 0.9))
            route.continue_()
        p.page.route("**/gtfs-rt/vehicle-positions*", slow)
        p.updates(2)
        p.js(SAMPLER)
        p.page.wait_for_timeout(30000)
        w = p.js("window.__jumps")
        rail_jumps = [j for j in w["jumps"] if j["mode"] == "rail"]
        print(f"\n{w['frames']} frames sampled, {p.js('window.__viewer.updates')} updates, "
              f"{len(w['jumps'])} jumps ({len(rail_jumps)} rail)")
        assert w["frames"] > 30 and w["rail"] > 0
        assert rail_jumps == [], rail_jumps[:10]
        assert w["jumps"] == [], w["jumps"][:10]
        assert w["ahead"] == 0 and w["behind"] == 0 and w["fast"] == 0, w
        p.clean(base)
    finally:
        p.close()


def test_no_vehicle_jumps_through_cancellations_and_a_skipped_stop(base, browser):
    """Realistic on 2026-12-15 from 12:10 at 60 times for 30 s: route 3 trips are cancelled, so their buses
    stay parked, and Epsilon Line trains pass Bridgehead without stopping. No vehicle jumps, and Fleet.check
    finds nothing ahead, behind or too fast (specs/behaviors/disruption.md#cancellations)."""
    p = Page(browser, f"{base}/?at=2026-12-15T12:10:00Z&speed=60")
    try:
        p.updates(2)
        p.js(SAMPLER)
        p.page.wait_for_timeout(30000)
        w = p.js("window.__jumps")
        assert w["frames"] > 30 and w["rail"] > 0
        assert w["jumps"] == [], w["jumps"][:10]
        assert w["ahead"] == 0 and w["behind"] == 0 and w["fast"] == 0, w
        p.clean(base)
    finally:
        p.close()


def test_the_island_is_empty_at_three_in_the_morning(base, browser):
    assert feed_count(base, WEEKDAY_0300) == 0
    p = Page(browser, f"{base}/?at={WEEKDAY_0300}")
    try:
        p.updates(1)
        assert p.js("window.__viewer.state.fleet.list.length") == 0
        assert "No vehicles in service" in p.js("document.getElementById('status').textContent")
        p.clean(base)
    finally:
        p.close()


def test_the_page_under_a_profile_prefix_reads_that_profile(base, browser):
    p = Page(browser, f"{base}/p/baseline/?at={WEEKDAY_0800}")
    try:
        p.updates(1)
        assert p.js("window.__viewer.state.fleet.list.length") == feed_count(base, WEEKDAY_0800, "/p/baseline")
        assert any("/p/baseline/gtfs-rt/vehicle-positions" in u for u in p.requests)
        p.clean(base)
    finally:
        p.close()


def test_a_phone_screen_folds_the_legend_and_offers_the_time_form(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}", width=390, height=844)
    try:
        p.updates(1)
        assert p.js("document.getElementById('legend').hidden")
        p.page.click("#legend-toggle")
        assert not p.js("document.getElementById('legend').hidden")
        p.page.click("#time-toggle")
        assert p.js("document.getElementById('time-date').value") == "2027-03-01"
        assert p.js("document.getElementById('time-time').value") == "08:00"
        p.page.fill("#time-time", "17:30")
        p.page.select_option("#time-speed", "60")
        p.page.click("#time-form button[type=submit]")
        p.page.wait_for_url(re.compile(r"/\?at=2027-03-01T17%3A30%3A00Z&speed=60(#|$)"), timeout=30000)
        p.page.wait_for_function("window.__viewer && window.__viewer.updates >= 1", timeout=120000)
        assert p.js("document.getElementById('clock').textContent").startswith("Mon 2027-03-01 17:3")
        p.clean(base)
    finally:
        p.close()


# The time controls (specs/screens/map-viewer.md#time-controls).

SETTLED = ("!window.__viewer.time.playing && !window.__viewer.time.pending"
           " && window.__viewer.state.fleet.tweenLeft(performance.now()) === 0")

# The frame on screen: the drawn time, the clock and every vehicle's drawn position.
FRAME = """() => {
  const f = window.__viewer.state.fleet, now = performance.now();
  f.interpolate(now);
  return { d: f.drawnTime(now), clock: document.getElementById('clock').textContent,
           v: Object.fromEntries(f.list.map((v, i) => [v.id, [f.positions[i * 2], f.positions[i * 2 + 1]]])) };
}"""


def settle(p):
    p.page.wait_for_function(SETTLED, timeout=60000)
    # The clock is drawn by the next animation frame, which software WebGL can take a while to reach.
    p.page.wait_for_function("document.getElementById('clock').textContent"
                             " === clockText(window.__viewer.state.fleet.drawnTime(performance.now()))", timeout=60000)
    return p.js(FRAME)


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc)


def clock_text(t):
    d = utc(t)
    return f"{d:%a %Y-%m-%d %H:%M:%S} UTC"


def farthest_m(a, b):
    """The largest distance in metres between two frames' positions of the same vehicles."""
    assert set(a["v"]) == set(b["v"]), "different vehicles"
    return max(math.hypot(a["v"][k][0] - b["v"][k][0], a["v"][k][1] - b["v"][k][1]) * 111320 for k in a["v"])


def vehicle_reads(p):
    return len([u for u in p.requests if "/gtfs-rt/vehicle-positions" in u])


def test_pause_freezes_the_map_and_resume_plays_on_without_a_jump(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(3)
        assert p.js("document.getElementById('copy-link').disabled"), "Copy link works only while paused"
        assert p.js("document.getElementById('play-pause').getAttribute('aria-pressed')") == "false"
        p.page.click("#play-pause")
        paused = settle(p)
        moment = p.js("window.__viewer.time.moment")
        assert moment % 5 == 0 and paused["d"] == moment
        assert paused["clock"] == clock_text(moment)
        assert p.js("document.getElementById('play-pause').getAttribute('aria-pressed')") == "true"
        assert not p.js("document.getElementById('copy-link').disabled")
        assert "paused" in p.js("document.getElementById('status').textContent")
        reads = vehicle_reads(p)
        p.page.wait_for_timeout(2000)
        later = p.js(FRAME)
        assert later["d"] == moment and later["clock"] == paused["clock"]
        assert farthest_m(paused, later) == 0, "a vehicle moved while paused"
        assert vehicle_reads(p) == reads, "the feed was read while paused"
        # Resume: the drawn time starts at the paused moment, every vehicle where it stands.
        updates = p.js("window.__viewer.updates")
        p.page.click("#play-pause")
        resumed = p.js(FRAME)
        assert resumed["d"] == moment and farthest_m(paused, resumed) < 0.01
        assert p.js("location.search") == f"?at={utc(moment):%Y-%m-%dT%H:%M:%S}Z&speed=60"
        assert "60x" in p.js("document.getElementById('status').textContent")
        assert p.js("document.getElementById('copy-link').disabled")
        p.js("window.__viewer.state.fleet.check(performance.now())")
        p.js(SAMPLER)
        p.updates(updates + 4)
        p.page.wait_for_timeout(500)
        w = p.js("window.__jumps")
        assert w["frames"] > 10 and w["jumps"] == [], w["jumps"][:10]
        assert w["ahead"] == 0 and w["behind"] == 0 and w["fast"] == 0, w
        assert p.js("window.__viewer.state.fleet.drawnTime(performance.now())") > moment + 60
        p.clean(base)
    finally:
        p.close()


def test_a_step_forward_then_back_returns_every_vehicle(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(2)
        assert p.js("document.getElementById('step-size').textContent") == "±1 min"
        p.page.click("#step-forward")   # pauses, then steps
        first = settle(p)
        moment = p.js("window.__viewer.time.moment")
        assert moment % 5 == 0 and first["d"] == moment and first["clock"] == clock_text(moment)
        assert p.js("window.__viewer.state.fleet.tCur") == moment
        p.page.click("#step-forward")
        ahead = settle(p)
        assert ahead["d"] == moment + 60 and ahead["clock"] == clock_text(moment + 60)
        assert farthest_m(first, ahead) > 100, "nothing moved in a step"
        # Half way through the slide back, the clock and the vehicles are half way.
        p.page.click("#step-back")
        p.page.wait_for_function(f"window.__viewer.state.fleet.tCur === {moment}")
        mid = p.js("""(() => { const f = window.__viewer.state.fleet, tw = f.tween;
                        return f.drawnTime(tw.at + tw.ms / 2); })()""")
        assert mid == pytest.approx(moment + 30)
        back = settle(p)
        assert back["d"] == moment and back["clock"] == first["clock"]
        assert farthest_m(first, back) < 0.5, "a vehicle is not where it was before the step"
        # Steps sent faster than the feed answers: one read per step, and the last one wins.
        reads = vehicle_reads(p)

        def slow(route):
            time.sleep(0.4)
            route.continue_()
        p.page.route("**/gtfs-rt/vehicle-positions*", slow)
        for _ in range(3):
            p.page.click("#step-forward")
        settle(p)
        assert vehicle_reads(p) - reads == 3
        assert p.js("window.__viewer.state.fleet.tCur") == moment + 180
        assert p.js("window.__viewer.time.moment") == moment + 180
        p.clean(base)
    finally:
        p.close()


def test_the_step_size_follows_the_speed(base, browser):
    for query, expected, text in [("&speed=1", 5, "±5 s"), ("&speed=10", 10, "±10 s"), ("&speed=60", 60, "±1 min"),
                                  ("", 5, "±5 s"), ("&resume=60", 60, "±1 min")]:
        p = Page(browser, f"{base}/?at={WEEKDAY_0800}{query}")
        try:
            p.updates(1)
            assert p.js("window.__viewer.stepS()") == expected, query
            assert p.js("document.getElementById('step-size').textContent") == text
            if "speed" not in query:   # loaded paused: the address is left as it was loaded
                assert p.js("location.search") == f"?at={WEEKDAY_0800}{query}"
                assert p.js("window.__viewer.time.playing") is False
            p.page.click("#step-forward")
            settle(p)
            moment = p.js("window.__viewer.time.moment")
            if "speed" not in query:
                assert moment == epoch(60) + expected
            assert p.js("window.__viewer.state.fleet.tCur") == moment
            p.clean(base)
        finally:
            p.close()
    p = Page(browser, f"{base}/?at=2026-01-01T00:00:00Z")   # the feed's first moment
    try:
        p.updates(1)
        assert p.js("stepS(300)") == 300
        assert p.js("document.getElementById('step-back').disabled")
        assert not p.js("document.getElementById('step-forward').disabled")
        reads = vehicle_reads(p)
        p.page.keyboard.press(",")
        p.page.wait_for_timeout(300)
        assert vehicle_reads(p) == reads and p.js("window.__viewer.time.moment") == 1767225600
        p.clean(base)
    finally:
        p.close()


def test_the_address_bar_is_the_copied_link_and_opens_the_same_frame(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60&seed=7#14/0/0/0/50",
             permissions=["clipboard-read", "clipboard-write"])
    try:
        p.updates(2)
        entries = p.js("history.length")
        p.page.click("#play-pause")
        settle(p)
        assert p.js("location.href") == p.js("window.__viewer.link()")
        p.page.click("#step-forward")
        frame = settle(p)
        link = p.js("window.__viewer.link()")
        assert p.js("location.href") == link
        moment = p.js("window.__viewer.time.moment")
        assert re.fullmatch(re.escape(base) + r"/\?at=2027-03-01T\d\d:\d\d:\d\dZ&resume=60&seed=7#[\d.\-/]+", link), link
        assert f"at={utc(moment):%Y-%m-%dT%H:%M:%S}Z" in link
        assert p.js("history.length") == entries, "a step added a history entry"
        before = p.js("document.getElementById('transport').getBoundingClientRect().top")
        p.page.click("#copy-link")
        p.page.wait_for_function("document.getElementById('flash').textContent === 'Link copied'")
        assert p.js("navigator.clipboard.readText()") == link
        assert p.js("document.getElementById('transport').getBoundingClientRect().top") == before
        # The link in a fresh page: the same frame, paused, resuming at the same speed.
        q = Page(browser, link)
        try:
            q.updates(1)
            again = settle(q)
            assert again["clock"] == frame["clock"] and again["d"] == frame["d"]
            assert farthest_m(frame, again) < 2
            assert q.js("window.__viewer.time.playing") is False and q.js("window.__viewer.stepS()") == 60
            assert q.js("location.href") == link
            q.clean(base)
        finally:
            q.close()
        p.clean(base)
    finally:
        p.close()


def test_copy_link_falls_back_to_a_field_without_the_clipboard(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}")
    try:
        p.updates(1)
        # The test origin is localhost, a secure context: stand in for plain http from another host.
        p.js("Object.defineProperty(window, 'isSecureContext', { value: false })")
        p.js("Object.defineProperty(navigator, 'clipboard', { value: undefined })")
        assert not p.js("document.getElementById('copy-link').disabled")
        p.page.click("#copy-link")
        p.page.wait_for_function("document.getElementById('flash').textContent !== ''")
        assert p.js("document.getElementById('flash').textContent") in ("Link copied", "Copy the selected link")
        assert not p.js("document.getElementById('link-box').hidden")
        field = p.js("(() => { const f = document.getElementById('link-field');"
                     " return [f.value, document.activeElement === f, f.selectionStart, f.selectionEnd]; })()")
        assert field[0] == p.js("window.__viewer.link()") and field[1]
        assert field[2] == 0 and field[3] == len(field[0])
        assert field[0].startswith(f"{base}/?at=2027-03-01T08:00:00Z")
        p.clean(base)
    finally:
        p.close()


def test_keys_pause_resume_and_step(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60")
    try:
        p.updates(2)
        assert p.js("getComputedStyle(document.getElementById('transport-hint')).display") != "none"
        p.js("document.activeElement.blur()")
        p.page.keyboard.press(" ")
        settle(p)
        moment = p.js("window.__viewer.time.moment")
        p.page.keyboard.press(".")
        settle(p)
        assert p.js("window.__viewer.time.moment") == moment + 60
        p.page.keyboard.press(",")
        settle(p)
        assert p.js("window.__viewer.time.moment") == moment
        # Arrows step on the bar; on the map they pan and do not step.
        p.page.focus("#step-forward")
        p.page.keyboard.press("ArrowRight")
        settle(p)
        assert p.js("window.__viewer.time.moment") == moment + 60
        p.page.focus(".maplibregl-canvas")
        p.page.keyboard.press("ArrowLeft")
        p.page.wait_for_timeout(300)
        assert p.js("window.__viewer.time.moment") == moment + 60
        # Space on another button keeps its meaning; typing in the time form never steps.
        p.page.focus("#time-toggle")
        p.page.keyboard.press(" ")
        assert not p.js("document.getElementById('time-form').hidden")
        assert p.js("window.__viewer.time.playing") is False
        p.page.focus("#time-time")
        p.page.keyboard.press(".")
        p.page.wait_for_timeout(300)
        assert p.js("window.__viewer.time.moment") == moment + 60
        assert p.js("document.getElementById('time-speed').value") == "0"
        # Holding full stop: a step, then another after 400 ms and every 250 ms.
        p.js("document.activeElement.blur()")
        p.page.keyboard.down(".")
        p.page.wait_for_timeout(1000)
        p.page.keyboard.up(".")
        steps = (p.js("window.__viewer.time.moment") - (moment + 60)) // 60
        assert 3 <= steps <= 5, steps
        settle(p)
        p.page.keyboard.press(" ")
        assert p.js("window.__viewer.time.playing") is True
        p.clean(base)
    finally:
        p.close()


def test_the_time_bar_fits_a_phone(base, browser):
    p = Page(browser, f"{base}/?at={WEEKDAY_0800}&speed=60", width=390, height=844, has_touch=True, is_mobile=True)
    try:
        p.updates(1)
        boxes = p.js("""[...document.querySelectorAll('#transport > *')].map((e) => {
                          const r = e.getBoundingClientRect(); return [e.id, r.left, r.top, r.right, r.bottom]; })""")
        panel = p.js("(() => { const r = document.getElementById('panel').getBoundingClientRect();"
                     " return [r.left, r.right, r.bottom]; })()")
        buttons = [b for b in boxes if b[0] != "step-size"]
        assert all(b[4] - b[2] >= 40 for b in buttons), boxes
        assert len({round((b[2] + b[4]) / 2) for b in boxes}) == 1, f"the bar wraps: {boxes}"
        assert max(b[3] for b in boxes) <= panel[1]
        legend = p.js("document.getElementById('legend-toggle').getBoundingClientRect().bottom")
        assert legend < 844 and panel[2] < 844 / 2
        assert p.js("getComputedStyle(document.getElementById('transport-hint')).display") == "none"
        p.page.tap("#step-forward")
        settle(p)
        assert p.js("window.__viewer.time.playing") is False
        p.page.tap("#play-pause")
        assert p.js("window.__viewer.time.playing") is True
        p.clean(base)
    finally:
        p.close()
