"""Write the GTFS Schedule zip from the schedule model, byte for byte as specs/feeds/gtfs-schedule.md says.

    from null_island import gtfs, world
    data = gtfs.build(world.load())      # the zip as bytes
    files = gtfs.files(world.load())     # {name: text}, in the spec's file order

Nothing here reads the clock: the same world gives the same bytes on any machine and any day.
"""
import hashlib
import io
import os
import zipfile

from . import schedule
from .geojson import number

AGENCY_ID = "simta"
PROJECT_URL = "https://github.com/JarvusInnovations/null-island"
DEFLATE_LEVEL = 9
ZIP_TIME = (1980, 1, 1, 0, 0, 0)

# The files in the spec's order, each with its columns in order.
COLUMNS = {
    "agency.txt": ("agency_id", "agency_name", "agency_url", "agency_timezone", "agency_lang"),
    "stops.txt": ("stop_id", "stop_name", "stop_lat", "stop_lon", "location_type", "parent_station",
                  "platform_code"),
    "routes.txt": ("route_id", "agency_id", "route_short_name", "route_long_name", "route_type",
                   "route_color", "route_text_color"),
    "trips.txt": ("route_id", "service_id", "trip_id", "trip_headsign", "direction_id", "block_id",
                  "shape_id"),
    "stop_times.txt": ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence",
                       "shape_dist_traveled", "timepoint"),
    "calendar.txt": ("service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
                     "sunday", "start_date", "end_date"),
    "shapes.txt": ("shape_id", "shape_pt_lat", "shape_pt_lon", "shape_pt_sequence", "shape_dist_traveled"),
    "feed_info.txt": ("feed_publisher_name", "feed_publisher_url", "feed_lang", "feed_start_date",
                      "feed_end_date", "feed_version", "feed_contact_url"),
}
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def feed_version(root):
    """The first 12 hex digits of the SHA-256 of the world manifest (specs/feeds/gtfs-schedule.md#feed_infotxt).

    The same as `find world .gitsheets -type f | LC_ALL=C sort | xargs sha256sum | sha256sum`.
    """
    paths = []
    for top in ("world", ".gitsheets"):
        for dirpath, _, names in os.walk(os.path.join(root, top)):
            for n in names:
                paths.append(os.path.relpath(os.path.join(dirpath, n), root).replace(os.sep, "/"))
    paths.sort(key=lambda p: p.encode())
    manifest = io.BytesIO()
    for p in paths:
        with open(os.path.join(root, p), "rb") as fh:
            manifest.write(f"{hashlib.sha256(fh.read()).hexdigest()}  {p}\n".encode())
    return hashlib.sha256(manifest.getvalue()).hexdigest()[:12]


def metres(x):
    """Metres with one decimal."""
    return f"{x:.1f}"


def text_colour(colour):
    """000000 on a colour whose relative luminance is above 0.4, else FFFFFF."""
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(int(colour[i:i + 2], 16)) for i in (1, 3, 5))
    return "000000" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.4 else "FFFFFF"


def _field(v):
    s = str(v)
    if any(c in s for c in ',"\r\n'):
        s = '"' + s.replace('"', '""') + '"'
    return s


def csv(name, rows):
    """A file's text: header first, LF line endings, fields quoted only when they must be."""
    cols = COLUMNS[name]
    lines = [",".join(cols)]
    lines += [",".join(_field(r.get(c, "")) for c in cols) for r in rows]
    return "\n".join(lines) + "\n"


def tables(s, version):
    """Each file's rows, sorted by the file's primary key, from the schedule model."""
    agency = [{"agency_id": AGENCY_ID, "agency_name": "Sim Transit Authority", "agency_url": PROJECT_URL,
               "agency_timezone": "Etc/UTC", "agency_lang": "en"}]

    stops = []
    for r in s.stations:
        stops.append({"stop_id": f"station/{r['id']}", "stop_name": r["name"], "stop_lat": number(r["lat"]),
                      "stop_lon": number(r["lon"]), "location_type": 1})
    for st, line in s.platforms:
        stops.append({"stop_id": f"station/{st['id']}/{line['id']}", "stop_name": st["name"],
                      "stop_lat": number(st["lat"]), "stop_lon": number(st["lon"]), "location_type": 0,
                      "parent_station": f"station/{st['id']}", "platform_code": line["ref"]})
    for r in s.bus_stops:
        stops.append({"stop_id": f"stop/{r['id']}", "stop_name": r["name"], "stop_lat": number(r["lat"]),
                      "stop_lon": number(r["lon"]), "location_type": 0})
    stops.sort(key=lambda r: r["stop_id"].encode())

    routes = [{"route_id": r.route_id, "agency_id": AGENCY_ID, "route_short_name": r.record["ref"],
               "route_long_name": r.record["name"], "route_type": s.modes[r.mode]["route_type"],
               "route_color": r.record["colour"][1:].upper(), "route_text_color": text_colour(r.record["colour"])}
              for r in s.routes]

    trips, stop_times = [], []
    for t in s.trips:
        trips.append({"route_id": t.route_id, "service_id": t.service_id, "trip_id": t.trip_id,
                      "trip_headsign": t.pattern.headsign, "direction_id": t.direction_id,
                      "block_id": t.block_id, "shape_id": t.shape_id})
        for i, st in enumerate(t.stop_times, 1):
            stop_times.append({"trip_id": t.trip_id, "arrival_time": schedule.hms(st.arrival),
                               "departure_time": schedule.hms(st.departure), "stop_id": st.stop.stop_id,
                               "stop_sequence": i, "shape_dist_traveled": metres(st.dist), "timepoint": 1})

    calendar = []
    for r in s.services:
        row = {"service_id": r["id"], "start_date": r["start_date"].replace("-", ""),
               "end_date": r["end_date"].replace("-", "")}
        row.update({d: 1 if r[d] else 0 for d in DAYS})
        calendar.append(row)

    shapes = []
    patterns = sorted((p for r in s.routes for p in r.patterns), key=lambda p: p.shape_id.encode())
    for p in patterns:
        for i, ((lon, lat), d) in enumerate(zip(p.shape, p.shape_dist), 1):
            shapes.append({"shape_id": p.shape_id, "shape_pt_lat": number(lat), "shape_pt_lon": number(lon),
                           "shape_pt_sequence": i, "shape_dist_traveled": metres(d)})

    feed_info = [{"feed_publisher_name": "Jarvus Innovations", "feed_publisher_url": PROJECT_URL,
                  "feed_lang": "en",
                  "feed_start_date": min(r["start_date"] for r in s.services).replace("-", ""),
                  "feed_end_date": max(r["end_date"] for r in s.services).replace("-", ""),
                  "feed_version": version, "feed_contact_url": f"{PROJECT_URL}/issues"}]

    return {"agency.txt": agency, "stops.txt": stops, "routes.txt": routes, "trips.txt": trips,
            "stop_times.txt": stop_times, "calendar.txt": calendar, "shapes.txt": shapes,
            "feed_info.txt": feed_info}


def files(w):
    """{file name: text} for the world, in the spec's file order."""
    s = schedule.build(w)
    return {name: csv(name, rows) for name, rows in tables(s, feed_version(w.root)).items()}


def zip_bytes(texts):
    """The zip of the files: entries in order, fixed timestamp and attributes, deflate at a fixed level."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in texts.items():
            info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3                # Unix, whatever the build machine
            info.external_attr = 0o100644 << 16   # a regular file, rw-r--r--
            z.writestr(info, text.encode("utf-8"), compresslevel=DEFLATE_LEVEL)
    return buf.getvalue()


def build(w):
    """The GTFS Schedule zip of the world, as bytes."""
    return zip_bytes(files(w))
