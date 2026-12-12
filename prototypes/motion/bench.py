"""Run the motion prototype's benchmark in headless Chromium and print the result table.

Needs Playwright (see requirements.txt) and its Chromium. With no GPU, Chromium renders WebGL in
software (SwiftShader), so the numbers are a floor for that machine, not what a laptop or phone
with a GPU will do.

    python prototypes/motion/bench.py --preset full --out result.json
    python prototypes/motion/bench.py --screenshot docs/images/motion-prototype.png
"""
import argparse
import json
import platform
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import serve  # noqa: E402

# Software WebGL on a machine with no GPU. On a machine with a GPU, pass --gpu to drop these.
SOFTWARE_GL = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]


def cpu_model():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def start_server():
    server = serve.make_server("127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def open_page(playwright, url, gpu=False, width=1280, height=800):
    browser = playwright.chromium.launch(channel="chromium", headless=True, args=[] if gpu else SOFTWARE_GL)
    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    return browser, page, errors


def table(result):
    rows = ["| Layer | N | Mean fps | Median fps | 5th pct fps | Worst 1 s | p99 ms | Max ms | Dropped | Main thread ms p50 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for c in result["cells"]:
        rows.append(f"| {c['approach']} | {c['n']} | {c['meanFps']} | {c['medianFps']} | {c['p5Fps']} | "
                    f"{c['worstSecondFps']} | {c['frameMs']['p99']} | {c['frameMs']['max']} | "
                    f"{c['droppedPct']}% | {round(c['jsMsPerFrame']['p50'] + c['renderMsPerFrame']['p50'], 2)} |")
    return "\n".join(rows)


# The documentation view: deck-icons, 300 vehicles, downtown at pitch 50, after a few updates.
SHOT_QUERY = "approach=deck-icons&n=300&u=1&speed=5&seed=1#15.3/-0.0025/0.0035/-35/50"


def screenshot(server, path, gpu):
    from playwright.sync_api import sync_playwright

    url = f"http://127.0.0.1:{server.server_port}/prototypes/motion/?{SHOT_QUERY}"
    with sync_playwright() as p:
        browser, page, errors = open_page(p, url, gpu=gpu, width=960, height=600)
        page.wait_for_function("window.__motion && window.__motion.ready && window.__motion.state.fleet.updates >= 6",
                               timeout=120000)
        page.screenshot(path=path)
        browser.close()
    server.shutdown()
    print(f"Saved {path}; console errors: {len(errors)}")
    return 1 if errors else 0


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preset", default="full", choices=["quick", "full"])
    parser.add_argument("--ns", help="comma-separated vehicle counts, overriding the preset")
    parser.add_argument("--measure", type=float, help="seconds measured per run, overriding the preset")
    parser.add_argument("--out", help="write the result JSON here")
    parser.add_argument("--screenshot", help="instead of measuring, save a screenshot of a fixed view here")
    parser.add_argument("--gpu", action="store_true", help="use the machine's GPU instead of SwiftShader")
    parser.add_argument("--look", default="target", choices=["target", "plain"],
                        help="target: antialiased with placeholder buildings; plain: neither")
    parser.add_argument("--size", default="1280x800", help="viewport in CSS pixels, WIDTHxHEIGHT")
    args = parser.parse_args()

    server = start_server()
    if args.screenshot:
        return screenshot(server, args.screenshot, args.gpu)
    query = f"bench={args.preset}&look={args.look}"
    if args.ns:
        query += f"&ns={args.ns}"
    if args.measure:
        query += f"&measure={args.measure:g}"
    url = f"http://127.0.0.1:{server.server_port}/prototypes/motion/?{query}"
    with sync_playwright() as p:
        width, height = (int(x) for x in args.size.split("x"))
        browser, page, errors = open_page(p, url, gpu=args.gpu, width=width, height=height)
        page.wait_for_function("(window.__benchResult && window.__benchResult.done) || (window.__motion && window.__motion.errors.length)",
                               timeout=0, polling=2000)
        failed = page.evaluate("window.__motion.errors")
        if failed:
            print("\n".join(failed), file=sys.stderr)
            return 2
        result = page.evaluate("window.__benchResult")
        result["host"] = {"cpu": cpu_model(), "cores": __import__("os").cpu_count(), "os": platform.platform(),
                          "browser": browser.version, "headless": True, "softwareGL": not args.gpu}
        result["consoleErrors"] = errors
        browser.close()
    server.shutdown()

    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    w = result["page"]["webgl"]
    print(f"Host: {result['host']['cpu']}, {result['host']['cores']} cores; Chromium {result['host']['browser']} headless")
    print(f"WebGL: {w['vendor']} / {w['renderer']}")
    print(f"Viewport {result['page']['viewport']} at {result['page']['devicePixelRatio']}x, "
          f"refresh {result['page']['refreshMs']} ms; console errors: {len(errors)}")
    print(table(result))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
