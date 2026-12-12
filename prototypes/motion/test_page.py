"""Headless check of the motion prototype page. Not part of the default test run.

For each vehicle layer: the page loads with no console errors, draws frames with vehicles, and
the drawn state keeps the motion rule (on the shape, never past the latest update). Needs
Playwright with its Chromium and network access to the CDN that serves the pinned libraries:

    pip install -r prototypes/motion/requirements.txt
    python -m playwright install chromium
    pytest prototypes/motion/test_page.py
"""
import sys
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402


@pytest.fixture(scope="module")
def server():
    s = bench.start_server()
    yield s
    s.shutdown()


@pytest.mark.parametrize("approach", ["deck-icons", "deck-trips", "maplibre-symbols"])
def test_layer_draws_vehicles_cleanly(server, approach):
    url = f"http://127.0.0.1:{server.server_port}/prototypes/motion/?approach={approach}&n=50&u=1&speed=10"
    with playwright.sync_playwright() as p:
        browser, page, errors = bench.open_page(p, url, width=800, height=600)
        try:
            page.wait_for_function("window.__motion && window.__motion.ready", timeout=60000)
            # Three feed updates at u=1, so vehicles have moved between updates.
            page.wait_for_function("window.__motion.framesWithVehicles >= 3 && window.__motion.state.fleet.updates >= 5",
                                   timeout=60000)
            check = page.evaluate("window.__motion.state.fleet.check(performance.now())")
            page_errors = page.evaluate("window.__motion.errors")
        finally:
            browser.close()
    assert errors == [] and page_errors == []
    assert check["vehicles"] == 50
    assert check["maxOffShapeM"] < 0.5
    assert check["aheadOfLatestUpdate"] == 0
    assert check["behindPreviousUpdate"] == 0
