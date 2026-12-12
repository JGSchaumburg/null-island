"""Render the seed world files to sketch-map.png and sketch-map-downtown.png (matplotlib + shapely only).

Sketch tooling: the map viewer in specs/screens/map-viewer.md replaces it.
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402
from shapely.geometry import shape  # noqa: E402
import shapely  # noqa: E402

KM = 111.32
WATER = "#bcd9ec"
LAND = "#f6f2e7"
LANDUSE = {"residential": "#f4eee0", "commercial": "#f3e0d6", "industrial": "#e7e3ee", "retail": "#f3e0d6"}
PARK = "#cfe6b8"
INK = "#2b2b2b"
WATER_INK = "#2f6f9f"


def km_geom(f):
    return shapely.transform(shape(f["geometry"]), lambda a: a * KM)


def load(paths, title, downtown_km):
    feats = []
    for path in paths:
        with open(path) as fh:
            feats += json.load(fh)["features"]
    for f in feats:
        f["_g"] = km_geom(f)
    return {"type": "FeatureCollection", "properties": {"title": title, "downtown_km": downtown_km},
            "features": feats}


def kind(f):
    return f["id"].split("/")[0]


def polys(g):
    return list(g.geoms) if g.geom_type == "MultiPolygon" else [g]


def fill(ax, g, **kw):
    for p in polys(g):
        x, y = p.exterior.xy
        ax.fill(x, y, **kw)


class Labeler:
    def __init__(self, fig, ax):
        self.fig, self.ax = fig, ax
        self.r = fig.canvas.get_renderer()
        self.boxes = []
        self.axbox = ax.get_window_extent(self.r)

    def block_point(self, x, y, px=7):
        X, Y = self.ax.transData.transform((x, y))
        from matplotlib.transforms import Bbox
        self.boxes.append(Bbox([[X - px, Y - px], [X + px, Y + px]]))

    def place(self, text, x, y, cands, required=True, **kw):
        best = None
        for (dx, dy, ha, va) in cands:
            t = self.ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, **kw)
            bb = t.get_window_extent(self.r).expanded(1.04, 1.12)
            inside = (bb.x0 >= self.axbox.x0 and bb.x1 <= self.axbox.x1 and bb.y0 >= self.axbox.y0
                      and bb.y1 <= self.axbox.y1)
            ov = sum(max(0, min(bb.x1, b.x1) - max(bb.x0, b.x0)) * max(0, min(bb.y1, b.y1) - max(bb.y0, b.y0))
                     for b in self.boxes)
            score = ov + (0 if inside else 1e6)
            if score == 0:
                self.boxes.append(bb)
                if best:
                    best[1].remove()
                return t
            if best is None or score < best[0]:
                if best:
                    best[1].remove()
                best = (score, t, bb)
            else:
                t.remove()
        if required or best[0] < 30:
            self.boxes.append(best[2])
            return best[1]
        best[1].remove()
        return None


def ring_cands(d):
    return [(d, 0, "left", "center"), (-d, 0, "right", "center"), (0, d, "center", "bottom"),
            (0, -d, "center", "top"), (d * .8, d * .8, "left", "bottom"), (-d * .8, d * .8, "right", "bottom"),
            (d * .8, -d * .8, "left", "top"), (-d * .8, -d * .8, "right", "top"),
            (2 * d, 0, "left", "center"), (-2 * d, 0, "right", "center"), (0, 2 * d, "center", "bottom"),
            (0, -2 * d, "center", "top")]


def centre_cands():
    c = [(0, 0, "center", "center")]
    for dx, dy in [(0, 14), (0, -14), (20, 0), (-20, 0), (0, 28), (0, -28), (30, 18), (-30, -18), (30, -18),
                   (-30, 18), (0, 42), (0, -42)]:
        c.append((dx, dy, "center", "center"))
    return c


def draw(fc, out_png, extent, width_in, downtown=False):
    feats = fc["features"]
    by = {}
    for f in feats:
        by.setdefault(kind(f), []).append(f)
    x0, x1, y0, y1 = extent
    aspect = (y1 - y0) / (x1 - x0)
    legend_w = 4.2
    map_w = width_in - legend_w - 0.3
    map_h = map_w * aspect
    n_items = sum(1 for f in by.get("line", [])) + 11
    fig_h = max(map_h + 1.3, 0.3 * n_items + 2.4)
    fig = plt.figure(figsize=(width_in, fig_h), dpi=100)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0.15 / width_in, (fig_h - 1.1 - map_h) / fig_h, map_w / width_in, map_h / fig_h])
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_facecolor(WATER)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_edgecolor("#8aa4b5")
    S = 1.6 if downtown else 1.0

    for f in by.get("island", []):
        fill(ax, f["_g"], facecolor=LAND, edgecolor="#7fa3ba", linewidth=1.0, zorder=1)
    for f in by.get("district", []):
        fill(ax, f["_g"], facecolor=LANDUSE.get(f["properties"]["landuse"], LAND), edgecolor="#cbbfa8",
             linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
    for f in by.get("park", []):
        fill(ax, f["_g"], facecolor=PARK, edgecolor="#9cc58a", linewidth=0.8, zorder=3)
    for f in by.get("water", []):
        if f["properties"]["water"] == "lake":
            fill(ax, f["_g"], facecolor=WATER, edgecolor="#7fa3ba", linewidth=0.8, zorder=3)
    for f in by.get("road", []):
        g = f["_g"]
        hw = f["properties"]["highway"]
        if hw == "residential":
            ax.plot(*g.xy, color="#ddd3c0", linewidth=0.8 * S, zorder=4, solid_capstyle="butt")
        else:
            w = (3.6 if hw == "primary" else 3.0) * S
            ax.plot(*g.xy, color="#c2b69e", linewidth=w, zorder=4.1, solid_capstyle="round")
            ax.plot(*g.xy, color="#ffffff", linewidth=w - 1.4, zorder=4.2, solid_capstyle="round")
    buses = [f for f in by.get("line", []) if f["properties"]["mode"] == "bus"]
    # routes sharing a road edge are drawn side by side, offset only along the shared edge
    edge_routes = {}
    for i, f in enumerate(buses):
        cs = [tuple(round(v, 3) for v in c) for c in f["_g"].coords]
        for a, b in zip(cs, cs[1:]):
            lst = edge_routes.setdefault(tuple(sorted((a, b))), [])
            if i not in lst:
                lst.append(i)
    d = 0.016 if downtown else 0.03
    for i, f in enumerate(buses):
        cs = [tuple(round(v, 3) for v in c) for c in f["_g"].coords]
        for a, b in zip(cs, cs[1:]):
            key = tuple(sorted((a, b)))
            lst = edge_routes[key]
            off = (lst.index(i) - (len(lst) - 1) / 2) * d
            (ax_, ay_), (bx_, by_) = key
            ln = ((bx_ - ax_) ** 2 + (by_ - ay_) ** 2) ** 0.5 or 1
            nx, ny = -(by_ - ay_) / ln * off, (bx_ - ax_) / ln * off
            ax.plot([a[0] + nx, b[0] + nx], [a[1] + ny, b[1] + ny], color=f["properties"]["colour"],
                    linewidth=1.6 * S, zorder=5, solid_capstyle="round")
    for f in by.get("bridge", []):
        ax.plot(*f["_g"].xy, color="#8c8c8c", linewidth=9 * S, zorder=5.5, solid_capstyle="butt")
        ax.plot(*f["_g"].xy, color="#f0f0f0", linewidth=7 * S, zorder=5.6, solid_capstyle="butt")
    rails = [f for f in by.get("line", []) if f["properties"]["mode"] == "rail"]
    for f in rails:
        g = f["_g"]
        ax.plot(*g.xy, color=INK, linewidth=4.2 * S, zorder=6, solid_capstyle="round")
        ax.plot(*g.xy, color="white", linewidth=1.8 * S, zorder=6.1, dashes=(4, 4))
    subs = [f for f in by.get("line", []) if f["properties"]["mode"] == "subway"]
    for f in subs:
        ax.plot(*f["_g"].xy, color=f["properties"]["colour"], linewidth=6 * S, zorder=7, solid_capstyle="round",
                solid_joinstyle="round")

    stops = by.get("stop", [])
    ax.scatter([f["_g"].x for f in stops], [f["_g"].y for f in stops], s=10 * S, color="#3a3a3a",
               edgecolors="white", linewidths=0.5, zorder=8)
    st = by.get("station", [])
    for f in st:
        p = f["_g"]
        if f["properties"]["mode"] == "subway":
            ax.scatter([p.x], [p.y], s=75 * S, color="white", edgecolors=INK, linewidths=1.8, zorder=9)
        else:
            ax.scatter([p.x], [p.y], s=70 * S, marker="s", color="white", edgecolors=INK, linewidths=2.0,
                       zorder=9)
    ax.scatter([0], [0], s=420 * S, marker="*", color="#f5c518", edgecolors=INK, linewidths=1.2, zorder=10)

    lab = Labeler(fig, ax)
    for f in st:
        lab.block_point(f["_g"].x, f["_g"].y, 8 * S)
    lab.block_point(0, 0, 13 * S)
    # place the scale bar and north arrow first so labels steer round them
    w = x1 - x0
    L = next(v for v in [0.5, 1, 2, 5, 10] if v >= w / 7)
    sx, sy = x0 + 0.03 * w, y0 + 0.035 * (y1 - y0)
    bh = 0.012 * (y1 - y0)
    steps = int(L / (0.5 if L <= 2 else 1))
    sw = L / steps
    for k in range(steps):
        ax.add_patch(Rectangle((sx + k * sw, sy), sw, bh, facecolor=INK if k % 2 == 0 else "white", edgecolor=INK,
                               linewidth=1, zorder=20))
    ax.text(sx, sy + bh * 1.6, "0", ha="center", va="bottom", fontsize=11, zorder=20)
    ax.text(sx + L, sy + bh * 1.6, f"{L:g} km", ha="center", va="bottom", fontsize=11, zorder=20)
    ax.add_patch(Rectangle((sx - 0.01 * w, sy - bh), L + 0.06 * w, bh * 5, facecolor="white", alpha=0.75,
                           edgecolor="none", zorder=19))
    sb = ax.transData.transform([(sx - 0.01 * w, sy - bh), (sx + L + 0.05 * w, sy + bh * 4)])
    from matplotlib.transforms import Bbox
    lab.boxes.append(Bbox(sb))
    ax.annotate("", xy=(0.965, 0.965), xytext=(0.965, 0.885), xycoords="axes fraction",
                arrowprops=dict(arrowstyle="-|>,head_width=0.6,head_length=1.0", lw=2.5, color=INK), zorder=20)
    ax.text(0.965, 0.865, "N", transform=ax.transAxes, ha="center", va="top", fontsize=16, fontweight="bold",
            zorder=20)
    nb = ax.transAxes.transform([(0.94, 0.84), (0.99, 0.99)])
    lab.boxes.append(Bbox(nb))

    fs = 12.5 if downtown else 10.5
    halo = dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.8)
    ch = lab.place("City Hall", 0, 0, ring_cands(13 * S), fontsize=fs + 1.5, fontweight="bold", zorder=12,
                   bbox=halo)
    # stations: subway first, merging same-named pairs (rail terminal beside subway station)
    seen = set()
    order = sorted(st, key=lambda f: (f["properties"]["mode"] != "subway", abs(f["_g"].x) + abs(f["_g"].y)))
    for f in order:
        nm = f["properties"]["name"]
        p = f["_g"]
        if not (x0 < p.x < x1 and y0 < p.y < y1):
            continue
        txt = nm
        if nm in seen:
            if not (downtown and f["properties"]["mode"] == "rail"):
                continue
            txt = nm + " (rail)"
        seen.add(nm)
        if nm == "City Hall":
            continue
        weight = "bold" if f["properties"]["mode"] == "rail" else "normal"
        lab.place(txt, p.x, p.y, ring_cands(9 * S), fontsize=fs, fontweight=weight, zorder=12, bbox=halo)
    # districts
    for f in by.get("district", []):
        lp = f["properties"]["label_point"]
        x, y = lp[0] * KM, lp[1] * KM
        if not (x0 < x < x1 and y0 < y < y1):
            continue
        lab.place(f["properties"]["name"].upper(), x, y, centre_cands(), required=False,
                  fontsize=(13 if downtown else 11.5), color="#8a7a60", fontweight="bold", zorder=11,
                  fontfamily="DejaVu Sans")
    for f in by.get("park", []):
        c = f["_g"].representative_point()
        if x0 < c.x < x1 and y0 < c.y < y1:
            lab.place(f["properties"]["name"], c.x, c.y, centre_cands(), required=False, fontsize=fs - 1,
                      color="#3f7a2a", style="italic", zorder=11)
    for f in by.get("water", []):
        lp = f["properties"].get("label_point")
        c = (lp[0] * KM, lp[1] * KM) if lp else (f["_g"].representative_point().x, f["_g"].representative_point().y)
        if x0 < c[0] < x1 and y0 < c[1] < y1:
            lab.place(f["properties"]["name"], c[0], c[1], centre_cands(), required=False,
                      fontsize=fs + (2 if f["properties"]["water"] != "lake" else 0), color=WATER_INK,
                      style="italic", zorder=11)
    for f in by.get("place", []):
        c = f["_g"]
        if x0 < c.x < x1 and y0 < c.y < y1:
            lab.place(f["properties"]["name"], c.x, c.y, centre_cands(), required=False, fontsize=17,
                      color=WATER_INK, style="italic", zorder=11)
    if not downtown:
        for f in by.get("island", []):
            g = f["_g"]
            b = g.bounds
            top = max(g.exterior.coords, key=lambda c: c[1])
            lab.place(f["properties"]["name"], top[0], top[1], [(0, 10, "center", "bottom"), (0, 30, "center", "bottom"),
                                                                 (60, 10, "left", "bottom"), (-60, 10, "right", "bottom")],
                      required=False, fontsize=18, fontweight="bold", color="#4f6b7d", style="italic", zorder=11)

    # title
    fig.text(0.15 / width_in, 1 - 0.25 / fig_h, fc["properties"]["title"] + (": downtown" if downtown else ""),
             fontsize=24, fontweight="bold", va="top")
    fig.text(0.15 / width_in, 1 - 0.75 / fig_h,
             "SimTA sketch map. Fictional; City Hall at 0, 0 (WGS84). Not for navigation.",
             fontsize=13, color="#555", va="top")

    # legend panel
    lax = fig.add_axes([(width_in - legend_w) / width_in, 0.25 / fig_h, (legend_w - 0.15) / width_in,
                        (fig_h - 1.35) / fig_h])
    lax.axis("off")
    h = []
    for f in subs:
        h.append(Line2D([], [], color=f["properties"]["colour"], lw=6,
                        label=f"{f['properties']['ref']}  {f['properties']['name']} (subway)"))
    for f in rails:
        h.append(Line2D([], [], color=INK, lw=4, label=f"{f['properties']['ref']}  {f['properties']['name']} (rail)"))
    for f in buses:
        h.append(Line2D([], [], color=f["properties"]["colour"], lw=2,
                        label=f"Bus {f['properties']['ref']}  {f['properties']['name']}"))
    h += [Line2D([], [], marker="o", ls="", markerfacecolor="white", markeredgecolor=INK, markersize=9,
                 markeredgewidth=1.8, label="Subway station"),
          Line2D([], [], marker="s", ls="", markerfacecolor="white", markeredgecolor=INK, markersize=8,
                 markeredgewidth=2, label="Rail station (bold label)"),
          Line2D([], [], marker="o", ls="", color="#3a3a3a", markersize=4, label="Bus stop"),
          Line2D([], [], marker="*", ls="", markerfacecolor="#f5c518", markeredgecolor=INK, markersize=16,
                 label="City Hall (0, 0)"),
          Line2D([], [], color="#c2b69e", lw=4, label="Main road"),
          Patch(facecolor="#f0f0f0", edgecolor="#8c8c8c", label="Rail bridge"),
          Patch(facecolor=PARK, edgecolor="#9cc58a", label="Park"),
          Patch(facecolor=WATER, edgecolor="#7fa3ba", label="Water"),
          Patch(facecolor=LANDUSE["commercial"], edgecolor="#cbbfa8", label="Downtown district"),
          Patch(facecolor=LANDUSE["residential"], edgecolor="#cbbfa8", label="Residential district"),
          Patch(facecolor=LANDUSE["industrial"], edgecolor="#cbbfa8", label="Industrial district")]
    leg = lax.legend(handles=h, loc="upper left", fontsize=11.5, frameon=False, handlelength=2.6,
                     labelspacing=0.75, borderaxespad=0)
    nst = {"subway": 0, "rail": 0}
    for f in st:
        nst[f["properties"]["mode"]] += 1
    lax.text(0, 0.0, f"{nst['subway']} subway stations\n{nst['rail']} rail stations\n"
                     f"{len(stops)} bus stops on {len(buses)} routes",
             fontsize=12, va="bottom", transform=lax.transAxes, color="#333")
    fig.savefig(out_png, dpi=100, facecolor="white")
    plt.close(fig)


def render_option(paths, out_dir, title, downtown_km):
    fc = load(paths, title, downtown_km)
    xs, ys = [], []
    for f in fc["features"]:
        if kind(f) == "island":
            b = f["_g"].bounds
            xs += [b[0], b[2]]
            ys += [b[1], b[3]]
    m = 0.9
    ext = (min(xs) - m, max(xs) + m, min(ys) - m, max(ys) + m)
    draw(fc, os.path.join(out_dir, "sketch-map.png"), ext, 20.0)
    d = fc["properties"]["downtown_km"]
    draw(fc, os.path.join(out_dir, "sketch-map-downtown.png"), tuple(d), 18.0, downtown=True)
