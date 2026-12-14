#!/usr/bin/env python3
"""Write SimTA's depots into the base map: the bus garages and the rail yard, with their buildings,
parking, gates and tracks.

    python tools/world/depots.py          # rewrites world/map.geojson in canonical form
    python tools/world/depots.py --check  # exits 1 if the committed features differ

The depots are the places vehicles start and end their day (specs/behaviors/non-revenue.md#depots):

- Waypoint Garage, the main bus garage, stands on open land in Eastport on the north side of
  Equator Street East, about 200 m east of Radius Road and the Easting Station bus stop where routes
  1, 4 and 5 start. A maintenance building and a wash and a fuel canopy stand along its back. In front
  of them a parking apron holds four rows of bus bays. Two gates open onto Equator Street East.
- Epsilon Outstation is a small shed and yard for route 8 on Epsilon Isle, whose road does not reach
  the main island. It stands inside the loop of Epsilon Loop Road, about 330 m west of Epsilon
  Landing, with one gate onto the road.
- Bearing Yard, the rail yard, lies beside the Headway Line (R1) between the downtown grid and
  Farebox Lane, about 1 km from Origin Terminal, where both rail lines start. A lead leaves the line
  and fans out into six storage tracks. Two more tracks run into a maintenance shop at the far end.
- Antipode Yard, the subway yard, lies at grade on open land in Eastport on the north side of Equator
  Street East, east of Waypoint Garage. Its lead carries the Cerulean Line's tunnel on from Easting, the
  line's eastern end, under Equator Street East, and rises to a portal at the yard's west fence. From the
  portal a ladder fans out into fourteen storage tracks, each long enough for two trains, and two tracks
  run into a maintenance shop along the yard's back.

Each depot is drawn in its own frame: an origin and two axes, along and across, in units of 0.00001
degree (about 1.1 m). Waypoint Garage's frame is square to the compass, so its coordinates are exact
at 5 decimals. The other two lie along a road or a line and are rounded to the nearest unit. Antipode Yard's frame is square
to the compass too.
"""
import argparse
import math
import sys
from pathlib import Path

from null_island import geojson, world

ROOT = Path(__file__).resolve().parents[2]

# Rename a depot here, then run this script. Ids do not change.
NAMES = {
    "waypoint-garage": "Waypoint Garage",
    "epsilon-outstation": "Epsilon Outstation",
    "bearing-yard": "Bearing Yard",
    "antipode-yard": "Antipode Yard",
}

MAINTENANCE = "#9aa6ad"   # the garages' maintenance buildings: a light steel grey
WASH = "#7f9db0"          # the bus wash: a muted blue
CANOPY = "#d8d4c8"        # the fuel canopy: off-white
SHOP = "#a39282"          # the rail shop: a brick-brown

BAY = (4, 13)             # a bus bay, across and along: about 4.5 m by 14.5 m


class Frame:
    """Points in a depot's own frame: u along, v across, in units, to degrees on the map."""

    def __init__(self, origin, along, left=True):
        self.origin = origin
        n = math.hypot(*along)
        self.u = (along[0] / n, along[1] / n)
        # Across is the along axis turned a quarter to the left, or to the right.
        self.v = (-self.u[1], self.u[0]) if left else (self.u[1], -self.u[0])

    def at(self, u, v):
        x = self.origin[0] + u * self.u[0] + v * self.v[0]
        y = self.origin[1] + u * self.u[1] + v * self.v[1]
        return [round(round(x) / 100000, 5), round(round(y) / 100000, 5)]

    def rect(self, u0, v0, u1, v1):
        return ring([self.at(u0, v0), self.at(u1, v0), self.at(u1, v1), self.at(u0, v1)])

    def line(self, *points):
        return [self.at(u, v) for u, v in points]


def ring(points):
    """A closed counterclockwise ring."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    if area < 0:
        points = list(reversed(points))
    return points + [points[0]]


def feature(ident, props, gtype, coordinates):
    return {"type": "Feature", "id": ident, "properties": {"id": ident, **props},
            "geometry": {"type": gtype, "coordinates": coordinates}}


def polygon(ident, props, r):
    return feature(ident, props, "Polygon", [r])


def bays(slug, name, f, u0, v0, per_row, rows, start=1):
    """Rows of bus bays, each row per_row bays wide; rows given as their v range."""
    out, n = [], start
    for v_lo, v_hi in rows:
        for k in range(per_row):
            u = u0 + k * BAY[0]
            out.append(polygon(f"parking-space/{slug}-{n:03d}",
                               {"name": f"{name} bay {n}", "amenity": "parking_space", "access": "private"},
                               f.rect(u, v_lo, u + BAY[0], v_hi)))
            n += 1
    return out


def bus_garage(slug, f, site, capacity, apron, bay_rows, bay_u0, per_row, buildings, gates):
    """A bus garage: the site, its apron and bays, its buildings and its gates."""
    name = NAMES[slug]
    out = [polygon(f"depot/{slug}", {"name": name, "landuse": "industrial", "industrial": "depot",
                                     "depot": "bus", "capacity": capacity}, f.rect(*site))]
    spaces = bays(slug, name, f, bay_u0, 0, per_row, bay_rows)
    # The apron is a parking area like a lot (specs/world/base-map.md#parking): its capacity is its bays,
    # and its depot's gates serve it in place of an entrance.
    out.append(polygon(f"parking/{slug}-apron", {"name": f"{name} apron", "amenity": "parking",
                                                 "parking": "surface", "access": "private",
                                                 "capacity": len(spaces)}, f.rect(*apron)))
    out += spaces
    for part, label, rect, props in buildings:
        out.append(polygon(f"building/{slug}-{part}", {"name": f"{name} {label}", **props}, f.rect(*rect)))
    for part, (u, v) in gates.items():
        out.append(feature(f"gate/{slug}-{part}", {"name": f"{name} {part} gate", "barrier": "gate",
                                                   "access": "private"}, "Point", f.at(u, v)))
    return out


def waypoint_garage():
    """Waypoint Garage: 200 m along Equator Street East by 150 m deep, 92 bays."""
    f = Frame((2360, 12), (1, 0))   # its south edge 13 m north of Equator Street East's centre line
    return bus_garage(
        "waypoint-garage", f, site=(0, 0, 180, 135), capacity=92, apron=(10, 12, 170, 82),
        bay_rows=[(16, 29), (29, 42), (52, 65), (65, 78)], bay_u0=44, per_row=23,
        buildings=[
            ("maintenance", "maintenance building", (10, 92, 100, 128),
             {"building": "industrial", "height": 12, "building:colour": MAINTENANCE}),
            ("wash", "bus wash", (110, 100, 148, 120),
             {"building": "industrial", "height": 8, "building:colour": WASH, "amenity": "car_wash",
              "access": "no", "bus": "designated"}),
            ("fuel", "fuel canopy", (153, 98, 172, 122),
             {"building": "roof", "height": 6, "building:colour": CANOPY, "amenity": "fuel", "access": "private"}),
        ],
        gates={"west": (30, 0), "east": (150, 0)})


def epsilon_outstation():
    """Epsilon Outstation: a shed and four bays inside the loop of Epsilon Loop Road."""
    # Along the road from Epsilon Landing westward, its north edge 13 m south of the road's centre line.
    start, end = (-3234, -3189), (-4412, -3328)
    along = (end[0] - start[0], end[1] - start[1])
    n = math.hypot(*along)
    origin = (start[0] + 300 * along[0] / n, start[1] + 300 * along[1] / n)
    # Westward along the road, across turns left: south, into the loop and away from the road.
    f = Frame(origin, along)
    return bus_garage(
        "epsilon-outstation", f, site=(0, 12, 70, 56), capacity=4, apron=(5, 16, 65, 36),
        bay_rows=[(20, 33)], bay_u0=10, per_row=4,
        buildings=[("shed", "shed", (8, 39, 40, 53),
                    {"building": "industrial", "height": 7, "building:colour": MAINTENANCE})],
        gates={"north": (52, 12)})


def bearing_yard():
    """Bearing Yard: a lead off the Headway Line, a ladder, six storage tracks and a two-track shop."""
    slug, name = "bearing-yard", NAMES["bearing-yard"]
    # The frame runs along the Headway Line's second leg, from where it crosses East 8th Avenue toward
    # Farebox Lane. Across points southeast, away from the line.
    a, b = (1213, 180), (1976, 791)
    t = (1437 - a[0]) / (b[0] - a[0])
    origin = (1437, a[1] + t * (b[1] - a[1]))
    f = Frame(origin, (b[0] - a[0], b[1] - a[1]), left=False)
    track = {"railway": "rail", "service": "yard"}
    out = [polygon(f"depot/{slug}", {"name": name, "landuse": "railway", "depot": "train", "capacity": 12},
                   f.rect(150, 15, 615, 72))]
    out.append(feature(f"track/{slug}-lead", {"name": f"{name} lead", **track, "joins": "line/rail-r1"},
                       "LineString", f.line((110, 0), (140, 4), (170, 13), (190, 25))))
    out.append(feature(f"track/{slug}-ladder", {"name": f"{name} ladder", **track}, "LineString",
                       f.line((190, 25), (290, 50), (330, 60))))
    for k in range(6):
        v = 25 + 5 * k
        out.append(feature(f"track/{slug}-{k + 1}", {"name": f"{name} track {k + 1}", **track}, "LineString",
                           f.line((190 + 20 * k, v), (600, v))))
    for k, v in enumerate((55, 60)):
        out.append(feature(f"track/{slug}-shop-{k + 1}", {"name": f"{name} shop track {k + 1}", **track},
                           "LineString", f.line((310 + 20 * k, v), (595, v))))
    out.append(polygon(f"building/{slug}-shop", {"name": f"{name} shop", "building": "yes", "railway": "workshop",
                                                  "height": 14, "building:colour": SHOP},
                       f.rect(470, 51, 590, 65)))
    return out


def antipode_yard():
    """Antipode Yard: a tunnel lead from Easting to a portal, a ladder, fourteen storage tracks and a two-track shop.

    The site is 440 by 110 units, about 490 m along Equator Street East by 122 m deep. Its front fence is 30 units,
    about 33 m, north of the street's centre line, so it keeps 20 m from the Equator Street East at Eastport stop
    (specs/world/validation.md#map, M15). A storage track holds two trains of up to 120 m: the shortest is about
    270 m. The lead is underground (tunnel=yes, layer=-1) from the end of the Cerulean Line at Easting to the
    portal, its last point, just inside the yard's west fence, where the ladder begins at the surface.
    """
    slug, name = "antipode-yard", NAMES["antipode-yard"]
    f = Frame((2580, 30), (1, 0))   # the south-west corner of the site; along is east, across is north
    track = {"railway": "subway", "service": "yard"}
    portal = (12, 8)
    slope = 2.5                     # the ladder: 2.5 units along for each unit across
    storage = [12 + 5 * k for k in range(14)]
    shop = [87, 92]
    out = [polygon(f"depot/{slug}", {"name": name, "landuse": "railway", "depot": "subway",
                                     "capacity": 2 * len(storage)}, f.rect(0, 0, 440, 110))]
    # Easting, the Cerulean Line's end, is at (2156, 0) on the map: 424 units west of the frame's origin and 30
    # south. The tunnel runs east under Equator Street East's centre line, then bears north-east to the portal.
    out.append(feature(f"track/{slug}-lead", {"name": f"{name} lead", **track, "joins": "line/subway-c",
                                              "tunnel": "yes", "layer": "-1"},
                       "LineString", f.line((-424, -30), (-110, -30), (-40, -24), (-5, -10), portal)))
    top = shop[-1]
    out.append(feature(f"track/{slug}-ladder", {"name": f"{name} ladder", **track}, "LineString",
                       f.line(portal, (portal[0] + (top - portal[1]) * slope, top))))
    for k, v in enumerate(storage):
        out.append(feature(f"track/{slug}-{k + 1}", {"name": f"{name} track {k + 1}", **track}, "LineString",
                           f.line((portal[0] + (v - portal[1]) * slope, v), (430, v))))
    for k, v in enumerate(shop):
        out.append(feature(f"track/{slug}-shop-{k + 1}", {"name": f"{name} shop track {k + 1}", **track},
                           "LineString", f.line((portal[0] + (v - portal[1]) * slope, v), (428, v))))
    out.append(polygon(f"building/{slug}-shop", {"name": f"{name} shop", "building": "yes", "railway": "workshop",
                                                  "height": 14, "building:colour": SHOP},
                       f.rect(300, 82, 434, 97)))
    return out


def features():
    return waypoint_garage() + epsilon_outstation() + bearing_yard() + antipode_yard()


SLUGS = tuple(NAMES)


def ours(f):
    slug = f["id"].partition("/")[2]
    return any(slug == s or slug.startswith(f"{s}-") for s in SLUGS)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with world/map.geojson, write nothing")
    args = parser.parse_args()
    w = world.load(str(ROOT))
    current = sorted((f for f in w.map if ours(f)), key=lambda f: f["id"])
    new = sorted(features(), key=lambda f: f["id"])
    if args.check:
        if geojson.dumps(current) != geojson.dumps(new):
            sys.exit("world/map.geojson does not hold what tools/world/depots.py writes")
        print(f"depots: {len(new)} features match")
        return
    geojson.write(str(ROOT / world.MAP), [f for f in w.map if not ours(f)] + new)
    print(f"depots: wrote {len(new)} features to {world.MAP}")


if __name__ == "__main__":
    main()
