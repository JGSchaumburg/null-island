"""Serve the motion prototype from the repo root, with the standard library only.

The page is at /prototypes/motion/ and reads /world/map.geojson and /world/alignments.geojson
as they are in the working tree. It also reads /prototypes/motion/network.json, which this
server builds on each request from the transit and service records: each line and route with
its mode, colour and ordered stop positions, and the mode speeds and dwell times. Nothing is
written to disk.

    python3 prototypes/motion/serve.py                  # http://127.0.0.1:8000/prototypes/motion/
    python3 prototypes/motion/serve.py --host 0.0.0.0   # reachable from a phone on the same network
"""
import argparse
import functools
import json
import tomllib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
NETWORK_PATH = "/prototypes/motion/network.json"


def _read(path):
    with open(path, "rb") as f:
        return tomllib.load(f)


def _records(directory):
    return [_read(p) for p in sorted(Path(directory).glob("*.toml"))]


def network(root=REPO):
    """Lines and routes with their ordered stop positions, and the mode timings."""
    transit = root / "world" / "transit"
    places = {}
    for rec in _records(transit / "stations"):
        places[("station", rec["id"])] = [rec["lon"], rec["lat"]]
    for rec in _records(transit / "stops"):
        places[("stop", rec["id"])] = [rec["lon"], rec["lat"]]

    out = []
    for sheet, kind, list_sheet, member in (
        ("lines", "line", "line-stations", "station"),
        ("routes", "route", "route-stops", "stop"),
    ):
        for rec in _records(transit / sheet):
            stops = sorted(_records(transit / list_sheet / rec["id"]), key=lambda r: r["sequence"])
            out.append({
                "id": f"{kind}/{rec['id']}",
                "mode": rec.get("mode", "bus"),
                "ref": rec["ref"],
                "colour": rec["colour"],
                "stops": [places[(member, s[member])] for s in stops],
            })

    modes = {}
    for rec in _records(root / "world" / "service" / "modes"):
        modes[rec["id"]] = {k: rec[k] for k in ("speed_kmh", "dwell_s", "layover_s")}
    return {"lines": sorted(out, key=lambda r: r["id"]), "modes": modes}


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == NETWORK_PATH:
            body = json.dumps(network()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        pass


def make_server(host="127.0.0.1", port=8000):
    handler = functools.partial(Handler, directory=str(REPO))
    return ThreadingHTTPServer((host, port), handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = make_server(args.host, args.port)
    print(f"Serving the repo root on http://{args.host}:{server.server_port}/prototypes/motion/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
