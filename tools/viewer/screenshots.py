#!/usr/bin/env python3
"""Draw the map viewer screenshots in docs/images/ from the real service.

    pip install -e '.[browser,render]' && python -m playwright install chromium
    null-island viewer-assets
    python tools/viewer/screenshots.py [--base http://127.0.0.1:8080]

Without --base it starts `null-island serve` on a free port and stops it after. Both images show a
weekday (Monday 2027-03-01) from 08:00 at ten times speed, a few feed updates in, so vehicles are
between stops: the whole island with the legend open, and downtown with the legend folded, looking
north over Null Island City Hall's courtyard and tower to Jarvus Square. Each is
written as an optimised PNG and must stay under 300 KB.
"""
import argparse
import io
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
QUERY = "?at=2027-03-01T08:00:00Z&speed=10"
SHOTS = [
    ("viewer-island.png", "", False),
    ("viewer-downtown.png", "#16.85/-0.0004/0.0010/-25/60", True),
]
LIMIT = 300 * 1024


def start_service():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    exe = os.path.join(os.path.dirname(sys.executable), "null-island")
    proc = subprocess.Popen([exe, "serve", "--root", str(REPO), "--port", str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(600):
        try:
            with urllib.request.urlopen(f"{base}/healthz", timeout=5):
                return proc, base
        except OSError:
            time.sleep(0.2)
    proc.terminate()
    raise SystemExit("the service did not start")


def optimise(png):
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", help="a running service (default: start one)")
    parser.add_argument("--size", default="1200x750")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright

    proc, base = (None, args.base) if args.base else start_service()
    width, height = (int(v) for v in args.size.split("x"))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            for name, camera, fold_legend in SHOTS:
                page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
                page.goto(f"{base}/{QUERY}{camera}")
                page.wait_for_function("window.__viewer && window.__viewer.updates >= 8", timeout=180000)
                if fold_legend and not page.evaluate("document.getElementById('legend').hidden"):
                    page.click("#legend-toggle")
                page.wait_for_timeout(1500)
                data = optimise(page.screenshot())
                path = REPO / "docs" / "images" / name
                path.write_bytes(data)
                print(f"{path.relative_to(REPO)}: {len(data)} bytes")
                if len(data) > LIMIT:
                    raise SystemExit(f"{name} is over {LIMIT} bytes")
                page.close()
            browser.close()
    finally:
        if proc:
            proc.terminate()
            proc.wait(timeout=30)


if __name__ == "__main__":
    main()
