"""The world validator: every rule in specs/world/validation.md, one function per rule code.

    from null_island import validate, world
    problems = validate.run(world.load())   # [Problem(code, subject, message), ...]

Each rule yields (subject, message) pairs. The subject is the world id of the feature or record,
or the path of the file, that is wrong.
"""
import math
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import cached_property
from types import SimpleNamespace

import gitsheets
import shapely
from shapely.geometry import Point, shape
from shapely.ops import unary_union

from . import deadheads, detours, fleet, geojson, streets, tracks, traffic
from .world import ALIGNMENTS, KIND, MAP, SHEETS

# The distance rule (specs/world/format.md#the-distance-rule): metres per degree on both axes.
M_PER_DEG = 111_320

SLUG = re.compile(r"[a-z0-9][a-z0-9+-]*\Z")
TRANSIT_SLUG = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
HMS = re.compile(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9])\Z")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MODES = ("subway", "rail", "bus")
ROUTE_TYPE = {"subway": 1, "rail": 2, "bus": 3}

# Tolerances from the rules, in metres and square metres.
STOP_ON_ALIGNMENT_M = 3      # N4
BRIDGE_ZONE_M = 10           # N2
INTERCHANGE_M = 300          # N8
DISTRICT_OVERLAP_M2 = 1      # M3
DISTRICT_GAPS_M2 = 100       # M3
OFF_LAND_M = 2               # M4
DETOUR_END_M = 3             # D10, D12, D14
TEMPORARY_STOP_M = 3         # D14: an existing bus stop this near is used instead
DETOUR_STREET_M = 10         # D11
DETOUR_OFF_STREET_M = 1      # D11
ROAD_SHARE_M = streets.MEET_M      # T1
ALONG_ROAD_M = streets.ALONG_M     # T3, D16
STOP_FROM_ROAD_M = streets.STOP_M  # T4
PART_ALLOWANCE_M = 1             # M7
PART_MAX_HEIGHT_M = 300      # M7
STADIUM_ALLOWANCE_M = 1      # M9, M11, M13: how far a venue's features may stand outside its site
ENTRANCE_ON_OUTLINE_M = 1    # M10
STADIUM_ENTRANCES = 4        # M10
NEAREST_STATION_M = 800      # M11
FOOTWAY_ALONG_ROAD_M = 1     # M12: a footway may lie this near a road for this long, so it may cross one
VENUE_KINDS = ("stadium", "university", "aerodrome")   # venue sites (specs/world/base-map.md#venue-sites)
PARKING_ENTRANCE_ON_ROAD_M = 2    # M10
PARKING_ENTRANCE_FROM_LOT_M = 40  # M10
PARKING_FROM_STOP_M = 10     # M14
DEPOT_ALLOWANCE_M = 1        # M14, M16, M17
DEPOT_CLEAR_OF_STOPS_M = 20  # M15
GATE_TO_ROAD_M = 15          # M16
LEAD_TO_LINE_M = 1           # M17
ALIGNMENTS_JOIN_M = 1        # M21: two alignments of a mode join where they come this near
AEROWAY_ALLOWANCE_M = 1      # M18, M19: how far an aeroway may stand outside its site, or from what it touches
RUNWAY_HEADING_DEG = 5       # M18: a runway number is its heading in tens of degrees, rounded
IATA = re.compile(r"[A-Z]{3}\Z")
LEVEL_CROSSING_M = 1         # T9: a level crossing lies this near the place a road crosses a rail line
MIN_SEGMENT_M = 60           # T10: the stub rule
COLOUR = re.compile(r"#[0-9a-f]{6}\Z")

ANY = object()  # a tag that must be present, with any value

# Base map kinds (specs/world/base-map.md#feature-kinds): geometry, required tags with their allowed
# values, optional tags. Every feature also has id and name.
MAP_KINDS = {
    "island": ("Polygon", {"place": {"island"}}, set()),
    "coastline": ("LineString", {"natural": {"coastline"}}, set()),
    "district": ("Polygon", {"place": {"suburb"}, "landuse": {"residential", "commercial", "industrial"}},
                 {"label_point"}),
    "water": ("Polygon", {"natural": {"water"}, "water": {"lake", "strait"}}, {"label_point"}),
    "park": ("Polygon", {"leisure": {"park"}}, set()),
    "place": ("Point", {"place": {"sea"}}, set()),
    "poi": ("Point", {"amenity": {"townhall"}, "townhall:type": {"city"}}, set()),
    "road": ("LineString", {"highway": {"primary", "secondary", "residential"}}, {"embankment"}),
    "bridge": ("LineString", {"bridge": {"yes"}, "layer": {"1"}, "railway": {"rail"}, "carries": ANY}, set()),
    "building": ("Polygon", {"building": ANY}, {"height", "building:levels", "roof:shape", "building:colour",
                                                "amenity", "access", "bus", "railway", "aeroway"}),
    "building-part": ("Polygon", {"building:part": {"yes"}, "height": ANY},
                      {"min_height", "roof:shape", "building:colour"}),
    "stadium": ("Polygon", {"leisure": {"stadium"}, "capacity": ANY, "nearest_station": ANY}, set()),
    "pitch": ("Polygon", {"leisure": {"pitch"}, "sport": ANY}, set()),
    "plaza": ("Polygon", {"highway": {"pedestrian"}, "area": {"yes"}}, set()),
    "university": ("Polygon", {"amenity": {"university"}, "short_name": ANY, "nearest_station": ANY,
                               "demand:students": ANY, "demand:staff": ANY}, {"demand:beds"}),
    "footway": ("LineString", {"highway": {"footway"}}, set()),
    "entrance": ("Point", {"entrance": {"main", "yes"}}, {"ref"}),
    "parking": ("Polygon", {"amenity": {"parking"}, "parking": {"surface"},
                            "access": {"yes", "customers", "permissive", "private"}, "capacity": ANY}, {"ref"}),
    "depot": ("Polygon", {"landuse": {"industrial", "railway"}, "depot": {"bus", "train", "subway"}, "capacity": ANY},
              {"industrial"}),
    "parking-space": ("Polygon", {"amenity": {"parking_space"}, "access": {"private"}}, set()),
    "gate": ("Point", {"barrier": {"gate"}, "access": {"private"}}, set()),
    "track": ("LineString", {"railway": {"rail", "subway"}, "service": {"yard"}}, {"joins", "tunnel", "layer"}),
    "aerodrome": ("Polygon", {"aeroway": {"aerodrome"}, "iata": ANY, "demand:passengers_year": ANY,
                              "demand:passengers_day": ANY}, {"aerodrome:type", "nearest_station"}),
    "runway": ("LineString", {"aeroway": {"runway"}, "ref": ANY, "surface": ANY, "width": ANY}, set()),
    "taxiway": ("LineString", {"aeroway": {"taxiway"}, "width": ANY}, {"ref", "surface"}),
    "apron": ("Polygon", {"aeroway": {"apron"}}, {"surface"}),
    "boarding-gate": ("Point", {"aeroway": {"gate"}, "ref": ANY}, set()),
    "level-crossing": ("Point", {"railway": {"level_crossing"}}, set()),
}
ALIGNMENT_KINDS = {"line", "route"}

# Tags that must match a station's or line's mode exactly (specs/world/transit-network.md#osm-tags).
STATION_TAGS = {"subway": {"railway": "station", "public_transport": "station", "station": "subway", "subway": "yes"},
                "rail": {"railway": "station", "public_transport": "station", "train": "yes"}}
LINE_TAGS = {"subway": {"type": "route", "route": "subway", "railway": "subway"},
             "rail": {"type": "route", "route": "train", "railway": "rail"}}


@dataclass(frozen=True)
class Problem:
    code: str
    subject: str
    message: str

    def __str__(self):
        return f"{self.code} {self.subject}: {self.message}"


RULES = {}


def rule(code):
    def register(fn):
        RULES[code] = fn
        return fn
    return register


def run(w):
    """Check every rule. Returns the problems, in rule order."""
    ctx = Context(w)
    out = []
    for code, fn in RULES.items():
        for subject, message in fn(ctx):
            out.append(Problem(code, subject, message))
    return out


# ---------------------------------------------------------------- helpers


def is_feature(f):
    return isinstance(f, dict) and isinstance(f.get("id"), str)


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def metres(g):
    return shapely.transform(g, lambda a: a * M_PER_DEG)


def secs(hms):
    m = HMS.match(hms) if isinstance(hms, str) else None
    return None if not m else int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])


def ref_order(ref):
    return (0, int(ref), ref) if ref.isdigit() else (1, 0, ref)


def by_id(records):
    out = {}
    for r in records:
        if isinstance(r.get("id"), str):
            out.setdefault(r["id"], r)
    return out


class Context:
    """The world as read, with lookups and geometry built once for all rules."""

    def __init__(self, w):
        self.w = w
        self.map = [f for f in w.map if is_feature(f)]
        self.alignments = [f for f in w.alignments if is_feature(f)]
        self.map_by_id = {}
        for f in self.map:
            self.map_by_id.setdefault(f["id"], f)
        self.alignment_by_id = {}
        for f in self.alignments:
            self.alignment_by_id.setdefault(f["id"], f)
        self.stations = by_id(w.records("stations"))
        self.stops = by_id(w.records("stops"))
        self.lines = by_id(w.records("lines"))
        self.routes = by_id(w.records("routes"))
        self._geom = {}

    def kind(self, f):
        return f["id"].partition("/")[0]

    def of_kind(self, kind):
        return [f for f in self.map if self.kind(f) == kind]

    def geom(self, f):
        """The feature's geometry in metres, or None if it cannot be built."""
        key = id(f)
        if key not in self._geom:
            try:
                g = metres(shape(f["geometry"]))
                self._geom[key] = None if g.is_empty else g
            except Exception:
                self._geom[key] = None
        return self._geom[key]

    def point(self, r):
        lat, lon = r.get("lat"), r.get("lon")
        if not (is_number(lat) and is_number(lon)):
            return None
        return Point(lon * M_PER_DEG, lat * M_PER_DEG)

    def polygons(self, kind, **tags):
        out = []
        for f in self.of_kind(kind):
            props = f.get("properties") or {}
            g = self.geom(f)
            if g is not None and g.geom_type == "Polygon" and all(props.get(k) == v for k, v in tags.items()):
                out.append((f, g.buffer(0) if not g.is_valid else g))
        return out

    @cached_property
    def islands(self):
        return self.polygons("island")

    @cached_property
    def lakes(self):
        return self.polygons("water", water="lake")

    @cached_property
    def land(self):
        land = unary_union([g for _, g in self.islands]) if self.islands else shapely.Polygon()
        if self.lakes:
            land = land.difference(unary_union([g for _, g in self.lakes]))
        return land

    @cached_property
    def land_with_allowance(self):
        return self.land.buffer(OFF_LAND_M)

    @cached_property
    def island_with_allowance(self):
        """The islands with their lakes, for a causeway (M4)."""
        islands = unary_union([g for _, g in self.islands]) if self.islands else shapely.Polygon()
        return islands.buffer(OFF_LAND_M)

    @cached_property
    def land_within_allowance(self):
        return self.land.buffer(-OFF_LAND_M)

    @cached_property
    def roads(self):
        """The road features as the street model reads them (specs/world/streets.md)."""
        return streets.roads(self.w)

    def road_under(self, pts):
        """For each edge of a path of (lon, lat) points, whether one road holds it within 2 m (T3, D16)."""
        out = []
        for a, b in zip(pts, pts[1:]):
            p, q = streets._xy(a), streets._xy(b)
            out.append(any(streets.edge_along_road(p, q, r, ALONG_ROAD_M) for r in self.roads.values()))
        return out

    @cached_property
    def places(self):
        """The street model with districts and the paths that use it (null_island.traffic.Places), or None when it
        cannot be built from a broken world: other rules report why."""
        try:
            return traffic.Places(self.w)
        except Exception:
            return None

    def owners(self):
        """(sheet of stop lists, owner key, stop field, owner records, stop records) for lines and routes."""
        return (("line-stations", "line", "station", self.lines, self.stations),
                ("route-stops", "route", "stop", self.routes, self.stops))

    def stop_rows(self, sheet, key, ident):
        rows = [(p, r) for p, r in self.w.record_files(sheet)
                if r.get(key) == ident and isinstance(r.get("sequence"), int)]
        return sorted(rows, key=lambda pr: pr[1]["sequence"])

    def mode(self, owner_key, rec):
        return rec.get("mode") if owner_key == "line" else "bus"


# ---------------------------------------------------------------- Form


@rule("F1")
def f1_canonical_geojson(ctx):
    for rel, g in ctx.w.geo.items():
        if g.error:
            yield rel, g.error
            continue
        try:
            canon = geojson.dumps(g.features)
        except Exception as e:
            yield rel, f"cannot be written in canonical form: {e!r}"
            continue
        if canon != g.text:
            have, want = g.text.split("\n"), canon.split("\n")
            line = next((i for i, (a, b) in enumerate(zip(have, want), 1) if a != b), min(len(have), len(want)) + 1)
            yield rel, f"is not in canonical form, first difference at line {line}"


@rule("F2")
def f2_ids(ctx):
    for rel, kinds in ((MAP, set(MAP_KINDS)), (ALIGNMENTS, ALIGNMENT_KINDS)):
        for i, f in enumerate(ctx.w.geo[rel].features):
            if not isinstance(f, dict):
                yield f"{rel} line {i + 2}", "is not a GeoJSON feature"
                continue
            fid = f.get("id")
            if not isinstance(fid, str):
                yield f"{rel} line {i + 2}", "feature has no string id"
                continue
            kind, sep, slug = fid.partition("/")
            if not sep or kind not in kinds:
                yield fid, f"kind {kind!r} is not a kind of {rel}"
            elif not (TRANSIT_SLUG if kind in ALIGNMENT_KINDS else SLUG).match(slug):
                yield fid, f"slug {slug!r} is not a valid slug"
            props = f.get("properties")
            if not isinstance(props, dict) or props.get("id") != fid:
                got = props.get("id") if isinstance(props, dict) else None
                yield fid, f"properties.id is {got!r}, not the feature id"


@rule("F3")
def f3_unique_ids(ctx):
    seen = {}
    for rel, feats in ((MAP, ctx.map), (ALIGNMENTS, ctx.alignments)):
        for f in feats:
            seen.setdefault((rel, f["id"]), []).append(rel)
    for (rel, fid), where in seen.items():
        if len(where) > 1:
            yield fid, f"appears {len(where)} times in {rel}"
    for sheet, kind in KIND.items():
        count = {}
        for r in ctx.w.records(sheet):
            if isinstance(r.get("id"), str):
                count[r["id"]] = count.get(r["id"], 0) + 1
        for ident, n in count.items():
            if n > 1:
                yield f"{kind}/{ident}", f"{n} records in the {sheet} sheet have this id"
    records = {f"{KIND[s]}/{i}" for s in KIND for i in by_id(ctx.w.records(s))}
    for fid in sorted({f["id"] for f in ctx.map} & (records | set(ctx.alignment_by_id))):
        yield fid, f"is used by {MAP} and by a transit record or alignment"


@rule("F4")
def f4_names(ctx):
    for f in ctx.map:
        name = (f.get("properties") or {}).get("name") if isinstance(f.get("properties"), dict) else None
        if not isinstance(name, str) or not name.strip():
            yield f["id"], "has no name"
    for sheet, kind in KIND.items():
        for r in ctx.w.records(sheet):
            name = r.get("name")
            if not isinstance(name, str) or not name.strip():
                yield f"{kind}/{r.get('id')}", "has no name"


@rule("F5")
def f5_kinds_and_tags(ctx):
    for f in ctx.map:
        kind = ctx.kind(f)
        if kind not in MAP_KINDS:
            continue  # F2
        gtype, required, optional = MAP_KINDS[kind]
        geometry = f.get("geometry") if isinstance(f.get("geometry"), dict) else {}
        if geometry.get("type") != gtype:
            yield f["id"], f"geometry is {geometry.get('type')}, a {kind} is a {gtype}"
        props = f.get("properties") if isinstance(f.get("properties"), dict) else {}
        for tag, allowed in required.items():
            if tag not in props:
                yield f["id"], f"has no {tag} tag"
            elif allowed is not ANY and props[tag] not in allowed:
                yield f["id"], f"{tag}={props[tag]} is not allowed on a {kind}"
        extra = sorted(set(props) - set(required) - optional - {"id", "name"})
        if extra:
            yield f["id"], f"has tags the spec does not list for a {kind}: {', '.join(extra)}"
        if kind == "building" and "height" not in props and "building:levels" not in props:
            yield f["id"], "has neither height nor building:levels"
        lp = props.get("label_point")
        if "label_point" in props and not (isinstance(lp, list) and len(lp) == 2 and all(map(is_number, lp))):
            yield f["id"], "label_point is not [lon, lat]"
    for f in ctx.alignments:
        geometry = f.get("geometry") if isinstance(f.get("geometry"), dict) else {}
        if geometry.get("type") != "LineString":
            yield f["id"], f"geometry is {geometry.get('type')}, an alignment is a LineString"
        props = f.get("properties") if isinstance(f.get("properties"), dict) else {}
        if set(props) != {"id"}:
            yield f["id"], "an alignment has only the id property"
    for sheet, kind, want in (("stations", "station", STATION_TAGS), ("lines", "line", LINE_TAGS)):
        for r in ctx.w.records(sheet):
            if r.get("mode") in want and r.get("tags") != want[r["mode"]]:
                yield f"{kind}/{r.get('id')}", f"tags do not match mode {r['mode']}: want {want[r['mode']]}"


def _bad_number(v):
    """Why a coordinate is not allowed, or None."""
    if not is_number(v):
        return f"{v!r} is not a number"
    if not -0.1 <= v <= 0.1:
        return f"{v} is outside -0.1 to 0.1"
    if isinstance(v, float):
        try:
            if Decimal(repr(v)).as_tuple().exponent < -5:
                return f"{v} has more than 5 decimals"
        except InvalidOperation:
            return f"{v!r} is not a number"
    return None


def _positions(c):
    """Every number in a nested coordinate array."""
    if isinstance(c, list):
        for x in c:
            yield from _positions(x)
    else:
        yield c


@rule("F6")
def f6_coordinates(ctx):
    for f in ctx.map + ctx.alignments:
        geometry = f.get("geometry") if isinstance(f.get("geometry"), dict) else {}
        values = list(_positions(geometry.get("coordinates", [])))
        props = f.get("properties") if isinstance(f.get("properties"), dict) else {}
        if isinstance(props.get("label_point"), list):
            values += list(_positions(props["label_point"]))
        for v in values:
            why = _bad_number(v)
            if why:
                yield f["id"], f"coordinate {why}"
                break
    for sheet in ("stations", "stops"):
        for r in ctx.w.records(sheet):
            for axis in ("lat", "lon"):
                why = _bad_number(r.get(axis))
                if why:
                    yield f"{KIND[sheet]}/{r.get('id')}", f"{axis} {why}"


@rule("F7")
def f7_polygons(ctx):
    for f in ctx.map:
        geometry = f.get("geometry") if isinstance(f.get("geometry"), dict) else {}
        if geometry.get("type") != "Polygon":
            continue
        rings = geometry.get("coordinates")
        if not isinstance(rings, list) or not rings:
            yield f["id"], "polygon has no rings"
            continue
        ok = True
        for i, ring in enumerate(rings):
            which = "exterior ring" if i == 0 else f"hole {i}"
            if not isinstance(ring, list) or len(ring) < 4:
                yield f["id"], f"{which} has fewer than 4 positions"
                ok = False
                continue
            if ring[0] != ring[-1]:
                yield f["id"], f"{which} is not closed"
                ok = False
                continue
            try:
                ccw = shapely.LinearRing(ring).is_ccw
            except Exception:
                yield f["id"], f"{which} has bad positions"
                ok = False
                continue
            if ccw != (i == 0):
                yield f["id"], f"{which} is {'counterclockwise' if ccw else 'clockwise'}, " \
                               f"the right-hand rule wants {'counterclockwise' if i == 0 else 'clockwise'}"
        if ok:
            g = ctx.geom(f)
            if g is None or not g.is_valid:
                reason = shapely.is_valid_reason(g) if g is not None else "cannot be built"
                yield f["id"], f"polygon is not valid: {reason}"


# ---------------------------------------------------------------- Records


@rule("R1")
def r1_sheet_configs(ctx):
    for name in SHEETS:
        sheet = ctx.w.sheets[name]
        if sheet.error:
            yield sheet.config_path, sheet.error
            continue
        for key, typ in (("root", str), ("path", str), ("schema", dict)):
            if not isinstance(sheet.config.get(key), typ) or not sheet.config.get(key):
                yield sheet.config_path, f"[gitsheet] has no {key}"
        if isinstance(sheet.template, str) and sheet.template:
            try:
                fields = gitsheets.template_field_names(sheet.template)
            except gitsheets.GitsheetsError as e:
                yield sheet.config_path, f"path template does not compile: {e}"
                fields = []
            if isinstance(sheet.schema, dict):
                required = set(sheet.schema.get("required") or [])
                for fld in fields:
                    if fld not in required:
                        yield sheet.config_path, f"path template uses {fld!r}, which the schema does not require"
        if isinstance(sheet.schema, dict) and not _schema_compiles(sheet.schema):
            yield sheet.config_path, "schema does not compile"


def _schema_compiles(schema):
    try:
        gitsheets.validate_batch(schema, [{}])
        return True
    except gitsheets.GitsheetsError:
        return False


def _sheet_records(ctx):
    for name in SHEETS:
        sheet = ctx.w.sheets[name]
        files = [f for f in sheet.files if f.record is not None]
        if files:
            yield name, sheet, files


@rule("R2")
def r2_canonical_records(ctx):
    for name, _, files in _sheet_records(ctx):
        canon = gitsheets.serialize_records([f.record for f in files])
        for f, c in zip(files, canon):
            if f.text != c:
                yield f.path, f"is not canonical; run: npx -y gitsheets check {name} {f.path} --fix"


@rule("R3")
def r3_schemas(ctx):
    for _, sheet, files in _sheet_records(ctx):
        if not isinstance(sheet.schema, dict) or not _schema_compiles(sheet.schema):
            continue  # R1
        for f, issues in zip(files, gitsheets.validate_batch(sheet.schema, [f.record for f in files])):
            for i in issues:
                where = ".".join(str(x) for x in i["path"]) or "record"
                yield f.path, f"{where}: {i['message']}"


@rule("R4")
def r4_paths(ctx):
    for _, sheet, files in _sheet_records(ctx):
        if not isinstance(sheet.template, str) or not isinstance(sheet.root, str):
            continue  # R1
        try:
            rendered = gitsheets.render_paths_batch(sheet.template, [f.record for f in files])
        except gitsheets.GitsheetsError:
            rendered = []
            for f in files:
                try:
                    rendered.append(gitsheets.render_paths_batch(sheet.template, [f.record])[0])
                except gitsheets.GitsheetsError as e:
                    rendered.append(e)
        for f, path in zip(files, rendered):
            if isinstance(path, Exception):
                yield f.path, f"its path cannot be rendered: {path}"
            elif f"{sheet.root}/{path}.toml" != f.path:
                yield f.path, f"should be at {sheet.root}/{path}.toml"


@rule("R5")
def r5_only_records(ctx):
    for name in SHEETS:
        for f in ctx.w.sheets[name].files:
            if f.error:
                yield f.path, f"is under the {name} sheet's root but is not a record: it {f.error}"


# ---------------------------------------------------------------- Map


@rule("M1")
def m1_city_hall(ctx):
    poi = ctx.map_by_id.get("poi/city-hall")
    if poi is None:
        yield "poi/city-hall", "is missing"
    elif (poi.get("geometry") or {}).get("coordinates") != [0, 0]:
        at = (poi.get("geometry") or {}).get("coordinates")
        if isinstance(at, list) and all(map(is_number, at)):
            at = ", ".join(geojson.number(v) for v in at)
        yield "poi/city-hall", f"is at {at}, not 0, 0"
    st = ctx.stations.get("city-hall")
    if st is None:
        yield "station/city-hall", "is missing"
    elif st.get("lat") != 0 or st.get("lon") != 0:
        yield "station/city-hall", f"is at lat {st.get('lat')}, lon {st.get('lon')}, not 0, 0"


@rule("M2")
def m2_coastlines(ctx):
    coasts = [(f.get("geometry") or {}).get("coordinates") for f in ctx.of_kind("coastline")]
    for f in ctx.of_kind("island"):
        rings = (f.get("geometry") or {}).get("coordinates")
        if not isinstance(rings, list) or not rings:
            continue  # F7
        if rings[0] not in coasts:
            yield f["id"], "has no coastline equal to its exterior ring"


@rule("M3")
def m3_districts(ctx):
    districts = ctx.polygons("district")
    gaps = []
    for island, ig in ctx.islands:
        mine = [(f, g) for f, g in districts if g.intersection(ig).area > g.area / 2]
        for i, (a, ag) in enumerate(mine):
            for b, bg in mine[i + 1:]:
                overlap = ag.intersection(bg).area
                if overlap > DISTRICT_OVERLAP_M2:
                    yield a["id"], f"overlaps {b['id']} by {overlap:.1f} m²"
        cover = [g for _, g in mine] + [g for _, g in ctx.lakes if g.intersection(ig).area > g.area / 2]
        gap = ig.difference(unary_union(cover)).area if cover else ig.area
        gaps.append((island["id"], gap))
    total = sum(g for _, g in gaps)
    if total > DISTRICT_GAPS_M2:
        for ident, gap in gaps:
            if gap > 0:
                yield ident, (f"{gap:.0f} m² is not covered by districts or lakes "
                              f"({total:.0f} m² on all islands, at most {DISTRICT_GAPS_M2} m² allowed)")


@rule("M4")
def m4_on_land(ctx):
    for kind in ("road", "park", "district", "building", "building-part", *VENUE_KINDS, "pitch", "plaza", "footway",
                 "entrance", "parking", "depot", "parking-space", "gate", "track", "runway", "taxiway", "apron",
                 "boarding-gate"):
        for f in ctx.of_kind(kind):
            g = ctx.geom(f)
            if g is None:
                continue  # F5, F7
            if kind == "road" and (f.get("properties") or {}).get("embankment") == "yes":
                yield from _causeway_on_land(ctx, f, g)
                continue
            if not ctx.land_with_allowance.covers(g):
                off = g.difference(ctx.land)
                size = {"Polygon": f"{off.area:.0f} m²", "Point": "all"}.get(g.geom_type, f"{off.length:.0f} m")
                yield f["id"], f"{size} of it is off land, more than {OFF_LAND_M} m from the shore"


def _causeway_on_land(ctx, f, g):
    """A causeway, a road tagged embankment=yes, may cross a lake (specs/world/base-map.md#rules-per-kind): every
    point of it lies on its island, lakes and all, and its ends lie on land."""
    if g.geom_type != "LineString":
        return
    if not ctx.island_with_allowance.covers(g):
        yield f["id"], f"{g.difference(ctx.island_with_allowance).length:.0f} m of it is off its island: a causeway " \
                       "crosses a lake, never the sea"
    for end in (shapely.Point(g.coords[0]), shapely.Point(g.coords[-1])):
        if not ctx.land_with_allowance.covers(end):
            yield f["id"], f"its end at {end.x:.5f}, {end.y:.5f} is off land: a causeway ends on land"
    if g.difference(ctx.land_with_allowance).length <= 0:
        yield f["id"], "is tagged embankment=yes but crosses no lake"


@rule("M5")
def m5_bridges(ctx):
    for f in ctx.of_kind("bridge"):
        g = ctx.geom(f)
        if g is not None and g.difference(ctx.land).length <= 0:
            yield f["id"], "does not cross water"
        carries = (f.get("properties") or {}).get("carries")
        if carries not in ctx.alignment_by_id:
            yield f["id"], f"carries {carries!r}, which is not an alignment"


@rule("M6")
def m6_buildings(ctx):
    buildings = [(f, ctx.geom(f)) for f in ctx.of_kind("building")]
    buildings = [(f, g) for f, g in buildings if g is not None]
    parts = [(f, g) for f, g in ((f, ctx.geom(f)) for f in ctx.of_kind("building-part")) if g is not None]
    if not buildings and not parts:
        return
    others = [(f, ctx.geom(f)) for f in ctx.of_kind("road")]
    for f in ctx.alignments:
        kind, _, ident = f["id"].partition("/")
        if kind == "route" or (kind == "line" and (ctx.lines.get(ident) or {}).get("mode") == "rail"):
            others.append((f, ctx.geom(f)))
    others = [(f, g) for f, g in others if g is not None]
    for i, (a, ag) in enumerate(buildings):
        for b, bg in buildings[i + 1:]:
            if ag.relate_pattern(bg, "T********"):
                yield a["id"], f"overlaps {b['id']}"
    for a, ag in buildings + parts:
        for b, bg in others:
            if ag.relate_pattern(bg, "T********"):
                yield a["id"], f"overlaps {b['id']}"


def _part_heights(f):
    """(min_height, height) of a part, or None if either is not a number."""
    props = f.get("properties") or {}
    lo, hi = props.get("min_height", 0), props.get("height")
    return (lo, hi) if is_number(lo) and is_number(hi) else None


def _owner(ctx, part):
    """The building a part belongs to: the one whose slug, and a hyphen, begins the part's slug."""
    slug = part["id"].partition("/")[2]
    owners = [f for f in ctx.of_kind("building") if slug.startswith(f["id"].partition("/")[2] + "-")]
    return max(owners, key=lambda f: len(f["id"]), default=None)


@rule("M7")
def m7_building_parts(ctx):
    for f in ctx.of_kind("building") + ctx.of_kind("building-part"):
        colour = (f.get("properties") or {}).get("building:colour")
        if colour is not None and not (isinstance(colour, str) and COLOUR.match(colour)):
            yield f["id"], f"building:colour {colour!r} is not #rrggbb"
    for f in ctx.of_kind("building-part"):
        owner = _owner(ctx, f)
        if owner is None:
            yield f["id"], "belongs to no building: no building's slug and a hyphen begin its slug"
        else:
            g, og = ctx.geom(f), ctx.geom(owner)
            if g is not None and og is not None and not og.buffer(PART_ALLOWANCE_M).covers(g):
                yield f["id"], f"is not inside {owner['id']}"
        heights = _part_heights(f)
        if heights is None:
            yield f["id"], "height or min_height is not a number"
            continue
        lo, hi = heights
        if lo < 0:
            yield f["id"], f"min_height {lo} is below 0"
        if hi <= lo:
            yield f["id"], f"height {hi} is not above min_height {lo}"
        if hi > PART_MAX_HEIGHT_M:
            yield f["id"], f"height {hi} is over {PART_MAX_HEIGHT_M} m"
        top = (owner or {}).get("properties", {}).get("height")
        if owner is not None and is_number(top) and hi > top:
            yield f["id"], f"height {hi} is above its building's height {top}"


@rule("M8")
def m8_stacked_parts(ctx):
    parts = [(f, ctx.geom(f), _part_heights(f), _owner(ctx, f)) for f in ctx.of_kind("building-part")]
    parts = [p for p in parts if p[1] is not None and p[2] is not None and p[3] is not None]
    for i, (a, ag, (alo, ahi), ao) in enumerate(parts):
        for b, bg, (blo, bhi), bo in parts[i + 1:]:
            if ao is bo and alo < bhi and blo < ahi and ag.relate_pattern(bg, "T********"):
                yield a["id"], f"shares ground and height with {b['id']}: {alo} to {ahi} m and {blo} to {bhi} m"


def _surface_ways(ctx):
    """Roads, and rail and bus alignments, in metres: what runs on the ground."""
    out = [(f, ctx.geom(f)) for f in ctx.of_kind("road")]
    for f in ctx.alignments:
        kind, _, ident = f["id"].partition("/")
        if kind == "route" or (kind == "line" and (ctx.lines.get(ident) or {}).get("mode") == "rail"):
            out.append((f, ctx.geom(f)))
    return [(f, g) for f, g in out if g is not None]


def _stadium_buildings(ctx, site):
    """The buildings tagged building=stadium that lie inside a stadium site."""
    sg = ctx.geom(site)
    return [f for f in ctx.of_kind("building") if (f.get("properties") or {}).get("building") == "stadium"
            and sg is not None and ctx.geom(f) is not None and sg.buffer(STADIUM_ALLOWANCE_M).covers(ctx.geom(f))]


def _venue_sites(ctx):
    """Every venue site with its geometry in metres: stadiums, then universities."""
    return [(f, g) for kind in VENUE_KINDS for f in ctx.of_kind(kind) if (g := ctx.geom(f)) is not None]


def _whole(v, least):
    return isinstance(v, int) and not isinstance(v, bool) and v >= least


@rule("M9")
def m9_venues(ctx):
    sites = _venue_sites(ctx)
    ways = _surface_ways(ctx)
    covered = [g for f in ctx.of_kind("building") + ctx.of_kind("building-part") if (g := ctx.geom(f)) is not None]
    for f, g in sites:
        props = f.get("properties") or {}
        inside = g.buffer(STADIUM_ALLOWANCE_M)
        if ctx.kind(f) == "stadium":
            cap = props.get("capacity")
            if not _whole(cap, 1):
                yield f["id"], f"capacity {cap!r} is not a whole number above 0"
            if len(_stadium_buildings(ctx, f)) != 1:
                yield f["id"], f"holds {len(_stadium_buildings(ctx, f))} buildings tagged building=stadium, not 1"
            if not any(pg is not None and inside.covers(pg) for pg in map(ctx.geom, ctx.of_kind("pitch"))):
                yield f["id"], "holds no pitch"
        elif ctx.kind(f) == "aerodrome":
            iata = props.get("iata")
            if not (isinstance(iata, str) and IATA.match(iata)):
                yield f["id"], f"iata {iata!r} is not three capital letters"
            for key in ("demand:passengers_year", "demand:passengers_day"):
                if not _whole(props.get(key), 1):
                    yield f["id"], f"{key} {props.get(key)!r} is not a whole number above 0"
            terminals = [b for b in _terminals(ctx) if (bg := ctx.geom(b)) is not None and inside.covers(bg)]
            if len(terminals) != 1:
                yield f["id"], f"holds {len(terminals)} buildings tagged aeroway=terminal, not 1"
            if not any((rg := _runway_surface(ctx, r)) is not None and inside.covers(rg) for r in ctx.of_kind("runway")):
                yield f["id"], "holds no runway"
        else:
            short = props.get("short_name")
            if not (isinstance(short, str) and short.strip()):
                yield f["id"], f"short_name {short!r} is empty"
            for key, least in (("demand:students", 1), ("demand:staff", 1)):
                if not _whole(props.get(key), least):
                    yield f["id"], f"{key} {props.get(key)!r} is not a whole number above 0"
            if "demand:beds" in props and not _whole(props["demand:beds"], 0):
                yield f["id"], f"demand:beds {props['demand:beds']!r} is not a whole number of 0 or more"
            if not any((b.get("properties") or {}).get("building") == "university" and (bg := ctx.geom(b)) is not None
                       and inside.covers(bg) for b in ctx.of_kind("building")):
                yield f["id"], "holds no building tagged building=university"
        for b, bg in ways:
            if g.relate_pattern(bg, "T********"):
                yield f["id"], f"overlaps {b['id']}"
    for f in ctx.of_kind("building"):
        aeroway = (f.get("properties") or {}).get("aeroway")
        if aeroway is not None and aeroway != "terminal":
            yield f["id"], f"aeroway={aeroway} is not allowed on a building: only terminal"
    for kind in ("pitch", "plaza"):
        for f in ctx.of_kind(kind):
            g = ctx.geom(f)
            if g is None:
                continue  # F5, F7
            if not any(sg.buffer(STADIUM_ALLOWANCE_M).covers(g) for _, sg in sites):
                yield f["id"], f"a {kind} lies inside no venue site"
            if any(g.relate_pattern(bg, "T********") for bg in covered):
                yield f["id"], f"a {kind} lies under a building or building part"
            if kind == "plaza":
                for b, bg in ways:
                    if g.relate_pattern(bg, "T********"):
                        yield f["id"], f"overlaps {b['id']}"


def _lot_of(ctx, entrance):
    """The parking area an entrance belongs to: the one whose slug is the entrance's slug, or begins it with a hyphen."""
    slug = entrance["id"].partition("/")[2]
    lots = [f for f in ctx.of_kind("parking")
            if slug == f["id"].partition("/")[2] or slug.startswith(f["id"].partition("/")[2] + "-")]
    return max(lots, key=lambda f: len(f["id"]), default=None)


@rule("M10")
def m10_entrances(ctx):
    outlines = [(f, g.exterior) for f in ctx.of_kind("building")
                if (g := ctx.geom(f)) is not None and g.geom_type == "Polygon"]
    roads = [g for f in ctx.of_kind("road") if (g := ctx.geom(f)) is not None]
    count = {}
    for f in ctx.of_kind("entrance"):
        g = ctx.geom(f)
        if g is None:
            continue  # F5
        lot = _lot_of(ctx, f)
        if lot is not None:
            if not any(r.distance(g) <= PARKING_ENTRANCE_ON_ROAD_M for r in roads):
                yield f["id"], f"a parking entrance lies more than {PARKING_ENTRANCE_ON_ROAD_M} m from every road"
            lg = ctx.geom(lot)
            if lg is not None and lg.distance(g) > PARKING_ENTRANCE_FROM_LOT_M:
                yield f["id"], f"lies {lg.distance(g):.0f} m from {lot['id']}, more than {PARKING_ENTRANCE_FROM_LOT_M} m"
            continue
        on = [b for b, ring in outlines if ring.distance(g) <= ENTRANCE_ON_OUTLINE_M]
        if not on:
            yield f["id"], f"lies more than {ENTRANCE_ON_OUTLINE_M} m from every building's outline"
        for b in on:
            count[b["id"]] = count.get(b["id"], 0) + 1
    for f in ctx.of_kind("building"):
        if (f.get("properties") or {}).get("building") == "stadium" and count.get(f["id"], 0) < STADIUM_ENTRANCES:
            yield f["id"], f"has {count.get(f['id'], 0)} entrances on its outline, a stadium has at least " \
                           f"{STADIUM_ENTRANCES}"
    for f, g in _venue_sites(ctx):
        if not _main_entrances(ctx, g):
            yield f["id"], "holds no entrance tagged entrance=main"


def _main_entrances(ctx, site):
    """The entrances tagged entrance=main inside a venue site (in metres), within the allowance."""
    inside = site.buffer(STADIUM_ALLOWANCE_M)
    return [g for f in ctx.of_kind("entrance") if (f.get("properties") or {}).get("entrance") == "main"
            and (g := ctx.geom(f)) is not None and inside.covers(g)]


@rule("M11")
def m11_nearest_station(ctx):
    stations = {f"station/{i}": p for i, r in ctx.stations.items() if (p := ctx.point(r)) is not None}
    for f, g in _venue_sites(ctx):
        named = (f.get("properties") or {}).get("nearest_station")
        if named is None and ctx.kind(f) == "aerodrome":
            # An airport names its station once one serves it: once a station is within reach of its main entrances.
            gates = _main_entrances(ctx, g)
            near = sorted((min(e.distance(p) for e in gates), i) for i, p in stations.items()) if gates else []
            if near and near[0][0] <= NEAREST_STATION_M:
                yield f["id"], (f"names no nearest_station, but {near[0][1]} is {near[0][0]:.0f} m from its main "
                                f"entrances, within {NEAREST_STATION_M} m")
            continue
        if named not in stations:
            yield f["id"], f"nearest_station {named!r} is not a station"
            continue
        gates = _main_entrances(ctx, g)
        if not gates:
            continue  # M10
        at = lambda p: min(e.distance(p) for e in gates)  # noqa: E731
        far = at(stations[named])
        if far > NEAREST_STATION_M:
            yield f["id"], f"nearest_station {named} is {far:.0f} m from its main entrances, more than {NEAREST_STATION_M} m"
        nearer = sorted(i for i, p in stations.items() if at(p) < far)
        if nearer:
            yield f["id"], f"nearest_station {named} is {far:.0f} m from its main entrances, but {nearer[0]} is nearer"


@rule("M12")
def m12_footways(ctx):
    # The street model's own measure of two ways running along each other (T1), with footways as the second way.
    walks = streets.roads(SimpleNamespace(map=[{**f, "id": "road/" + f["id"].partition("/")[2]}
                                               for f in ctx.of_kind("footway")]))
    buildings = [(f, g) for f in ctx.of_kind("building") if (g := ctx.geom(f)) is not None]
    for f in ctx.of_kind("footway"):
        g = ctx.geom(f)
        if g is None:
            continue  # F5
        walk = walks.get(f["id"].partition("/")[2])
        for road in ctx.roads.values() if walk else ():
            along = streets.overlaps(road, walk, FOOTWAY_ALONG_ROAD_M)
            if along:
                yield f["id"], f"runs {along:.0f} m along road/{road.slug}: a footway may cross a street, never run along one"
        for b, bg in buildings:
            if g.relate_pattern(bg, "T********"):
                yield f["id"], f"passes through {b['id']}"


@rule("M13")
def m13_venue_features(ctx):
    for site, g in _venue_sites(ctx):
        slug = site["id"].partition("/")[2]
        inside = g.buffer(STADIUM_ALLOWANCE_M)
        for f in ctx.map:
            s = f["id"].partition("/")[2]
            if f is site or not (s == slug or s.startswith(f"{slug}-")):
                continue
            fg = ctx.geom(f)
            if fg is not None and not inside.covers(fg):
                yield f["id"], f"belongs to {site['id']} by its slug but lies outside it"


def _depots(ctx):
    """(feature, geometry in metres) of every depot site that parses."""
    return [(f, g) for f in ctx.of_kind("depot") if (g := ctx.geom(f)) is not None]


def _inside(sites, g, mode=None):
    """The depot sites, of a mode if given, that hold g with the allowance."""
    return [f for f, sg in sites if (mode is None or (f.get("properties") or {}).get("depot") in mode)
            and sg.buffer(DEPOT_ALLOWANCE_M).covers(g)]


@rule("M14")
def m14_parking(ctx):
    lots = [(f, g) for f in ctx.of_kind("parking") if (g := ctx.geom(f)) is not None]
    if not lots:
        return
    others = _surface_ways(ctx)
    for kind in (*VENUE_KINDS, "footway", "building", "building-part", "park", "water", "pitch", "plaza"):
        others += [(f, g) for f in ctx.of_kind(kind) if (g := ctx.geom(f)) is not None]
    points = [(f"station/{i}", p) for i, r in ctx.stations.items() if (p := ctx.point(r)) is not None]
    points += [(f"stop/{i}", p) for i, r in ctx.stops.items() if (p := ctx.point(r)) is not None]
    with_entrance = {_lot_of(ctx, f)["id"] for f in ctx.of_kind("entrance") if _lot_of(ctx, f) is not None}
    sites = _depots(ctx)
    for i, (f, g) in enumerate(lots):
        props = f.get("properties") or {}
        cap = props.get("capacity")
        if not (isinstance(cap, int) and not isinstance(cap, bool) and cap > 0):
            yield f["id"], f"capacity {cap!r} is not a whole number above 0"
        if f["id"] not in with_entrance and not _inside(sites, g):
            yield f["id"], "has no entrance"
        for b, bg in others + lots[i + 1:]:
            if g.relate_pattern(bg, "T********"):
                yield f["id"], f"overlaps {b['id']}"
        for pid, p in points:
            if g.distance(p) < PARKING_FROM_STOP_M:
                yield f["id"], f"lies {g.distance(p):.0f} m from {pid}, less than {PARKING_FROM_STOP_M} m"


@rule("M15")
def m15_depots(ctx):
    sites = _depots(ctx)
    ways = _surface_ways(ctx)
    areas = [(f, ctx.geom(f)) for kind in ("park", "water", *VENUE_KINDS) for f in ctx.of_kind(kind)]
    areas = [(f, g) for f, g in areas if g is not None]
    lots = [(f, g) for f in ctx.of_kind("parking") if (g := ctx.geom(f)) is not None]
    points = [(f"station/{i}", ctx.point(r)) for i, r in ctx.stations.items()]
    points += [(f"stop/{i}", ctx.point(r)) for i, r in ctx.stops.items()]
    for i, (f, g) in enumerate(sites):
        props = f.get("properties") or {}
        cap = props.get("capacity")
        if not (isinstance(cap, int) and not isinstance(cap, bool) and cap > 0):
            yield f["id"], f"capacity {cap!r} is not a whole number above 0"
        kind = props.get("depot")
        if kind == "bus" and (props.get("landuse") != "industrial" or props.get("industrial") != "depot"):
            yield f["id"], "a bus depot is landuse=industrial with industrial=depot"
        if kind in ("train", "subway") and (props.get("landuse") != "railway" or "industrial" in props):
            yield f["id"], f"a {kind} depot is landuse=railway with no industrial tag"
        for b, bg in ways + areas + sites[i + 1:]:
            if g.relate_pattern(bg, "T********"):
                yield f["id"], f"overlaps {b['id']}"
        for b, bg in lots:
            if g.relate_pattern(bg, "T********") and not g.buffer(DEPOT_ALLOWANCE_M).covers(bg):
                yield f["id"], f"overlaps {b['id']}, a parking area outside it"
        for ident, p in points:
            if p is not None and g.distance(p) < DEPOT_CLEAR_OF_STOPS_M:
                yield f["id"], f"lies {g.distance(p):.0f} m from {ident}, less than {DEPOT_CLEAR_OF_STOPS_M} m"


@rule("M16")
def m16_bus_depots(ctx):
    sites = _depots(ctx)
    roads = [g for f in ctx.of_kind("road") if (g := ctx.geom(f)) is not None]
    aprons = [(f, g) for f in ctx.of_kind("parking") if (g := ctx.geom(f)) is not None]
    spaces = [(f, g) for f in ctx.of_kind("parking-space") if (g := ctx.geom(f)) is not None]
    gates = [(f, g) for f in ctx.of_kind("gate") if (g := ctx.geom(f)) is not None]
    for f, g in spaces:
        if not _inside(sites, g):
            yield f["id"], "a parking space lies inside no depot site"
        if not any(ag.buffer(DEPOT_ALLOWANCE_M).covers(g) for _, ag in aprons):
            yield f["id"], "a parking space lies inside no parking apron"
    for f, g in gates:
        on = [s for s, sg in sites if (s.get("properties") or {}).get("depot") == "bus"
              and sg.exterior.distance(g) <= DEPOT_ALLOWANCE_M]
        if not on:
            yield f["id"], f"a gate lies more than {DEPOT_ALLOWANCE_M} m from every bus depot's outline"
        if not any(rg.distance(g) <= GATE_TO_ROAD_M for rg in roads):
            yield f["id"], f"a gate lies more than {GATE_TO_ROAD_M} m from every road"
    for f, g in sites:
        props = f.get("properties") or {}
        if props.get("depot") != "bus":
            continue
        inside = g.buffer(DEPOT_ALLOWANCE_M)
        held = [a for a, ag in aprons if inside.covers(ag)]
        if not held:
            yield f["id"], "a bus depot holds no parking apron"
        if not any(g.exterior.distance(gg) <= DEPOT_ALLOWANCE_M for _, gg in gates):
            yield f["id"], "a bus depot has no gate on its outline"
        bays = sum(1 for _, sg in spaces if inside.covers(sg))
        if props.get("capacity") != bays:
            yield f["id"], f"capacity {props.get('capacity')!r} is not its {bays} parking spaces"
        for a in held:
            cap = (a.get("properties") or {}).get("capacity")
            if cap != bays:
                yield a["id"], f"capacity {cap!r} is not its depot's {bays} parking spaces"
    for f in ctx.of_kind("building"):
        props, g = f.get("properties") or {}, ctx.geom(f)
        if g is None:
            continue
        if "amenity" in props:
            if props["amenity"] not in ("car_wash", "fuel"):
                yield f["id"], f"amenity={props['amenity']} is not allowed on a building"
            elif not _inside(sites, g, {"bus"}):
                yield f["id"], f"a building tagged amenity={props['amenity']} lies inside no bus depot"
        if "railway" in props:
            if props["railway"] != "workshop":
                yield f["id"], f"railway={props['railway']} is not allowed on a building"
            elif not _inside(sites, g, {"train", "subway"}):
                yield f["id"], "a building tagged railway=workshop lies inside no train or subway depot"


@rule("M17")
def m17_yards(ctx):
    sites = _depots(ctx)
    roads = [(f, g) for f in ctx.of_kind("road") if (g := ctx.geom(f)) is not None]
    mode = {"train": "rail", "subway": "subway"}
    leads = {}
    for f in ctx.of_kind("track"):
        g = ctx.geom(f)
        if g is None:
            continue
        props = f.get("properties") or {}
        joins = props.get("joins")
        if joins is None:
            holders = _inside(sites, g)
            if not holders:
                yield f["id"], "a track lies inside no depot site"
        else:
            ends = [Point(g.coords[0]), Point(g.coords[-1])]
            line = ctx.alignment_by_id.get(joins)
            ident = joins.partition("/")[2] if isinstance(joins, str) else None
            if line is None or not joins.startswith("line/"):
                yield f["id"], f"joins {joins!r}, which is not a line's alignment"
                holders = []
            else:
                lg = ctx.geom(line)
                if (ctx.lines.get(ident) or {}).get("mode") != props.get("railway"):
                    yield f["id"], f"a {props.get('railway')} lead joins {joins}, a line of another mode"
                holders = [s for s, sg in sites for a, b in (ends, ends[::-1])
                           if sg.buffer(DEPOT_ALLOWANCE_M).covers(a) and lg.distance(b) <= LEAD_TO_LINE_M]
                if not holders:
                    yield f["id"], (f"a lead does not run from inside a depot site to within {LEAD_TO_LINE_M} m "
                                    f"of {joins}")
            for s in holders:
                leads[s["id"]] = leads.get(s["id"], 0) + 1
        for s in holders:
            want = mode.get((s.get("properties") or {}).get("depot"))
            if want != props.get("railway"):
                yield f["id"], f"a railway={props.get('railway')} track lies in {s['id']}, a depot for {want or 'buses'}"
        # A subway lead may run underground to a portal inside its yard (specs/world/base-map.md#depots).
        tunnel, layer = props.get("tunnel"), props.get("layer")
        if tunnel is not None and (tunnel != "yes" or layer != "-1" or props.get("railway") != "subway"
                                   or joins is None):
            yield f["id"], "a track in a tunnel is a subway lead with tunnel=yes and layer=-1"
        elif layer is not None and tunnel is None:
            yield f["id"], "a track has layer only with tunnel=yes"
        if props.get("tunnel") != "yes":
            for r, rg in roads:
                if g.intersects(rg):
                    yield f["id"], f"crosses {r['id']}"
    for f, _ in sites:
        if (f.get("properties") or {}).get("depot") in mode and not leads.get(f["id"]):
            yield f["id"], "a yard has no lead: a track with joins"


def _terminals(ctx):
    return [f for f in ctx.of_kind("building") if (f.get("properties") or {}).get("aeroway") == "terminal"]


def _paved(ctx, f):
    """A runway's or taxiway's paved surface in metres: its line widened by half its width on each side, square at
    the ends. None when its geometry or width is unusable (F5, F7 and the rule itself report why)."""
    g, width = ctx.geom(f), (f.get("properties") or {}).get("width")
    if g is None or g.geom_type != "LineString" or not is_number(width) or width <= 0:
        return None
    return g.buffer(width / 2, cap_style="flat", join_style="mitre")


_runway_surface = _paved


def _aerodrome_sites(ctx):
    return [(f, g) for f in ctx.of_kind("aerodrome") if (g := ctx.geom(f)) is not None]


def _heading(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360


RUNWAY_REF = re.compile(r"(0[1-9]|[12][0-9]|3[0-6])/(0[1-9]|[12][0-9]|3[0-6])\Z")


@rule("M18")
def m18_runways(ctx):
    sites = _aerodrome_sites(ctx)
    runways = [(f, _runway_surface(ctx, f)) for f in ctx.of_kind("runway")]
    others = [(f, g) for kind in ("road", "building", "building-part", "parking")
              for f in ctx.of_kind(kind) if (g := ctx.geom(f)) is not None]
    for i, (f, surface) in enumerate(runways):
        props = f.get("properties") or {}
        g = ctx.geom(f)
        if g is None:
            continue  # F5, F7
        width = props.get("width")
        if not (is_number(width) and width > 0):
            yield f["id"], f"width {width!r} is not a number of metres above 0"
        coords = list(g.coords)
        if len(coords) != 2:
            yield f["id"], f"has {len(coords)} points: a runway is one straight line, end to end"
        ref = props.get("ref")
        m = RUNWAY_REF.match(ref) if isinstance(ref, str) else None
        if not m:
            yield f["id"], f"ref {ref!r} is not two runway numbers, 01 to 36, as NN/NN"
        elif len(coords) == 2:
            for number, (a, b) in zip(m.groups(), ((coords[0], coords[-1]), (coords[-1], coords[0]))):
                heading = _heading(a, b)
                off = abs((int(number) * 10 - heading + 180) % 360 - 180)
                if off > RUNWAY_HEADING_DEG:
                    yield f["id"], (f"runway {number} is at the end where the heading along the runway is "
                                    f"{heading:.0f} degrees, {off:.0f} from {int(number) * 10}")
        if surface is None:
            continue
        if not any(sg.buffer(AEROWAY_ALLOWANCE_M).covers(surface) for _, sg in sites):
            yield f["id"], "its paved surface lies inside no aerodrome site"
        for b, bg in others + [(r, rs) for r, rs in runways[i + 1:] if rs is not None]:
            if surface.relate_pattern(bg, "T********"):
                yield f["id"], f"its paved surface overlaps {b['id']}"


@rule("M19")
def m19_taxiways_aprons_gates(ctx):
    sites = _aerodrome_sites(ctx)
    inside = lambda g: any(sg.buffer(AEROWAY_ALLOWANCE_M).covers(g) for _, sg in sites)  # noqa: E731
    near = lambda g, others: any(g.distance(o) <= AEROWAY_ALLOWANCE_M for o in others)  # noqa: E731
    runways = [s for f in ctx.of_kind("runway") if (s := _runway_surface(ctx, f)) is not None]
    taxiways = [(f, _paved(ctx, f)) for f in ctx.of_kind("taxiway")]
    aprons = [(f, g) for f in ctx.of_kind("apron") if (g := ctx.geom(f)) is not None]
    for i, (f, surface) in enumerate(taxiways):
        width = (f.get("properties") or {}).get("width")
        if not (is_number(width) and width > 0):
            yield f["id"], f"width {width!r} is not a number of metres above 0"
        if surface is None:
            continue
        if not inside(surface):
            yield f["id"], "its paved surface lies inside no aerodrome site"
        if not near(surface, runways + [t for j, (_, t) in enumerate(taxiways) if j != i and t is not None]):
            yield f["id"], "touches no runway and no other taxiway"
    for f, g in aprons:
        if not inside(g):
            yield f["id"], "lies inside no aerodrome site"
        if not near(g, [t for _, t in taxiways if t is not None]):
            yield f["id"], "touches no taxiway"
    outlines = [(f, g.exterior) for f in _terminals(ctx) if (g := ctx.geom(f)) is not None and g.geom_type == "Polygon"]
    seen = {}
    for f in ctx.of_kind("boarding-gate"):
        g = ctx.geom(f)
        if g is None:
            continue  # F5
        ref = (f.get("properties") or {}).get("ref")
        site = next((s["id"] for s, sg in sites if sg.buffer(AEROWAY_ALLOWANCE_M).covers(g)), None)
        if site is None:
            yield f["id"], "lies inside no aerodrome site"
        elif (site, ref) in seen:
            yield f["id"], f"has ref {ref!r}, as {seen[(site, ref)]} in the same aerodrome has"
        else:
            seen[(site, ref)] = f["id"]
        if not any(ring.distance(g) <= AEROWAY_ALLOWANCE_M for _, ring in outlines):
            yield f["id"], f"lies more than {AEROWAY_ALLOWANCE_M} m from the outline of every terminal"
        if not near(g, [a for _, a in aprons]):
            yield f["id"], "lies on no apron"


@rule("M20")
def m20_water_and_labels(ctx):
    for f in ctx.of_kind("water") + ctx.of_kind("place"):
        props = f.get("properties") or {}
        g = ctx.geom(f)
        if g is None or not (props.get("water") == "strait" or props.get("place") == "sea"):
            continue
        # The allowance of M4, the other way: slivers along the shore from rounding to 5 decimals.
        if g.intersects(ctx.land_within_allowance):
            on = g.intersection(ctx.land)
            size = f"{on.area:.0f} m² of it lies" if g.geom_type == "Polygon" else "it lies"
            yield f["id"], f"{size} on land, more than {OFF_LAND_M} m from the shore: a strait or a sea is water"
    for f in ctx.map:
        lp = (f.get("properties") or {}).get("label_point")
        g = ctx.geom(f)
        if g is None or not (isinstance(lp, list) and len(lp) == 2 and all(map(is_number, lp))):
            continue  # F5
        if not g.covers(Point(lp[0] * M_PER_DEG, lp[1] * M_PER_DEG)):
            yield f["id"], "label_point lies outside the feature it labels"


def _depot_records(ctx):
    """(record path, record, depot site feature or None) for each depots record well formed enough to read. R3
    reports the rest."""
    out = []
    for path, r in ctx.w.record_files("depots"):
        serves = r.get("serves")
        if not (isinstance(r.get("id"), str) and isinstance(serves, list) and all(isinstance(x, str) for x in serves)
                and all(isinstance(r.get(k), int) and not isinstance(r.get(k), bool)
                        for k in ("report_s", "sign_off_s", "first_unit"))):
            continue
        site = ctx.map_by_id.get(f"depot/{r['id']}")
        out.append((path, r, site if site is not None and ctx.kind(site) == "depot" else None))
    return out


def _unit_mode(site):
    return fleet.UNIT_MODE.get((site.get("properties") or {}).get("depot"))


def _served(ctx, mode, ident):
    """The world id of the line or route a depot of a mode may serve, or None when it may not."""
    if mode == "bus":
        return f"route/{ident}" if ident in ctx.routes else None
    line = ctx.lines.get(ident)
    return f"line/{ident}" if line is not None and line.get("mode") == mode else None


def _schedule(ctx):
    """The schedule of the world, or None when a broken world cannot build one: other rules report why."""
    if "_schedule" not in ctx.__dict__:
        try:
            from . import schedule
            ctx.__dict__["_schedule"] = schedule.build(ctx.w)
        except Exception:
            ctx.__dict__["_schedule"] = None
    return ctx.__dict__["_schedule"]


def _depot_blocks(ctx):
    """depot world id -> (record, unit mode, service id -> [fleet.Block]) for each depot with a record, or None
    when the schedule cannot be built."""
    sched = _schedule(ctx)
    if sched is None:
        return None
    by_route = fleet.blocks(sched)
    out = {}
    for _, r, site in _depot_records(ctx):
        if site is None or (mode := _unit_mode(site)) is None:
            continue
        per = {}
        for ident in r["serves"]:
            rid = _served(ctx, mode, ident)
            for sid, bs in by_route.get(rid, {}).items():
                per.setdefault(sid, []).extend(bs)
        out[site["id"]] = (r, mode, per)
    return out


def _road_groups(ctx):
    """road slug -> the slug that names its network, joined through the street model's intersections (as T8)."""
    parent = {slug: slug for slug in ctx.roads}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i in ctx.places.st.intersections.values():
        for r in i.roads[1:]:
            if r in parent and i.roads[0] in parent:
                parent[find(r)] = find(i.roads[0])
    return {slug: find(slug) for slug in parent}


@rule("M21")
def m21_depots_serve_every_route(ctx):
    records = _depot_records(ctx)
    named = set()
    servers = {}
    for path, r, site in records:
        if site is None:
            yield path, f"names depot/{r['id']}, which is not a depot on the map"
            continue
        named.add(site["id"])
        mode = _unit_mode(site)
        if mode is None:
            continue  # F5
        if mode == "bus" and "reverse_s" in r:
            yield path, "has reverse_s, but a bus does not change ends: only a rail or subway yard has it"
        for ident in r["serves"]:
            rid = _served(ctx, mode, ident)
            if rid is None:
                what = "route" if mode == "bus" else f"{mode} line"
                yield path, f"serves {ident!r}, which is not a {what}: a {site['properties']['depot']} depot serves only those"
            else:
                servers.setdefault(rid, []).append(site["id"])
    for f in ctx.of_kind("depot"):
        if f["id"] not in named:
            yield f["id"], "has no depots record"
    for wid in [f"line/{i}" for i in ctx.lines] + [f"route/{i}" for i in ctx.routes]:
        got = servers.get(wid, [])
        if not got:
            yield wid, "is served by no depot"
        elif len(got) > 1:
            yield wid, f"is served by {len(got)} depots: {', '.join(sorted(got, key=str.encode))}"
    yield from _m21_reach(ctx, records)


def _m21_reach(ctx, records):
    """A depot reaches both terminals of every line or route it serves over its mode's network."""
    sites = _depots(ctx)
    gates = [(f, g) for f in ctx.of_kind("gate") if (g := ctx.geom(f)) is not None]
    groups = _road_groups(ctx) if ctx.places is not None and ctx.roads else None
    for path, r, site in records:
        mode = _unit_mode(site) if site is not None else None
        sg = ctx.geom(site) if site is not None else None
        if mode is None or sg is None:
            continue
        if mode == "bus":
            if groups is None:
                continue  # the street model cannot be built: T rules report why
            mine = [f for f, g in gates if sg.exterior.distance(g) <= DEPOT_ALLOWANCE_M]
            if not mine:
                continue  # M16: a bus depot has no gate on its outline
            reach = {groups.get(streets.nearest_road(ctx.places.st, *f["geometry"]["coordinates"])[1]) for f in mine}
            for ident in r["serves"]:
                if _served(ctx, mode, ident) is None:
                    continue
                rows = ctx.stop_rows("route-stops", "route", ident)
                ends = [rows[0][1].get("stop"), rows[-1][1].get("stop")] if rows else []
                for stop in dict.fromkeys(ends):
                    rec = ctx.stops.get(stop)
                    if rec is None or not (is_number(rec.get("lon")) and is_number(rec.get("lat"))):
                        continue  # N3, F6
                    net = groups.get(streets.nearest_road(ctx.places.st, rec["lon"], rec["lat"])[1])
                    if net not in reach:
                        yield site["id"], (f"no gate of it is on the road network of stop/{stop}, a terminal of "
                                           f"route/{ident}, so its buses cannot reach it")
        else:
            lines = {f"line/{i}": ctx.geom(a) for i, rec in ctx.lines.items() if rec.get("mode") == mode
                     and (a := ctx.alignment_by_id.get(f"line/{i}")) is not None and ctx.geom(a) is not None}
            start = set()
            for f in ctx.of_kind("track"):
                props, g = f.get("properties") or {}, ctx.geom(f)
                joins = props.get("joins")
                if g is None or joins not in lines:
                    continue
                if any(sg.buffer(DEPOT_ALLOWANCE_M).covers(Point(c)) for c in (g.coords[0], g.coords[-1])):
                    start.add(joins)
            if not start:
                continue  # M17: a yard has no lead, or its lead joins no line of its mode
            seen, todo = set(start), list(start)
            while todo:
                a = todo.pop()
                for b, bg in lines.items():
                    if b not in seen and lines[a].distance(bg) <= ALIGNMENTS_JOIN_M:
                        seen.add(b)
                        todo.append(b)
            for ident in r["serves"]:
                rid = _served(ctx, mode, ident)
                if rid is not None and rid in lines and rid not in seen:
                    yield site["id"], (f"no lead of it joins an alignment from which {rid} is reachable over the "
                                       f"{mode} alignments, so its trains cannot reach the line")


@rule("M22")
def m22_capacity_holds_the_fleet(ctx):
    blocks = _depot_blocks(ctx)
    if blocks is None:
        return
    ranges = []
    for wid, (r, mode, per) in blocks.items():
        peak = max((len(b) for b in per.values()), default=0)
        n = fleet.size(peak)
        cap = (ctx.map_by_id[wid].get("properties") or {}).get("capacity")
        if isinstance(cap, int) and not isinstance(cap, bool) and 0 < cap < n:   # M15 reports the rest
            yield wid, (f"capacity {cap} does not hold its fleet of {n}: a peak of {peak} blocks and "
                        f"{n - peak} spares")
        ranges.append((wid, mode, r["first_unit"], r["first_unit"] + n - 1))
    for i, (a, mode, lo, hi) in enumerate(ranges):
        for b, mode_b, lo_b, hi_b in ranges[i + 1:]:
            if mode == mode_b and lo <= hi_b and lo_b <= hi:
                yield a, (f"its units {mode}/{lo} to {mode}/{hi} share numbers with {b}'s, "
                          f"{mode}/{lo_b} to {mode}/{hi_b}")


def _yard_deadheads(ctx):
    """depot world id -> (D_out, D_in), the running times of each rail or subway yard's longest pull-out and
    pull-in, for the yards whose deadheads can be planned. A broken world plans none: other rules report why."""
    if "_yard_deadheads" not in ctx.__dict__:
        try:
            t = tracks.build(ctx.w)
            ctx.__dict__["_yard_deadheads"] = {d: t.longest(d) for d in {k[0] for k in t.deadheads}}
        except Exception:
            ctx.__dict__["_yard_deadheads"] = {}
    return ctx.__dict__["_yard_deadheads"]


@rule("M23")
def m23_no_unit_on_two_blocks(ctx):
    blocks = _depot_blocks(ctx)
    if blocks is None:
        return
    yards = dict(_yard_deadheads(ctx))
    modes = by_id(ctx.w.records("modes"))
    services = [r for r in ctx.w.records("services") if isinstance(r.get("id"), str)]
    pairs = []
    for i, day in enumerate(DAYS):
        nxt = DAYS[(i + 1) % 7]
        for a in services:
            for b in services:
                if a.get(day) is True and b.get(nxt) is True and (a["id"], b["id"]) not in pairs:
                    pairs.append((a["id"], b["id"]))
    for wid, (r, mode, per) in blocks.items():
        pull_out = (modes.get(mode) or {}).get("pull_out_s")
        if not isinstance(pull_out, int):
            continue  # S5
        d_out, d_in = yards.get(wid) or _bus_deadhead_times(ctx, wid, mode)
        for a, b in pairs:
            if not per.get(a) or not per.get(b):
                continue
            sign_off = max(x.last_arrival for x in per[a]) + d_in + r["sign_off_s"]
            report = 86400 + min(x.first_departure for x in per[b]) - pull_out - d_out - r["report_s"]
            if sign_off >= report:
                yield wid, (f"its last sign-off of {a} service, {sign_off} s, is not before its first report of "
                            f"{b} service the next day, {report} s from the same midnight, with its longest "
                            f"pull-in of {d_in} s and pull-out of {d_out} s: a unit could be on two blocks at once")


def _bus_deadheads(ctx):
    """The bus deadheads of the world (null_island.deadheads), or None when a broken world cannot give them:
    other rules report why."""
    if "_deadheads" not in ctx.__dict__:
        got = None
        if ctx.places is not None and _schedule(ctx) is not None:
            try:
                got = deadheads.build(ctx.w, tr=traffic.Traffic(ctx.w, ctx.places.st), sched=_schedule(ctx))
            except Exception:
                got = None
        ctx.__dict__["_deadheads"] = got
    return ctx.__dict__["_deadheads"]


def _bus_deadhead_times(ctx, wid, mode):
    """(D_out, D_in): a bus depot's longest pull-out and pull-in, in whole seconds, from its deadhead paths over
    the streets. (0, 0) for a depot that is not a bus depot, or whose deadheads cannot be planned."""
    if mode == "bus":
        d = _bus_deadheads(ctx)
        if d is not None:
            try:
                return d.longest(wid)
            except ValueError:
                return 0, 0   # a segment with no typical speed: T5 reports it
    return 0, 0


# ---------------------------------------------------------------- Network


@rule("N1")
def n1_stops_on_land(ctx):
    for sheet, recs in (("stations", ctx.stations), ("stops", ctx.stops)):
        for ident, r in recs.items():
            p = ctx.point(r)
            if p is not None and not ctx.land.contains(p):
                yield f"{KIND[sheet]}/{ident}", f"at lat {r['lat']}, lon {r['lon']} is not on land"


@rule("N2")
def n2_alignments_on_land(ctx):
    bridges = [(f, ctx.geom(f)) for f in ctx.of_kind("bridge")]
    for f in ctx.alignments:
        g = ctx.geom(f)
        if g is None:
            continue
        off = g.difference(ctx.land)
        for b, bg in bridges:
            if bg is not None and (b.get("properties") or {}).get("carries") == f["id"]:
                off = off.difference(bg.buffer(BRIDGE_ZONE_M))
        if off.length > 1e-6:
            yield f["id"], f"runs {off.length:.1f} m off land outside a bridge that carries it"


@rule("N3")
def n3_references(ctx):
    for sheet, key, field, owners, targets in ctx.owners():
        for path, r in ctx.w.record_files(sheet):
            if r.get(key) not in owners:
                yield path, f"names {key} {r.get(key)!r}, which does not exist"
            if r.get(field) not in targets:
                yield path, f"names {field} {r.get(field)!r}, which does not exist"
            elif key == "line" and r.get(key) in owners:
                want, got = owners[r[key]].get("mode"), targets[r[field]].get("mode")
                if want != got:
                    yield path, f"lists {got} station {r[field]} on {want} line {r[key]}"


@rule("N4")
def n4_stops_along_alignments(ctx):
    for sheet, key, field, owners, targets in ctx.owners():
        for ident in owners:
            wid = f"{key}/{ident}"
            al = ctx.alignment_by_id.get(wid)
            g = ctx.geom(al) if al is not None else None
            if g is None or g.geom_type != "LineString":
                continue  # N10, F5
            ids = [r.get(field) for _, r in ctx.stop_rows(sheet, key, ident)]
            loop = len(ids) > 2 and ids[0] == ids[-1]
            if loop and g.coords[0] != g.coords[-1]:
                yield wid, "is a loop but its alignment is not closed"
            last = -1.0
            for i, s in enumerate(ids):
                p = ctx.point(targets.get(s) or {})
                if p is None:
                    continue  # N3
                d = p.distance(g)
                if d > STOP_ON_ALIGNMENT_M:
                    yield wid, f"passes {field}/{s} at {d:.1f} m, more than {STOP_ON_ALIGNMENT_M} m"
                at = g.length if (loop and i == len(ids) - 1) else g.project(p)
                if at < last:
                    yield wid, f"{field}/{s} (sequence {i + 1}) is out of order along the alignment"
                last = at



@rule("N5")
def n5_served(ctx):
    served = {"station": set(), "stop": set()}
    for sheet, key, field, _, _ in ctx.owners():
        for r in ctx.w.records(sheet):
            served[field].add(r.get(field))
    for field, recs in (("station", ctx.stations), ("stop", ctx.stops)):
        for ident in recs:
            if ident not in served[field]:
                yield f"{field}/{ident}", "is not served by any line or route"


@rule("N6")
def n6_refs(ctx):
    seen = {}
    for kind, recs in (("line", ctx.lines), ("route", ctx.routes)):
        for ident, r in recs.items():
            mode, ref = (r.get("mode") if kind == "line" else "bus"), r.get("ref")
            if not isinstance(ref, str):
                continue  # R3
            if (mode, ref) in seen:
                yield f"{kind}/{ident}", f"ref {ref} is also the ref of {seen[(mode, ref)]}, both {mode}"
            seen.setdefault((mode, ref), f"{kind}/{ident}")
            want = f"{mode}-{ref.lower()}"
            if ident != want:
                yield f"{kind}/{ident}", f"id should be {want}, from mode {mode} and ref {ref}"


@rule("N7")
def n7_route_ref(ctx):
    serving = {}
    for r in ctx.w.records("route-stops"):
        route = ctx.routes.get(r.get("route"))
        if route is not None and isinstance(route.get("ref"), str):
            serving.setdefault(r.get("stop"), set()).add(route["ref"])
    for ident, r in ctx.stops.items():
        want = ";".join(sorted(serving.get(ident, ()), key=ref_order))
        got = (r.get("tags") or {}).get("route_ref")
        if got != want:
            yield f"stop/{ident}", f"route_ref is {got!r}, the routes that list it say {want!r}"


@rule("N8")
def n8_station_names(ctx):
    by_name = {}
    for ident, r in ctx.stations.items():
        if isinstance(r.get("name"), str):
            by_name.setdefault(r["name"], []).append((ident, r))
    for name, group in by_name.items():
        for i, (a, ar) in enumerate(group):
            for b, br in group[i + 1:]:
                if ar.get("mode") == br.get("mode"):
                    yield f"station/{b}", f"has the same name as {ar.get('mode')} station/{a}: {name!r}"
                    continue
                pa, pb = ctx.point(ar), ctx.point(br)
                if pa is not None and pb is not None and pa.distance(pb) > INTERCHANGE_M:
                    yield f"station/{b}", (f"shares the name {name!r} with station/{a} but is "
                                           f"{pa.distance(pb):.0f} m away, more than {INTERCHANGE_M} m")


@rule("N9")
def n9_stop_names(ctx):
    first = {}
    for ident, r in ctx.stops.items():
        name = r.get("name")
        if name in first:
            yield f"stop/{ident}", f"has the same name as stop/{first[name]}: {name!r}"
        first.setdefault(name, ident)


@rule("N10")
def n10_alignments_and_stops(ctx):
    count = {}
    for f in ctx.alignments:
        count[f["id"]] = count.get(f["id"], 0) + 1
    for sheet, key, _, owners, _ in ctx.owners():
        for ident in owners:
            wid = f"{key}/{ident}"
            if count.get(wid, 0) != 1:
                yield wid, f"has {count.get(wid, 0)} alignments, not exactly one"
            n = len(ctx.stop_rows(sheet, key, ident))
            if n < 2:
                yield wid, f"has {n} stops, fewer than two"
    for wid in count:
        kind, _, ident = wid.partition("/")
        if not ((kind == "line" and ident in ctx.lines) or (kind == "route" and ident in ctx.routes)):
            yield wid, "is an alignment with no line or route record"


@rule("N11")
def n11_run_time_on_last(ctx):
    for sheet, key, _, owners, _ in ctx.owners():
        for ident in owners:
            rows = ctx.stop_rows(sheet, key, ident)
            if rows and "run_time_s" in rows[-1][1]:
                yield rows[-1][0], f"sets run_time_s on the last stop of {key} {ident}"


# ---------------------------------------------------------------- Streets


@rule("T1")
def t1_roads_share_a_point_at_most(ctx):
    rs = list(ctx.roads.values())
    for i, a in enumerate(rs):
        for b in rs[i + 1:]:
            shared = streets.overlaps(a, b, ROAD_SHARE_M)
            if shared:
                yield f"road/{b.slug}", f"shares {shared:.0f} m with road/{a.slug}: two roads meet at a point at most"


@rule("T2")
def t2_road_slugs(ctx):
    for f in ctx.of_kind("road"):
        slug = f["id"].partition("/")[2]
        if "--" in slug:
            yield f["id"], "a road slug has no '--', which joins the roads of an intersection id"
        elif slug.isdigit():
            yield f["id"], "a road slug is not digits alone, which number a second meeting of two roads"


@rule("T3")
def t3_bus_alignments_on_streets(ctx):
    for f in ctx.alignments:
        if not f["id"].startswith("route/"):
            continue
        g = f.get("geometry") or {}
        pts = g.get("coordinates")
        if g.get("type") != "LineString" or not isinstance(pts, list) or len(pts) < 2:
            continue
        try:
            held = ctx.road_under([(float(p[0]), float(p[1])) for p in pts])
        except (TypeError, ValueError, IndexError):
            continue
        for k, ok in enumerate(held):
            if not ok:
                yield f["id"], (f"the edge from {pts[k]} to {pts[k + 1]} is not within {ALONG_ROAD_M} m of one road "
                                f"along its whole length")


@rule("T4")
def t4_bus_stops_by_a_road(ctx):
    for r in ctx.stops.values():
        p = ctx.point(r)
        if p is None or not ctx.roads:
            continue
        d = min(streets._distance_to_road(road, (p.x, p.y)) for road in ctx.roads.values())
        if d > STOP_FROM_ROAD_M:
            yield f"stop/{r['id']}", f"is {d:.1f} m from the nearest road, more than {STOP_FROM_ROAD_M} m"


# The typical day's sheets and the factor sheets, with their place fields in cascade order
# (specs/behaviors/traffic.md#validation).
TRAFFIC_PLACES = {"street-speeds": traffic.SEGMENT_LEVELS, "signals": traffic.INTERSECTION_LEVELS,
                  "slowdowns": traffic.SLOWDOWN_PLACES, "waits": traffic.WAIT_PLACES}
SAMPLES = 3       # how many examples a T5 line names
ROAD_CLASSES = MAP_KINDS["road"][1]["highway"]


def _places_given(sheet, r):
    return [f for f in TRAFFIC_PLACES[sheet] if f in r]


def _matched(ctx, sheet, field, names):
    if sheet in ("street-speeds", "slowdowns"):
        return ctx.places.segments(field, names)
    return ctx.places.intersections(field, names)


def _ids(ctx, kind):
    return sorted((r["id"] for r in ctx.w.records(kind) if isinstance(r.get("id"), str)), key=str.encode)


def _selects(r, service, period):
    services, periods = r.get("services"), r.get("periods")
    return ((not isinstance(services, list) or service in services)
            and (not isinstance(periods, list) or period in periods))


def _some(items):
    items = list(items)
    more = f" and {len(items) - SAMPLES} more" if len(items) > SAMPLES else ""
    return ", ".join(items[:SAMPLES]) + more


@rule("T5")
def t5_cascade(ctx):
    if ctx.places is None:
        return
    services, periods = _ids(ctx, "services"), _ids(ctx, "periods")
    for sheet, levels, what in (("street-speeds", traffic.SEGMENT_LEVELS, "segments"),
                                ("signals", traffic.INTERSECTION_LEVELS, "intersections")):
        recs = []
        for path, r in ctx.w.record_files(sheet):
            given = _places_given(sheet, r)
            if len(given) != 1:
                continue                                                   # T7
            field = given[0]
            names = r[field] if isinstance(r[field], list) else [r[field]]
            recs.append((path, r, field, names, _matched(ctx, sheet, field, names)))
        if sheet == "street-speeds":
            for cls in sorted({seg.highway for seg in ctx.places.st.segments.values()} & ROAD_CLASSES):    # F5 for others
                missing = [f"{sv} {pd}" for sv in services for pd in periods
                           if not any(f == "class" and cls in names and _selects(r, sv, pd)
                                      for _, r, f, names, _ in recs)]
                if missing:
                    yield f"world/traffic/{sheet}", (f"no class record gives {cls} segments a speed for "
                                                     f"{_some(missing)}: every segment needs a speed")
        for level in levels:
            at = [x for x in recs if x[2] == level]
            for i, (path_a, a, _, _, got_a) in enumerate(at):
                for path_b, b, _, _, got_b in at[i + 1:]:
                    both = sorted(got_a & got_b, key=str.encode)
                    when = [f"{sv} {pd}" for sv in services for pd in periods
                            if _selects(a, sv, pd) and _selects(b, sv, pd)]
                    if both and when:
                        yield path_b, (f"matches {len(both)} {what} that {path_a} also matches at the {level} level, "
                                       f"for {_some(when)}, such as {both[0]}: one record per place at each level")


@rule("T6")
def t6_traffic_names(ctx):
    if ctx.places is None:
        return
    st = ctx.places.st
    known = {"segments": (st.segments, "segment"), "intersections": (st.intersections, "intersection"),
             "streets": (st.roads, "road"), "areas": (ctx.places.districts, "district")}
    records = {"services": set(_ids(ctx, "services")), "periods": set(_ids(ctx, "periods"))}
    for sheet in TRAFFIC_PLACES:
        for path, r in ctx.w.record_files(sheet):
            for field in ("segments", "intersections", "streets", "areas"):
                got = r.get(field)
                if field not in TRAFFIC_PLACES[sheet] or not isinstance(got, list):
                    continue
                pool, what = known[field]
                for v in got:
                    if v not in pool:
                        yield path, f"{field} names {v!r}, which is not a {what}"
                if len(set(map(str, got))) != len(got):
                    yield path, f"{field} lists something twice"
            if sheet in ("street-speeds", "signals"):                      # D5 checks the factor sheets'
                for field, pool in records.items():
                    got = r.get(field)
                    if not isinstance(got, list):
                        continue
                    for v in got:
                        if v not in pool:
                            yield path, f"{field} names {v!r}, which is not a {field[:-1]}"
                    if len(set(map(str, got))) != len(got):
                        yield path, f"{field} lists something twice"


@rule("T7")
def t7_typical_records(ctx):
    for sheet in ("street-speeds", "signals"):
        for path, r in ctx.w.record_files(sheet):
            given = _places_given(sheet, r)
            if len(given) != 1:
                yield path, (f"has {' and '.join(given) if given else 'no place field'}: exactly one of "
                             f"{', '.join(TRAFFIC_PLACES[sheet])}")
    for path, r in ctx.w.record_files("signals"):
        ranged, cycle = "low_s" in r or "high_s" in r, r.get("cycle_s")
        if ranged and "cycle_s" in r:
            yield path, "has low_s and high_s and cycle_s: a drawn wait or a fixed cycle, never both"
        elif not ranged and "cycle_s" not in r:
            yield path, "has neither low_s and high_s nor cycle_s"
        elif ranged and not ("low_s" in r and "high_s" in r):
            yield path, "has one of low_s and high_s: a drawn wait needs both"
        lo, hi = r.get("low_s"), r.get("high_s")
        if isinstance(lo, int) and isinstance(hi, int) and lo > hi:
            yield path, f"low_s {lo} is more than high_s {hi}"
        offset = r.get("offset_s")
        if offset is not None and "cycle_s" not in r:
            yield path, "has offset_s without cycle_s"
        if isinstance(offset, int) and isinstance(cycle, int) and offset >= cycle:
            yield path, f"offset_s {offset} is not below cycle_s {cycle}"
        freq = r.get("frequency")
        if isinstance(cycle, int) and is_number(freq):
            red = Decimal(repr(freq)) * cycle
            if red != red.to_integral_value():
                yield path, (f"frequency {freq} times cycle_s {cycle} is {red.normalize()} s, "
                             f"not a whole number of seconds")


@rule("T8")
def t8_one_network_per_island(ctx):
    """The roads on an island form one network: a bus can drive from any of them to any other (specs/world/streets.md
    #one-network-per-island)."""
    if ctx.places is None or not ctx.roads:
        return
    parent = {slug: slug for slug in ctx.roads}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i in ctx.places.st.intersections.values():
        for r in i.roads[1:]:
            parent[find(r)] = find(i.roads[0])
    for island, ig in ctx.islands:
        near = ig.buffer(OFF_LAND_M)
        on = [slug for slug, f in ((f["id"].partition("/")[2], f) for f in ctx.of_kind("road"))
              if slug in parent and (g := ctx.geom(f)) is not None and g.intersects(near)]
        groups = {}
        for slug in on:
            groups.setdefault(find(slug), []).append(slug)
        if len(groups) > 1:
            main = max(groups.values(), key=lambda g: (len(g), [s.encode() for s in g]))
            for g in groups.values():
                if g is not main:
                    yield f"road/{sorted(g, key=str.encode)[0]}", (
                        f"is not joined to the rest of the roads on {island['id']}: {len(g)} road(s) apart from "
                        f"{len(main)}")


@rule("T9")
def t9_level_crossings(ctx):
    """Every place a road crosses a surface rail line at grade is a level crossing, and every level crossing is such
    a place (specs/world/base-map.md#level-crossings)."""
    rail = {f"line/{i}" for i, r in ctx.lines.items() if r.get("mode") == "rail"}
    lines = [(f["id"], g) for f in ctx.alignments
             if f["id"] in rail and (g := ctx.geom(f)) is not None and g.geom_type == "LineString"]
    bridges = [g for f in ctx.of_kind("bridge") if (g := ctx.geom(f)) is not None]
    roads = [(f["id"], g) for f in ctx.of_kind("road") if (g := ctx.geom(f)) is not None]
    marks = [(f, g) for f in ctx.of_kind("level-crossing") if (g := ctx.geom(f)) is not None]
    places = []
    for lid, lg in lines:
        ends = (Point(lg.coords[0]), Point(lg.coords[-1]))
        for rid, rg in roads:
            x = rg.intersection(lg)
            for q in getattr(x, "geoms", [x]):
                if q.is_empty or q.geom_type != "Point":
                    continue
                if min(q.distance(e) for e in ends) <= LEVEL_CROSSING_M:
                    continue   # the line ends on the road: a terminus, not a crossing
                if any(q.distance(b) <= LEVEL_CROSSING_M for b in bridges):
                    continue   # carried over the road on a bridge
                places.append((lid, rid, q))
    for lid, rid, q in places:
        n = sum(1 for _, g in marks if g.distance(q) <= LEVEL_CROSSING_M)
        if n != 1:
            at = [round(q.x / M_PER_DEG, 5), round(q.y / M_PER_DEG, 5)]
            yield rid, (f"crosses {lid} at grade at {at} with {n} level crossings within {LEVEL_CROSSING_M} m, "
                        f"not one")
    for f, g in marks:
        if not any(g.distance(q) <= LEVEL_CROSSING_M for _, _, q in places):
            yield f["id"], (f"is not within {LEVEL_CROSSING_M} m of a place where a road crosses a rail line at grade")


@rule("T10")
def t10_no_short_segments(ctx):
    """The stub rule: no segment, a dead end's last stretch included, is shorter than 60 m (specs/world/streets.md
    #the-grid-to-the-ring)."""
    if ctx.places is None:
        return
    for s in ctx.places.st.segments.values():
        if s.length < MIN_SEGMENT_M:
            yield f"road/{s.road.partition('/')[2] or s.road}", (
                f"has the segment {s.id}, {s.length:.1f} m long, shorter than {MIN_SEGMENT_M} m")


# ---------------------------------------------------------------- Service


@rule("S1")
def s1_headway_references(ctx):
    services = by_id(ctx.w.records("services"))
    periods = by_id(ctx.w.records("periods"))
    for path, h in ctx.w.record_files("headways"):
        if h.get("service") not in services:
            yield path, f"names service {h.get('service')!r}, which does not exist"
        if h.get("period") not in periods:
            yield path, f"names period {h.get('period')!r}, which does not exist"
        overrides = h.get("overrides")
        for k in (overrides if isinstance(overrides, dict) else {}):
            if k not in ctx.lines and k not in ctx.routes:
                yield path, f"overrides {k!r}, which is not a line or route"


@rule("S2")
def s2_everything_runs(ctx):
    services = by_id(ctx.w.records("services"))
    periods = by_id(ctx.w.records("periods"))
    runs = set()
    for h in ctx.w.records("headways"):
        if h.get("service") not in services or h.get("period") not in periods:
            continue
        overrides = h.get("overrides") if isinstance(h.get("overrides"), dict) else {}
        for kind, recs in (("line", ctx.lines), ("route", ctx.routes)):
            for ident, r in recs.items():
                mode = r.get("mode") if kind == "line" else "bus"
                if overrides.get(ident) is not None or h.get(mode) is not None:
                    runs.add(f"{kind}/{ident}")
    for kind, recs in (("line", ctx.lines), ("route", ctx.routes)):
        for ident in recs:
            if f"{kind}/{ident}" not in runs:
                yield f"{kind}/{ident}", "does not run in any period of any service"


@rule("S3")
def s3_periods(ctx):
    spans = []
    for path, p in ctx.w.record_files("periods"):
        a, b = secs(p.get("start")), secs(p.get("end"))
        if a is None or b is None:
            yield path, "start or end is not HH:MM:SS"
            continue
        if a >= b:
            yield path, f"starts at {p['start']}, not before its end {p['end']}"
            continue
        spans.append((a, b, path, p))
    spans.sort(key=lambda s: (s[0], s[1], s[2]))
    for i, (a1, b1, path1, p1) in enumerate(spans):
        for a2, b2, path2, p2 in spans[i + 1:]:
            if a2 < b1 and a1 < b2:
                yield path2, f"overlaps {path1}: {p2['start']} to {p2['end']} and {p1['start']} to {p1['end']}"


@rule("S4")
def s4_services(ctx):
    records = ctx.w.record_files("services")
    for d in DAYS:
        n = [r.get("id") for _, r in records if r.get(d) is True]
        if len(n) != 1:
            yield "world/service/services", f"{d} is in {len(n)} services ({', '.join(map(str, n)) or 'none'}), not one"
    for path, r in records:
        try:
            start, end = date.fromisoformat(r.get("start_date")), date.fromisoformat(r.get("end_date"))
        except (TypeError, ValueError):
            yield path, "start_date or end_date is not a date"
            continue
        if start > end:
            yield path, f"start_date {start} is after end_date {end}"


@rule("S5")
def s5_modes(ctx):
    modes = {}
    for r in ctx.w.records("modes"):
        modes.setdefault(r.get("id"), []).append(r)
    for m, rt in ROUTE_TYPE.items():
        got = modes.get(m, [])
        if len(got) != 1:
            yield f"world/service/modes/{m}.toml", f"there are {len(got)} {m} mode records, not one"
        elif got[0].get("route_type") != rt:
            yield f"world/service/modes/{m}.toml", f"route_type is {got[0].get('route_type')!r}, {m} is {rt}"


# ---------------------------------------------------------------- Disruptions


# specs/behaviors/disruption.md#the-record-sheets
DISRUPTION_SHEETS = ("delays", "cancellations", "detours", "slowdowns", "waits", "alerts")
FACTOR_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*\Z")
WINDOW_FIELDS = ("name", "added", "start", "end", "profiles", "services", "periods")


def _disruption_records(ctx):
    for sheet in DISRUPTION_SHEETS:
        for path, r in ctx.w.record_files(sheet):
            yield sheet, path, r


def _date(v):
    try:
        return date.fromisoformat(v) if isinstance(v, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) else None
    except ValueError:
        return None


@rule("D1")
def d1_record_ids(ctx):
    from . import profiles
    seen = {}
    for sheet, path, r in _disruption_records(ctx):
        rid = r.get("id")
        if not isinstance(rid, str) or len(rid) > 32 or not FACTOR_NAME.match(rid):
            yield path, f"id {rid!r} is not a factor name: a to z first, then a to z, 0 to 9 and single hyphens, at most 32"
            continue
        if rid in profiles.NAMED or rid in profiles.FACTORS:
            yield path, f"id {rid!r} is the name of a named profile or a rule factor"
        seen.setdefault(rid, []).append(path)
    for rid, paths in seen.items():
        if len(paths) > 1:
            for path in paths[1:]:
                yield path, f"id {rid!r} is also used by {paths[0]}"


@rule("D2")
def d2_dates(ctx):
    for _, path, r in _disruption_records(ctx):
        for key in ("added", "start", "end"):
            if key in r and _date(r[key]) is None:
                yield path, f"{key} {r[key]!r} is not a date YYYY-MM-DD"


@rule("D3")
def d3_windows(ctx):
    for _, path, r in _disruption_records(ctx):
        added, start, end = _date(r.get("added")), _date(r.get("start")), _date(r.get("end"))
        if added and start and start < added:
            yield path, f"starts on {start}, before it was added on {added}: a record never reaches back before its added date"
        first = start or added
        if first and end and not first < end:
            yield path, f"ends on {end}, not after its start {first}"


@rule("D4")
def d4_profiles(ctx):
    from . import profiles
    for _, path, r in _disruption_records(ctx):
        names = r.get("profiles")
        if not isinstance(names, list):
            continue
        for n in names:
            if n == "baseline":
                yield path, "joins baseline, which runs exactly on schedule and has no factors"
            elif n not in profiles.NAMED:
                yield path, f"profiles names {n!r}, which is not a named profile"
        if len(set(map(str, names))) != len(names):
            yield path, "profiles lists a profile twice"


@rule("D5")
def d5_references(ctx):
    services = by_id(ctx.w.records("services"))
    periods = by_id(ctx.w.records("periods"))
    owners = {**ctx.lines, **ctx.routes}
    places = {**ctx.stations, **ctx.stops}
    for _, path, r in _disruption_records(ctx):
        for key, known, what in (("routes", owners, "line or route"), ("services", services, "service"),
                                 ("periods", periods, "period"), ("stops", places, "station or stop")):
            got = r.get(key)
            if not isinstance(got, list):
                continue
            for v in got:
                if v not in known:
                    yield path, f"{key} names {v!r}, which is not a {what}"
            if len(set(map(str, got))) != len(got):
                yield path, f"{key} lists something twice"


@rule("D6")
def d6_stretches(ctx):
    for sheet in ("delays", "cancellations"):
        for path, r in ctx.w.record_files(sheet):
            yield from _d6_record(ctx, path, r, r.get("between") if sheet == "delays" else None,
                                  r.get("stops") if sheet == "cancellations" else None)


def _d6_record(ctx, path, r, between, stops):
    """A delay's `between` and a cancellation's `stops` on every listed route, and a loop's direction."""
    routes = [x for x in r.get("routes") or [] if x in ctx.lines or x in ctx.routes]
    for route in routes:
        key, sheet, fld = (("line", "line-stations", "station") if route in ctx.lines
                           else ("route", "route-stops", "stop"))
        listed = [row.get(fld) for _, row in ctx.stop_rows(sheet, key, route)]
        loop = len(listed) > 2 and listed[0] == listed[-1]
        if loop and r.get("direction") == 1:
            yield path, f"{route} is a loop, with direction 0 only"
        if isinstance(stops, list):
            for s in stops:
                n = listed.count(s)
                if n != 1:
                    yield path, (f"stops names {s!r}, which {route} serves {n} times, not once"
                                 + (" (a loop's first and last stop)" if n == 2 and loop else ""))
                elif s in (listed[0], listed[-1]):
                    yield path, f"stops names {s!r}, the first or last stop of {route}, which is never skipped"
        if not isinstance(between, list) or len(between) != 2:
            continue
        if between[0] == between[1]:
            yield path, "between names the same stop twice"
            continue
        for s in between:
            n = listed.count(s)
            if n != 1:
                yield path, (f"between names {s!r}, which {route} serves {n} times, not once"
                             + (" (a loop's first and last stop)" if n == 2 and loop else ""))


@rule("D7")
def d7_amounts(ctx):
    for path, r in ctx.w.record_files("delays"):
        lo, hi = r.get("low_s"), r.get("high_s")
        if isinstance(lo, int) and isinstance(hi, int) and lo > hi:
            yield path, f"low_s {lo} is more than high_s {hi}"


@rule("D8")
def d8_alerts(ctx):
    detours = by_id(ctx.w.records("detours"))
    parents = {**by_id(ctx.w.records("delays")), **by_id(ctx.w.records("cancellations")), **detours,
               **by_id(ctx.w.records("slowdowns")), **by_id(ctx.w.records("waits"))}
    attached = {}
    for path, r in ctx.w.record_files("alerts"):
        parent = r.get("attach")
        if parent is not None:
            if parent not in parents:
                yield path, (f"attach names {parent!r}, which is not a delays, cancellations, detours, slowdowns or "
                             f"waits record")
            elif parent in detours and r.get("effect") != "DETOUR":
                yield path, f"is attached to the detour {parent!r}, so its effect is DETOUR, not {r.get('effect')!r}"
            attached.setdefault(parent, []).append(path)
            for key in WINDOW_FIELDS:
                if key in r:
                    yield path, f"is attached to {parent!r} and takes its window from it, so it has no {key}"
        else:
            for key in ("name", "added", "profiles"):
                if key not in r:
                    yield path, f"stands alone, so it needs {key}"
            if not r.get("routes") and not r.get("stops"):
                yield path, "stands alone, so it needs at least one route or stop"
    for parent, paths in attached.items():
        for path in paths[1:]:
            yield path, f"{parent!r} already has an alert, {paths[0]}"
    for path, r in ctx.w.record_files("detours"):
        if r.get("id") not in attached:
            yield path, "a detour needs an attached alert with effect DETOUR"


def _detour_stops(ctx, r):
    """(listed stop slugs of the detour's route, loop, index of leave, index of rejoin), or None when the route
    is not a bus route or the stops are not served in order with one between."""
    route = r.get("route")
    if route not in ctx.routes:
        return None
    listed = [row.get("stop") for _, row in ctx.stop_rows("route-stops", "route", route)]
    loop = len(listed) > 2 and listed[0] == listed[-1]
    leave, rejoin = r.get("leave"), r.get("rejoin")
    if leave not in listed[:-1]:
        return None
    i = listed.index(leave)
    if rejoin not in listed[i + 1:]:
        return None
    j = listed.index(rejoin, i + 1)
    return (listed, loop, i, j) if j > i + 1 else None


def _detour_path(r):
    """The path as a list of (lon, lat), or None when it is not one."""
    pts = r.get("path")
    if not isinstance(pts, list) or len(pts) < 2:
        return None
    if not all(isinstance(p, list) and len(p) == 2 and all(is_number(v) for v in p) for p in pts):
        return None
    return [tuple(p) for p in pts]


@rule("D9")
def d9_detour_stops(ctx):
    for path, r in ctx.w.record_files("detours"):
        route = r.get("route")
        if route not in ctx.routes:
            yield path, f"route {route!r} is not a bus route"
            continue
        if _detour_stops(ctx, r) is None:
            yield path, (f"{route} does not serve leave {r.get('leave')!r} and then rejoin {r.get('rejoin')!r} "
                         f"with at least one stop between")
            continue
        listed, loop, _, _ = _detour_stops(ctx, r)
        if loop and r.get("direction") == 1:
            yield path, f"{route} is a loop, with direction 0 only"
        if r.get("replacements") and r.get("direction") is None:
            yield path, "has replacements, whose times are for one direction, so it needs a direction"


@rule("D10")
def d10_detour_path(ctx):
    for path, r in ctx.w.record_files("detours"):
        pts = _detour_path(r)
        if pts is None:
            yield path, "path is not a list of at least two [lon, lat] points"
            continue
        for v in (v for p in pts for v in p):
            why = _bad_number(v)
            if why:
                yield path, f"path: {why}"
        if any(a == b for a, b in zip(pts, pts[1:])):
            yield path, "path repeats a point"
        g = metres(shapely.LineString(pts))
        if not ctx.land_with_allowance.covers(g):
            yield path, f"path is more than {OFF_LAND_M} m off land"
        for key, end in (("leave", pts[0]), ("rejoin", pts[-1])):
            st = ctx.stops.get(r.get(key))
            p = ctx.point(st) if st else None
            if p is not None and p.distance(Point(end[0] * M_PER_DEG, end[1] * M_PER_DEG)) > DETOUR_END_M:
                yield path, f"path {'starts' if key == 'leave' else 'ends'} more than {DETOUR_END_M} m from its {key} stop"


@rule("D11")
def d11_detour_streets(ctx):
    roads = [ctx.geom(f) for f in ctx.of_kind("road")]
    near = unary_union([g.buffer(DETOUR_STREET_M) for g in roads if g is not None])
    for path, r in ctx.w.record_files("detours"):
        pts = _detour_path(r)
        if pts is None or any(a == b for a, b in zip(pts, pts[1:])):
            continue
        off = metres(shapely.LineString(pts)).difference(near).length
        if off > DETOUR_OFF_STREET_M:
            yield path, f"{off:.0f} m of the path is more than {DETOUR_STREET_M} m from every road"


@rule("D12")
def d12_replacements(ctx):
    for path, r in ctx.w.record_files("detours"):
        reps = r.get("replacements")
        pts = _detour_path(r)
        found = _detour_stops(ctx, r)
        if not isinstance(reps, list) or pts is None or found is None:
            continue
        reps = [x for x in reps if isinstance(x, dict)]
        listed, _, i, j = found
        d = r.get("direction") or 0
        ordered = pts if d == 0 else pts[::-1]
        line = metres(shapely.LineString(ordered))
        for x in reps:
            if ("stop" in x) == ("temporary" in x):
                yield path, "a replacement has exactly one of stop and temporary"
        slugs = [x["stop"] for x in reps if "stop" in x]
        if len(set(slugs)) != len(slugs):
            yield path, "replacements lists a stop twice"
        along, where = [], []
        for x in reps:
            if "stop" in x:
                slug = x["stop"]
                st = ctx.stops.get(slug)
                if st is None:
                    yield path, f"replacements names {slug!r}, which is not a bus stop"
                    continue
                if slug in listed:
                    yield path, f"replacements names {slug!r}, which {r['route']} already serves"
                p = ctx.point(st)
                if p is None:
                    continue
                if line.distance(p) > DETOUR_END_M:
                    yield path, f"replacement stop {slug!r} is more than {DETOUR_END_M} m from the path"
            else:
                p = ctx.point(x)                          # D14 checks the rest of a temporary stop
                if p is None:
                    continue
            along.append(line.project(p))
            where.append((p.x / M_PER_DEG, p.y / M_PER_DEG))
        if along != sorted(along):
            yield path, "replacements are not in the order the trip meets them along the path"
        span = _detour_span(ctx, r, d, i, j)
        if span is None or len(where) != len(reps):
            continue
        dwell, run, speed = span
        times = []
        for x, (lon, lat) in zip(reps, where):
            t = x.get("travel_s")
            times.append(t if t is not None else detours.derived_travel(ordered, lon, lat, dwell, speed))
        if not all(isinstance(t, int) for t in times):
            continue
        if any(b <= a for a, b in zip(times, times[1:])):
            yield path, f"travel_s, given or derived, is not strictly increasing: {times}"
        if times and times[0] <= dwell:
            yield path, f"the first replacement stop's travel_s {times[0]} is not after the departure, {dwell} s after the arrival where the trip leaves its shape"
        if times and times[-1] >= run + (r.get("delay_s") or 0):
            yield path, f"the last replacement stop's travel_s {times[-1]} is not before the arrival where the trip rejoins its shape, {run + (r.get('delay_s') or 0)} s after"


def _detour_span(ctx, r, d, i, j):
    """(scheduled dwell at the stop where the trip leaves its shape, scheduled seconds from its arrival there to
    the arrival where it rejoins, the mode's speed in km/h) for the detour's direction, or None when the schedule
    cannot be built."""
    try:
        from . import schedule
        built = ctx.__dict__.setdefault("_schedule", schedule.build(ctx.w))
    except Exception:
        return None
    for route in built.routes:
        if route.route_id != f"route/{r['route']}" or d >= len(route.patterns):
            continue
        trip = next((t for t in built.trips if t.pattern is route.patterns[d]), None)
        if trip is None:
            return None
        places = [st.stop.place for st in trip.stop_times]
        leave, rejoin = (r["leave"], r["rejoin"]) if d == 0 else (r["rejoin"], r["leave"])
        a = places.index(f"stop/{leave}")
        b = places.index(f"stop/{rejoin}", a + 1)
        sa, sb = trip.stop_times[a], trip.stop_times[b]
        return sa.departure - sa.arrival, sb.arrival - sa.arrival, route.patterns[d].speed_kmh
    return None


@rule("D13")
def d13_detour_overlap(ctx):
    seen = []
    for path, r in ctx.w.record_files("detours"):
        first, end = _date(r.get("start")) or _date(r.get("added")), _date(r.get("end"))
        if first is None:
            continue
        for other_path, o, ofirst, oend in seen:
            if o.get("route") != r.get("route"):
                continue
            if r.get("direction") is not None and o.get("direction") is not None and r["direction"] != o["direction"]:
                continue
            if (end is None or ofirst < end) and (oend is None or first < oend):
                yield path, f"can apply to the same trips on the same service dates as {other_path}"
        seen.append((path, r, first, end))


@rule("D14")
def d14_temporary_stops(ctx):
    roads = [ctx.geom(f) for f in ctx.of_kind("road")]
    near = unary_union([g.buffer(DETOUR_STREET_M) for g in roads if g is not None])
    stops = [p for p in (ctx.point(st) for st in ctx.stops.values()) if p is not None]
    for path, r in ctx.w.record_files("detours"):
        reps = r.get("replacements")
        if not isinstance(reps, list):
            continue
        pts = _detour_path(r)
        line = metres(shapely.LineString(pts)) if pts is not None else None
        seen = set()
        for x in reps:
            if not isinstance(x, dict):
                continue
            if "stop" in x:
                for key in ("name", "lat", "lon"):
                    if key in x:
                        yield path, f"replacement {x['stop']!r} is an existing stop, so it has no {key}"
                continue
            slug = x.get("temporary")
            if not isinstance(slug, str):
                continue
            if not FACTOR_NAME.match(slug) or len(slug) > 32:
                yield path, f"temporary stop {slug!r} is not a slug in the factor name grammar of at most 32 characters"
            if slug in seen:
                yield path, f"temporary stop {slug!r} is listed twice"
            seen.add(slug)
            name = x.get("name")
            if not isinstance(name, str) or not 1 <= len(name) <= 100:
                yield path, f"temporary stop {slug!r} needs a name of 1 to 100 characters"
            for key in ("lat", "lon"):
                why = _bad_number(x.get(key))
                if why:
                    yield path, f"temporary stop {slug!r} {key}: {why}"
            p = ctx.point(x)
            if p is None:
                continue
            if not ctx.land_with_allowance.covers(p):
                yield path, f"temporary stop {slug!r} is more than {OFF_LAND_M} m off land"
            if line is not None and line.distance(p) > DETOUR_END_M:
                yield path, f"temporary stop {slug!r} is more than {DETOUR_END_M} m from the path"
            if not near.covers(p):
                yield path, f"temporary stop {slug!r} is more than {DETOUR_STREET_M} m from every road"
            close = min((q.distance(p) for q in stops), default=math.inf)
            if close <= TEMPORARY_STOP_M:
                yield path, (f"temporary stop {slug!r} is within {TEMPORARY_STOP_M} m of an existing bus stop. "
                             f"Name that stop with stop instead")


@rule("D15")
def d15_temporary_stops_in_the_alert(ctx):
    alerts = {a.get("attach"): a for a in ctx.w.records("alerts") if a.get("attach")}
    for path, r in ctx.w.record_files("detours"):
        a = alerts.get(r.get("id"))
        if a is None:
            continue                                          # D8
        text = a.get("description") if isinstance(a.get("description"), str) else ""
        for x in r.get("replacements") or ():
            if isinstance(x, dict) and isinstance(x.get("name"), str) and "temporary" in x and x["name"] not in text:
                yield path, (f"its alert {a.get('id')!r} does not name the temporary stop {x['name']!r} "
                             f"in its description")


@rule("D16")
def d16_detour_path_on_streets(ctx):
    for path, r in ctx.w.record_files("detours"):
        pts = _detour_path(r)
        if pts is None or any(a == b for a, b in zip(pts, pts[1:])):
            continue                                          # D10
        for k, ok in enumerate(ctx.road_under(pts)):
            if not ok:
                yield path, (f"path: the edge from {list(pts[k])} to {list(pts[k + 1])} is not within {ALONG_ROAD_M} m "
                             f"of one road along its whole length")


@rule("D17")
def d17_traffic_records(ctx):
    for sheet, low, high in (("slowdowns", "low_kmh", "high_kmh"), ("waits", "low_s", "high_s")):
        for path, r in ctx.w.record_files(sheet):
            given = _places_given(sheet, r)
            if len(given) != 1:
                yield path, (f"has {' and '.join(given) if given else 'no place field'}: exactly one of "
                             f"{', '.join(TRAFFIC_PLACES[sheet])}")
            lo, hi = r.get(low), r.get(high)
            if isinstance(lo, int) and isinstance(hi, int) and lo > hi:
                yield path, f"{low} {lo} is more than {high} {hi}"


@rule("D18")
def d18_traffic_records_used(ctx):
    if ctx.places is None:
        return
    pl = ctx.places
    for sheet, used, what in (("slowdowns", pl.used_segments, "segment a bus route or detour runs on"),
                              ("waits", pl.used_intersections, "intersection a bus route or detour crosses mid-trip")):
        for path, r in ctx.w.record_files(sheet):
            given = _places_given(sheet, r)
            if len(given) != 1 or not isinstance(r[given[0]], list):
                continue                                                   # D17, R3
            field, names = given[0], r[given[0]]
            if any(v not in pool for v in names
                   for pool in [{"segments": pl.st.segments, "intersections": pl.st.intersections,
                                 "streets": pl.st.roads, "areas": pl.districts}[field]]):
                continue                                                   # T6
            if not _matched(ctx, sheet, field, names) & used:
                yield path, f"its {field} match no {what}, so it would do nothing"


# ---------------------------------------------------------------- Counts


def summary(w):
    """Counts that describe the world. Never a failure (specs/world/validation.md#not-rules)."""
    ctx = Context(w)
    st = list(ctx.stations.values())
    km = {}
    for f in ctx.alignments:
        kind, _, ident = f["id"].partition("/")
        mode = (ctx.lines.get(ident) or {}).get("mode") if kind == "line" else "bus"
        g = ctx.geom(f)
        if mode and g is not None:
            km[mode] = km.get(mode, 0) + g.length / 1000
    records = sum(len(w.records(s)) for s in SHEETS)
    parts = [f"{len(ctx.map)} map features", f"{len(ctx.alignments)} alignments", f"{records} records",
             f"{sum(r.get('mode') == 'subway' for r in st)} subway and {sum(r.get('mode') == 'rail' for r in st)} "
             f"rail stations", f"{len(ctx.stops)} bus stops", f"{len(ctx.lines)} lines", f"{len(ctx.routes)} routes"]
    route_km = ", ".join(f"{m} {km[m]:.1f}" for m in MODES if m in km)
    return "; ".join(parts) + f"; route km {route_km}, all {sum(km.values()):.1f}"
