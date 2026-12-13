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
import os
import re
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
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

    def __init__(self, browser, url, width=1024, height=700):
        self.page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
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
        assert check["aheadOfLatestUpdate"] == 0 and check["behindPreviousUpdate"] == 0
        assert check["maxOffShapeM"] < 0.5
        frames = p.js("window.__viewer.frameMs.slice(5)")
        print(f"\nmedian frame time on this machine (software WebGL, a floor only): "
              f"{statistics.median(frames):.0f} ms over {len(frames)} frames")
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
