"""Read the whole world from a working tree: the two GeoJSON files and every gitsheets record.

The reader reads and parses. It does not judge: the validator (null_island.validate) checks what it
read. Records are parsed with the gitsheets Python package, the engine that writes them.

    from null_island.world import load
    w = load("path/to/repo")
    w.records("stops")      # parsed stop records, in path order
"""
import os
from dataclasses import dataclass, field

import gitsheets

from . import geojson

MAP = "world/map.geojson"
ALIGNMENTS = "world/alignments.geojson"
GEOJSON_FILES = (MAP, ALIGNMENTS)

# The sheets of specs/world/transit-network.md#sheets (depots among them), specs/world/service.md#sheets,
# specs/behaviors/traffic.md#the-typical-day and specs/behaviors/disruption.md#the-record-sheets.
SHEETS = ("stations", "stops", "lines", "routes", "line-stations", "route-stops", "depots",
          "services", "periods", "modes", "headways", "street-speeds", "signals",
          "delays", "cancellations", "detours", "slowdowns", "waits", "alerts")
# The kind each sheet gives its records' world ids (specs/world/format.md#ids).
KIND = {"stations": "station", "stops": "stop", "lines": "line", "routes": "route"}


@dataclass
class GeoFile:
    path: str                 # relative to the repo root
    text: str | None = None   # None when the file is missing or not UTF-8
    features: list = field(default_factory=list)
    error: str | None = None  # why it could not be read, if it could not


@dataclass
class RecordFile:
    path: str                 # relative to the repo root
    text: str | None = None
    record: dict | None = None
    error: str | None = None  # why it is not a record, if it is not


@dataclass
class Sheet:
    name: str
    config_path: str
    config: dict | None = None     # the [gitsheet] table, when the config parses
    error: str | None = None       # why the config could not be read
    files: list = field(default_factory=list)   # RecordFile, sorted by path bytes

    @property
    def root(self):
        return (self.config or {}).get("root")

    @property
    def template(self):
        return (self.config or {}).get("path")

    @property
    def schema(self):
        return (self.config or {}).get("schema")


@dataclass
class World:
    root: str
    geo: dict = field(default_factory=dict)      # relative path -> GeoFile
    sheets: dict = field(default_factory=dict)   # sheet name -> Sheet

    @property
    def map(self):
        return self.geo[MAP].features

    @property
    def alignments(self):
        return self.geo[ALIGNMENTS].features

    def records(self, sheet):
        """The parsed records of a sheet, in path order."""
        return [f.record for f in self.sheets[sheet].files if f.record is not None]

    def record_files(self, sheet):
        """(path, record) for each parsed record of a sheet, in path order."""
        return [(f.path, f.record) for f in self.sheets[sheet].files if f.record is not None]

    def stop_list(self, sheet, key, ident):
        """The station or stop ids of one line or route, in sequence order."""
        field_ = "station" if sheet == "line-stations" else "stop"
        rows = [r for r in self.records(sheet) if r.get(key) == ident and isinstance(r.get("sequence"), int)]
        return [r.get(field_) for r in sorted(rows, key=lambda r: r["sequence"])]

    def features(self):
        """The world as GeoJSON-like features with world ids, for drawing.

        Stations and stops become points. Lines and routes become their alignment, with the record's
        fields and the ordered world ids of their stops as properties.
        """
        out = list(self.map)
        for sheet in ("stations", "stops"):
            for r in self.records(sheet):
                props = {"id": f"{KIND[sheet]}/{r['id']}", "name": r["name"], **r["tags"]}
                if "mode" in r:
                    props["mode"] = r["mode"]
                out.append({"type": "Feature", "id": props["id"], "properties": props,
                            "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}})
        geom = {f["id"]: f["geometry"] for f in self.alignments}
        for sheet, stops_sheet, key, stop_kind in (("lines", "line-stations", "line", "station"),
                                                    ("routes", "route-stops", "route", "stop")):
            for r in self.records(sheet):
                wid = f"{KIND[sheet]}/{r['id']}"
                props = {"id": wid, "name": r["name"], "ref": r["ref"], "colour": r["colour"],
                         "mode": r.get("mode", "bus"), **r["tags"],
                         "stops": [f"{stop_kind}/{s}" for s in self.stop_list(stops_sheet, key, r["id"])]}
                if wid in geom:
                    out.append({"type": "Feature", "id": wid, "properties": props, "geometry": geom[wid]})
        return out


def find_root(start="."):
    """The nearest directory at or above start that holds .gitsheets/ and world/."""
    d = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(d, ".gitsheets")) and os.path.isdir(os.path.join(d, "world")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            raise FileNotFoundError(f"no Null Island world at or above {os.path.abspath(start)}")
        d = parent


def _read_geo(root, rel):
    g = GeoFile(rel)
    p = os.path.join(root, rel)
    if not os.path.isfile(p):
        g.error = "file is missing"
        return g
    try:
        g.features, g.text = geojson.read(p)
    except (UnicodeDecodeError, ValueError) as e:
        g.error = f"cannot be read: {e}"
    return g


def _parse(texts):
    """Parse TOML texts as records. Returns (record or None, error or None) per text."""
    try:
        return [(r, None) for r in gitsheets.parse_records(texts)] if texts else []
    except gitsheets.GitsheetsError:
        out = []
        for t in texts:
            try:
                out.append((gitsheets.parse_records([t])[0], None))
            except gitsheets.GitsheetsError as e:
                out.append((None, str(e).splitlines()[0]))
        return out


def _read_sheet(root, name):
    rel = f".gitsheets/{name}.toml"
    sheet = Sheet(name, rel)
    p = os.path.join(root, rel)
    if not os.path.isfile(p):
        sheet.error = "sheet config is missing"
        return sheet
    with open(p, "rb") as fh:
        try:
            text = fh.read().decode("utf-8")
        except UnicodeDecodeError as e:
            sheet.error = f"sheet config is not UTF-8: {e}"
            return sheet
    (cfg, err), = _parse([text])
    if err:
        sheet.error = f"sheet config does not parse: {err}"
        return sheet
    gs = cfg.get("gitsheet")
    if not isinstance(gs, dict):
        sheet.error = "sheet config has no [gitsheet] table"
        return sheet
    sheet.config = gs
    if not isinstance(sheet.root, str) or not sheet.root:
        return sheet
    paths = []
    for dirpath, _, names in os.walk(os.path.join(root, sheet.root)):
        for n in names:
            paths.append(os.path.relpath(os.path.join(dirpath, n), root).replace(os.sep, "/"))
    paths.sort(key=lambda s: s.encode())
    texts, files = [], []
    for rel_path in paths:
        f = RecordFile(rel_path)
        files.append(f)
        if not rel_path.endswith(".toml"):
            f.error = "is not a .toml record file"
            continue
        with open(os.path.join(root, rel_path), "rb") as fh:
            try:
                f.text = fh.read().decode("utf-8")
            except UnicodeDecodeError:
                f.error = "is not UTF-8"
                continue
        texts.append(f)
    for f, (rec, err) in zip(texts, _parse([f.text for f in texts])):
        f.record, f.error = rec, err and f"does not parse as TOML: {err}"
    sheet.files = files
    return sheet


def load(root=None):
    """Read the world at root, or at the nearest repo root above the current directory."""
    root = find_root() if root is None else os.path.abspath(root)
    w = World(root)
    for rel in GEOJSON_FILES:
        w.geo[rel] = _read_geo(root, rel)
    for name in SHEETS:
        w.sheets[name] = _read_sheet(root, name)
    return w
