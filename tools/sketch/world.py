"""Read the whole world: the base map, the alignments and the gitsheets records.

Records are read from the working tree, so a hand edit is seen before it is committed. Each record
file is parsed, checked for canonical bytes, checked against its sheet's schema and checked against
its sheet's path template through the gitsheets Python package, the same engine that writes them.

    from world import load
    w = load()          # w.sheets["stops"] is a list of records, w.problems lists what is wrong

Sketch tooling: the real validator described in specs/world/validation.md replaces it.
"""
import os

import gitsheets

import world_io

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

MAP = "world/map.geojson"
ALIGNMENTS = "world/alignments.geojson"
SHEETS = ["stations", "stops", "lines", "routes", "line-stations", "route-stops",
          "services", "periods", "modes", "headways"]
# The kind each sheet gives its records' world ids (specs/world/format.md#ids).
KIND = {"stations": "station", "stops": "stop", "lines": "line", "routes": "route"}


class World:
    def __init__(self):
        self.map = []          # base map features
        self.alignments = []   # line and route alignment features
        self.sheets = {}       # sheet name -> records, in path order
        self.paths = {}        # sheet name -> record paths relative to the repo root, same order
        self.record_files = 0
        self.problems = []     # (rule code, message)

    def fail(self, code, message):
        self.problems.append((code, message))

    def stop_list(self, sheet, key, ident):
        """The stop or station ids of one line or route, in sequence order."""
        field = "station" if sheet == "line-stations" else "stop"
        rows = sorted((r for r in self.sheets[sheet] if r[key] == ident), key=lambda r: r["sequence"])
        return [r[field] for r in rows]

    def features(self):
        """The world as GeoJSON-like features with world ids, for drawing and geometry checks.

        Stations and stops become points. Lines and routes become their alignment, with the record's
        fields and the ordered world ids of their stops as properties.
        """
        out = list(self.map)
        for sheet in ("stations", "stops"):
            for r in self.sheets[sheet]:
                props = {"id": f"{KIND[sheet]}/{r['id']}", "name": r["name"], **r["tags"]}
                if "mode" in r:
                    props["mode"] = r["mode"]
                out.append({"type": "Feature", "id": props["id"], "properties": props,
                            "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}})
        geom = {f["id"]: f["geometry"] for f in self.alignments}
        for sheet, stops_sheet, key, stop_kind in (("lines", "line-stations", "line", "station"),
                                                    ("routes", "route-stops", "route", "stop")):
            for r in self.sheets[sheet]:
                wid = f"{KIND[sheet]}/{r['id']}"
                props = {"id": wid, "name": r["name"], "ref": r["ref"], "colour": r["colour"],
                         "mode": r.get("mode", "bus"), **r["tags"],
                         "stops": [f"{stop_kind}/{s}" for s in self.stop_list(stops_sheet, key, r["id"])]}
                if wid in geom:
                    out.append({"type": "Feature", "id": wid, "properties": props, "geometry": geom[wid]})
        return out


def _read_sheet(w, name):
    cfg_path = os.path.join(ROOT, ".gitsheets", name + ".toml")
    if not os.path.exists(cfg_path):
        w.fail("R1", f"missing sheet config .gitsheets/{name}.toml")
        w.sheets[name], w.paths[name] = [], []
        return
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = gitsheets.parse_records([fh.read()])[0]["gitsheet"]
    root, template, schema = cfg["root"], cfg["path"], cfg["schema"]
    files = []
    for dirpath, _, names in os.walk(os.path.join(ROOT, root)):
        for n in names:
            files.append(os.path.relpath(os.path.join(dirpath, n), ROOT))
    files.sort(key=lambda p: p.encode())
    texts, rels = [], []
    for rel in files:
        if not rel.endswith(".toml"):
            w.fail("R5", f"{rel} is under the {name} sheet's root but is not a record")
            continue
        with open(os.path.join(ROOT, rel), "rb") as fh:
            texts.append(fh.read().decode("utf-8"))
        rels.append(rel)
    records = gitsheets.parse_records(texts) if texts else []
    canonical = gitsheets.serialize_records(records) if records else []
    issues = gitsheets.validate_batch(schema, records) if records else []
    rendered = gitsheets.render_paths_batch(template, records) if records else []
    for rel, text, canon, iss, path in zip(rels, texts, canonical, issues, rendered):
        if text != canon:
            w.fail("R2", f"{rel} is not canonical; run: npx -y gitsheets check {name} {rel} --fix")
        for i in iss:
            w.fail("R3", f"{rel}: {'.'.join(str(x) for x in i['path']) or 'record'}: {i['message']}")
        if f"{root}/{path}.toml" != rel:
            w.fail("R4", f"{rel} should be at {root}/{path}.toml")
    w.sheets[name], w.paths[name] = records, rels
    w.record_files += len(records)


def load():
    w = World()
    for rel, dest in ((MAP, w.map), (ALIGNMENTS, w.alignments)):
        feats, text = world_io.read(os.path.join(ROOT, rel))
        if world_io.dumps(feats) != text:
            w.fail("F1", f"{rel} is not in canonical line form (one feature per line, sorted, 5 decimals)")
        dest.extend(feats)
    for name in SHEETS:
        _read_sheet(w, name)
    return w
