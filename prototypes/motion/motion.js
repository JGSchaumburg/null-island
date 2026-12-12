// Null Island motion prototype. Throwaway evidence for plans/motion-prototype.md, not product.
//
// A simulated feed gives every vehicle's position once per update step. The page draws each
// vehicle one update behind: between the two latest updates it moves the vehicle along its shape
// from the earlier position to the later one at constant speed (specs/screens/map-viewer.md).
// Three vehicle layers draw the same state, and a scripted camera run measures each of them.
'use strict';

// ---------------------------------------------------------------------------------------------
// Settings

const QS = new URLSearchParams(location.search);
const CFG = {
  approach: QS.get('approach') || 'deck-icons',
  n: Number(QS.get('n') || 200),
  u: Number(QS.get('u') || 5),          // real seconds between feed updates
  speed: Number(QS.get('speed') || 1),  // simulated seconds per real second
  seed: Number(QS.get('seed') || 1),
  bench: QS.get('bench'),               // 'quick' or 'full' runs the benchmark on load
  look: QS.get('look') || 'target',     // 'target': antialiased, placeholder buildings; 'plain': neither
};

const APPROACHES = ['deck-icons', 'deck-trips', 'maplibre-symbols'];
const PRESETS = {
  // The one-button run: under two minutes on a device.
  quick: { approaches: APPROACHES, ns: [100, 300, 500], warmupMs: 1500, measureMs: 9000 },
  // The headless run behind the committed table.
  full: { approaches: APPROACHES, ns: [50, 100, 200, 300, 500, 1000, 2000], warmupMs: 3000, measureMs: 60000 },
};
for (const name of ['quick', 'full']) {
  if (QS.get('ns')) PRESETS[name].ns = QS.get('ns').split(',').map(Number);
  if (QS.get('approaches')) PRESETS[name].approaches = QS.get('approaches').split(',');
  if (QS.get('measure')) PRESETS[name].measureMs = Number(QS.get('measure')) * 1000;
}

const M_PER_DEG = 111320;  // the distance rule, specs/world/format.md
const PITCH = 50;          // the default pitch in specs/screens/map-viewer.md
const SIZE_M = { bus: 28, subway: 45, rail: 60 };   // vehicle length, for the GPU layer's tail
const SIZE_PX = { bus: 12, subway: 15, rail: 18 };  // marker size in CSS pixels, the same in every layer

// ---------------------------------------------------------------------------------------------
// Deterministic random numbers

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ---------------------------------------------------------------------------------------------
// Shapes: polylines in planar metres, with distance along them

function makeShape(coords) {
  const n = coords.length;
  const xs = new Float64Array(n), ys = new Float64Array(n), cum = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    xs[i] = coords[i][0] * M_PER_DEG;
    ys[i] = coords[i][1] * M_PER_DEG;
    if (i > 0) cum[i] = cum[i - 1] + Math.hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1]);
  }
  return { xs, ys, cum, length: cum[n - 1], n };
}

// Segment index containing distance s, searching forward from a hint.
function segmentAt(shape, s, hint) {
  let i = Math.max(0, Math.min(hint | 0, shape.n - 2));
  if (shape.cum[i] > s) i = 0;
  while (i < shape.n - 2 && shape.cum[i + 1] < s) i++;
  return i;
}

// Point (lon, lat) and bearing (degrees clockwise from north) at distance s. Writes into out.
function pointAt(shape, s, hint, out) {
  const i = segmentAt(shape, s, hint);
  const seg = shape.cum[i + 1] - shape.cum[i];
  const f = seg > 0 ? Math.min(1, Math.max(0, (s - shape.cum[i]) / seg)) : 0;
  const dx = shape.xs[i + 1] - shape.xs[i], dy = shape.ys[i + 1] - shape.ys[i];
  out.lon = (shape.xs[i] + dx * f) / M_PER_DEG;
  out.lat = (shape.ys[i] + dy * f) / M_PER_DEG;
  out.bearing = (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360;
  out.seg = i;
  return out;
}

// Project a reported point onto the shape, searching forward from distance `from`, so a loop or
// a doubled-back shape does not make the vehicle jump (specs/screens/map-viewer.md, Vehicles).
// Takes the first forward segment within 1 m of the point, else the closest forward segment.
function projectForward(shape, lon, lat, from) {
  const px = lon * M_PER_DEG, py = lat * M_PER_DEG;
  let best = null, bestD = Infinity;
  for (let i = segmentAt(shape, from, 0); i < shape.n - 1; i++) {
    const ax = shape.xs[i], ay = shape.ys[i];
    const dx = shape.xs[i + 1] - ax, dy = shape.ys[i + 1] - ay;
    const len2 = dx * dx + dy * dy;
    let t = len2 > 0 ? ((px - ax) * dx + (py - ay) * dy) / len2 : 0;
    const segLen = Math.sqrt(len2);
    const tMin = segLen > 0 ? Math.max(0, (from - shape.cum[i]) / segLen) : 0;
    t = Math.min(1, Math.max(tMin, t));
    const d = Math.hypot(ax + dx * t - px, ay + dy * t - py);
    const s = shape.cum[i] + segLen * t;
    if (d < 1) return s;
    if (d < bestD) { bestD = d; best = s; }
  }
  return best === null ? from : best;
}

// Distance in metres from a point to the nearest part of a shape.
function distanceToShape(shape, lon, lat) {
  const px = lon * M_PER_DEG, py = lat * M_PER_DEG;
  let best = Infinity;
  for (let i = 0; i < shape.n - 1; i++) {
    const ax = shape.xs[i], ay = shape.ys[i];
    const dx = shape.xs[i + 1] - ax, dy = shape.ys[i + 1] - ay;
    const len2 = dx * dx + dy * dy;
    const t = len2 > 0 ? Math.min(1, Math.max(0, ((px - ax) * dx + (py - ay) * dy) / len2)) : 0;
    best = Math.min(best, Math.hypot(ax + dx * t - px, ay + dy * t - py));
  }
  return best;
}

// ---------------------------------------------------------------------------------------------
// The simulated network: each line or route runs a fixed cycle of trips, built the way
// specs/world/service.md builds stop times (constant speed between stops, dwell at intermediate
// stops, layover at terminals). Direction 1 runs the alignment in reverse.

function buildNetwork(alignments, network) {
  const coordsById = new Map(alignments.features.map((f) => [f.id, f.geometry.coordinates]));
  const lines = [];
  for (const rec of network.lines) {
    const coords = coordsById.get(rec.id);
    if (!coords) continue;
    const mode = network.modes[rec.mode];
    const v = mode.speed_kmh / 3.6;
    const shape0 = makeShape(coords);
    const shape1 = makeShape(coords.slice().reverse());
    const loop = rec.stops.length > 1 && rec.stops[0][0] === rec.stops[rec.stops.length - 1][0]
      && rec.stops[0][1] === rec.stops[rec.stops.length - 1][1];
    let from = 0;
    const stopS0 = rec.stops.map((p, k) => {
      const s = (k === rec.stops.length - 1 && loop) ? shape0.length : projectForward(shape0, p[0], p[1], from);
      from = s;
      return s;
    });
    const trip = (shape, stopS) => {
      const keys = [[0, stopS[0]]];  // [time, distance] keyframes
      let t = 0;
      for (let k = 1; k < stopS.length; k++) {
        t += Math.round((stopS[k] - stopS[k - 1]) / v);
        keys.push([t, stopS[k]]);
        if (k < stopS.length - 1) { t += mode.dwell_s; keys.push([t, stopS[k]]); }
      }
      return { shape, keys, duration: t };
    };
    const trips = [trip(shape0, stopS0)];
    if (!loop) trips.push(trip(shape1, stopS0.map((s) => shape0.length - s).reverse()));
    const cycle = trips.reduce((sum, tr) => sum + tr.duration + mode.layover_s, 0);
    const rgb = [1, 3, 5].map((i) => parseInt(rec.colour.slice(i, i + 2), 16));
    lines.push({ id: rec.id, mode: rec.mode, colour: rec.colour, rgb, loop, trips, cycle, layover: mode.layover_s });
  }
  return lines;
}

// Spread n vehicles over the lines in proportion to cycle length, so every line gets a similar
// headway, each at an evenly spaced phase with a seeded jitter.
function makeVehicles(lines, n, seed) {
  const rand = mulberry32(seed);
  const total = lines.reduce((s, l) => s + l.cycle, 0);
  const shares = lines.map((l) => (n * l.cycle) / total);
  const counts = shares.map(Math.floor);
  let left = n - counts.reduce((a, b) => a + b, 0);
  shares.map((s, i) => [s - Math.floor(s), i]).sort((a, b) => b[0] - a[0] || a[1] - b[1])
    .slice(0, left).forEach(([, i]) => counts[i]++);
  const vehicles = [];
  lines.forEach((line, li) => {
    for (let k = 0; k < counts[li]; k++) {
      const offset = ((k + rand() * 0.6) / counts[li]) * line.cycle;
      vehicles.push({ id: `${line.id}/${k + 1}`, line, offset });
    }
  });
  return vehicles;
}

// The simulated feed at simulated time t: what a VehiclePositions response would say.
function feedAt(vehicles, t) {
  const out = { lon: 0, lat: 0, bearing: 0, seg: 0 };
  return vehicles.map((veh) => {
    const line = veh.line;
    const T = t + veh.offset;
    const k = Math.floor(T / line.cycle);
    let tau = T - k * line.cycle;
    let tripIndex = 0, inTrip = null, tripNo = k * line.trips.length;
    for (let i = 0; i < line.trips.length; i++) {
      const tr = line.trips[i];
      if (tau < tr.duration) { tripIndex = i; inTrip = tau; break; }
      tau -= tr.duration;
      if (tau < line.layover) { tripIndex = i + 1; inTrip = -1; break; }  // waiting for the next trip
      tau -= line.layover;
    }
    if (tripIndex >= line.trips.length) tripIndex = 0;
    tripNo += tripIndex + (inTrip === -1 && tripIndex === 0 ? line.trips.length : 0);
    const tr = line.trips[tripIndex];
    let s;
    if (inTrip === -1 || inTrip === null) {
      s = tr.keys[0][1];
    } else {
      const keys = tr.keys;
      let j = 0;
      while (j < keys.length - 2 && keys[j + 1][0] <= inTrip) j++;
      const [t0, s0] = keys[j], [t1, s1] = keys[j + 1];
      s = t1 > t0 ? s0 + ((s1 - s0) * (inTrip - t0)) / (t1 - t0) : s1;
    }
    pointAt(tr.shape, s, 0, out);
    return {
      id: veh.id,
      trip: `${line.id}#${tripNo}`,
      dir: tripIndex,
      lon: Math.round(out.lon * 1e6) / 1e6,   // a feed carries float coordinates; about 0.1 m
      lat: Math.round(out.lat * 1e6) / 1e6,
      bearing: Math.round(out.bearing),
    };
  });
}

// ---------------------------------------------------------------------------------------------
// The viewer's vehicle state: one update behind the feed

class Fleet {
  constructor(lines, vehicles) {
    this.lines = new Map(lines.map((l) => [l.id, l]));
    this.byId = new Map();
    this.list = [];
    this.count = vehicles.length;
    this.positions = new Float32Array(vehicles.length * 2);
    this.angles = new Float32Array(vehicles.length);
    this.colors = new Uint8Array(vehicles.length * 4);
    this.sizes = new Float32Array(vehicles.length);
    this.updateAt = 0;     // real time (ms) the latest update arrived
    this.updateMs = 1000;  // the update interval in real ms
    this.updates = 0;
  }

  // Take one feed update that arrived at real time `now`.
  ingest(entities, now, intervalMs) {
    const seen = new Set();
    for (const e of entities) {
      seen.add(e.id);
      const lineId = e.id.slice(0, e.id.lastIndexOf('/'));
      const line = this.lines.get(lineId);
      const shape = line.trips[e.dir].shape;
      let v = this.byId.get(e.id);
      if (!v) {
        v = { id: e.id, line, index: this.list.length, seg: 0 };
        this.byId.set(e.id, v);
        this.list.push(v);
        const c = this.colors, i = v.index * 4;
        c[i] = line.rgb[0]; c[i + 1] = line.rgb[1]; c[i + 2] = line.rgb[2]; c[i + 3] = 255;
        this.sizes[v.index] = SIZE_PX[line.mode];
      }
      if (v.trip !== e.trip) {
        // New vehicle or new trip: drawn at its new position without animation.
        v.trip = e.trip; v.shape = shape; v.seg = 0;
        v.prevS = v.curS = projectForward(shape, e.lon, e.lat, 0);
      } else {
        v.prevS = v.curS;
        v.curS = projectForward(shape, e.lon, e.lat, v.curS);
      }
    }
    if (seen.size !== this.list.length) {
      // Vehicles gone from the feed are removed (none are, in this simulation).
      this.list = this.list.filter((v) => seen.has(v.id));
    }
    this.updateAt = now;
    this.updateMs = intervalMs;
    this.updates++;
  }

  // Fraction of the way from the earlier update to the later one at real time `now`.
  fraction(now) {
    return Math.min(1, Math.max(0, (now - this.updateAt) / this.updateMs));
  }

  // Interpolate every vehicle into the typed arrays. CPU work shared by the per-frame layers.
  interpolate(now) {
    const f = this.fraction(now);
    const out = { lon: 0, lat: 0, bearing: 0, seg: 0 };
    for (const v of this.list) {
      const s = v.prevS + (v.curS - v.prevS) * f;
      v.drawnS = s;
      pointAt(v.shape, s, v.seg, out);
      v.seg = out.seg;
      this.positions[v.index * 2] = out.lon;
      this.positions[v.index * 2 + 1] = out.lat;
      this.angles[v.index] = out.bearing;
    }
  }

  // The motion rule, checked on the state drawn at real time `now`: on the shape, never past the
  // latest update, never behind the one before it. The GPU layer draws the same interpolation
  // from paths that end at the latest update.
  check(now) {
    this.interpolate(now);
    let maxOff = 0, ahead = 0, behind = 0;
    for (const v of this.list) {
      const off = distanceToShape(v.shape, this.positions[v.index * 2], this.positions[v.index * 2 + 1]);
      maxOff = Math.max(maxOff, off);
      if (v.drawnS > v.curS + 1e-6) ahead++;
      if (v.drawnS < v.prevS - 1e-6) behind++;
    }
    return { vehicles: this.list.length, maxOffShapeM: maxOff, aheadOfLatestUpdate: ahead, behindPreviousUpdate: behind };
  }
}

// ---------------------------------------------------------------------------------------------
// Base map style from the world files. No tiles, no glyphs, no third-party hosts.

const COLOURS = {
  water: '#b9d3e3', land: '#f2efe6', residential: '#ece6d8', commercial: '#f1e0d2', industrial: '#e3e2e6',
  park: '#cfe2bf', road: '#ffffff', casing: '#d4cfc4', building: '#d8d2c6',
};

function baseStyle(map, alignments, network) {
  const colourOf = Object.fromEntries(network.lines.map((l) => [l.id, l.colour]));
  const modeOf = Object.fromEntries(network.lines.map((l) => [l.id, l.mode]));
  const lines = {
    type: 'FeatureCollection',
    features: alignments.features.map((f) => ({
      type: 'Feature', geometry: f.geometry,
      properties: { id: f.id, colour: colourOf[f.id] || '#888888', mode: modeOf[f.id] || 'bus' },
    })),
  };
  const kind = (k) => ['==', ['slice', ['get', 'id'], 0, k.length + 1], `${k}/`];
  return {
    version: 8,
    sources: {
      world: { type: 'geojson', data: map },
      lines: { type: 'geojson', data: lines },
      buildings: { type: 'geojson', data: placeholderBuildings(map, alignments) },
    },
    layers: [
      { id: 'water', type: 'background', paint: { 'background-color': COLOURS.water } },
      { id: 'island', type: 'fill', source: 'world', filter: kind('island'), paint: { 'fill-color': COLOURS.land } },
      { id: 'district', type: 'fill', source: 'world', filter: kind('district'),
        paint: { 'fill-color': ['match', ['get', 'landuse'], 'commercial', COLOURS.commercial,
          'industrial', COLOURS.industrial, COLOURS.residential] } },
      { id: 'park', type: 'fill', source: 'world', filter: kind('park'), paint: { 'fill-color': COLOURS.park } },
      { id: 'lake', type: 'fill', source: 'world', filter: kind('water'), paint: { 'fill-color': COLOURS.water } },
      { id: 'road-casing', type: 'line', source: 'world', filter: kind('road'),
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': COLOURS.casing, 'line-width': ['interpolate', ['linear'], ['zoom'], 12,
          ['match', ['get', 'highway'], 'primary', 3, 'secondary', 2, 0.6], 16,
          ['match', ['get', 'highway'], 'primary', 14, 'secondary', 10, 7]] } },
      { id: 'road', type: 'line', source: 'world', filter: kind('road'),
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': COLOURS.road, 'line-width': ['interpolate', ['linear'], ['zoom'], 12,
          ['match', ['get', 'highway'], 'primary', 2, 'secondary', 1.2, 0.3], 16,
          ['match', ['get', 'highway'], 'primary', 11, 'secondary', 8, 5]] } },
      { id: 'bridge', type: 'line', source: 'world', filter: kind('bridge'),
        paint: { 'line-color': '#8a8577', 'line-width': 6 } },
      { id: 'subway', type: 'line', source: 'lines', filter: ['==', ['get', 'mode'], 'subway'],
        paint: { 'line-color': ['get', 'colour'], 'line-width': 2, 'line-opacity': 0.45, 'line-dasharray': [2, 1] } },
      { id: 'surface-lines', type: 'line', source: 'lines', filter: ['!=', ['get', 'mode'], 'subway'],
        layout: { 'line-join': 'round' },
        paint: { 'line-color': ['get', 'colour'], 'line-width': ['match', ['get', 'mode'], 'rail', 3.5, 2],
          'line-opacity': 0.8 } },
      { id: 'buildings', type: 'fill-extrusion', source: 'buildings',
        layout: { visibility: CFG.look === 'plain' ? 'none' : 'visible' },
        paint: { 'fill-extrusion-color': COLOURS.building, 'fill-extrusion-height': ['get', 'height'],
          'fill-extrusion-opacity': 0.92 } },
    ],
  };
}

// PLACEHOLDER buildings for this test only, not part of the world: four boxes per downtown block
// within 1.4 km of City Hall, set back from the streets, skipping parks and blocks a surface
// line crosses. Seeded, so every run draws the same boxes.
function placeholderBuildings(map, alignments) {
  const rand = mulberry32(20261212);
  const step = 0.0018, edge = 0.01437, setback = 0.00025, gap = 0.0001;
  const parks = map.features.filter((f) => f.id.startsWith('park/')).map((f) => bbox(f.geometry.coordinates[0]));
  const rails = alignments.features.filter((f) => f.id.startsWith('line/rail-')).map((f) => f.geometry.coordinates);
  const features = [];
  for (let gx = -8; gx < 8; gx++) {
    for (let gy = -8; gy < 8; gy++) {
      const x0 = Math.max(-edge, gx * step), y0 = Math.max(-edge, gy * step);
      const x1 = Math.min(edge, x0 + step), y1 = Math.min(edge, y0 + step);
      const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
      if (Math.hypot(cx, cy) * M_PER_DEG > 1400) continue;
      const block = [x0, y0, x1, y1];
      if (parks.some((p) => overlaps(p, block))) continue;
      if (rails.some((c) => c.slice(1).some((q, i) => segmentHitsBox(c[i], q, block)))) continue;
      const bx0 = x0 + setback, by0 = y0 + setback, bx1 = x1 - setback, by1 = y1 - setback;
      const mx = (bx0 + bx1) / 2, my = (by0 + by1) / 2;
      for (const [ax, ay, cx1, cy1] of [[bx0, by0, mx - gap, my - gap], [mx + gap, by0, bx1, my - gap],
        [bx0, my + gap, mx - gap, by1], [mx + gap, my + gap, bx1, by1]]) {
        const r = Math.hypot(mx, my) * M_PER_DEG;
        const height = Math.round(9 + (110 * Math.exp(-r / 500) + 20) * rand());
        features.push({ type: 'Feature', properties: { height, placeholder: true },
          geometry: { type: 'Polygon', coordinates: [[[ax, ay], [cx1, ay], [cx1, cy1], [ax, cy1], [ax, ay]]] } });
      }
    }
  }
  state.buildingCount = features.length;
  return { type: 'FeatureCollection', features };
}

function bbox(ring) {
  const xs = ring.map((p) => p[0]), ys = ring.map((p) => p[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}
function overlaps(a, b) { return a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3]; }
function segmentHitsBox(p, q, b) {
  for (let i = 0; i <= 50; i++) {
    const x = p[0] + (q[0] - p[0]) * i / 50, y = p[1] + (q[1] - p[1]) * i / 50;
    if (x >= b[0] && x <= b[2] && y >= b[1] && y <= b[3]) return true;
  }
  return false;
}

// An arrow pointing north, drawn once into a canvas. Masked, so each layer tints it.
function arrowCanvas() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = '#ffffff';
  g.beginPath();
  g.moveTo(32, 2); g.lineTo(56, 60); g.lineTo(32, 46); g.lineTo(8, 60); g.closePath();
  g.fill();
  return c;
}

// ---------------------------------------------------------------------------------------------
// The vehicle layers. Each has setup, onUpdate (a feed update arrived) and frame (every frame).

const Layers = {
  'deck-icons': {
    label: 'deck.gl IconLayer, positions interpolated on the CPU each frame',
    setup(ctx) {
      this.ctx = ctx;
      this.frameNo = 0;
      this.atlas = arrowCanvas().toDataURL();
      this.data = Array.from({ length: ctx.fleet.count }, (_, i) => i);
      this.overlay = new deck.MapboxOverlay({ interleaved: true, layers: [] });
      ctx.map.addControl(this.overlay);
    },
    onUpdate() {},
    frame(now) {
      const fleet = this.ctx.fleet;
      fleet.interpolate(now);
      this.frameNo++;
      const pos = fleet.positions, ang = fleet.angles, col = fleet.colors, size = fleet.sizes;
      this.overlay.setProps({ layers: [new deck.IconLayer({
        id: 'vehicles', beforeId: 'buildings', data: this.data,
        iconAtlas: this.atlas, iconMapping: { arrow: { x: 0, y: 0, width: 64, height: 64, mask: true } },
        getIcon: () => 'arrow', billboard: false, sizeUnits: 'pixels',
        getPosition: (d, { index, target }) => { target[0] = pos[index * 2]; target[1] = pos[index * 2 + 1]; target[2] = 0; return target; },
        getAngle: (d, { index }) => -ang[index],
        getColor: (d, { index, target }) => { for (let k = 0; k < 4; k++) target[k] = col[index * 4 + k]; return target; },
        getSize: (d, { index }) => size[index],
        updateTriggers: { getPosition: this.frameNo, getAngle: this.frameNo },
      })] });
    },
    teardown() { this.ctx.map.removeControl(this.overlay); this.overlay.finalize(); },
  },

  'deck-trips': {
    label: 'deck.gl TripsLayer, interpolated on the GPU; data rebuilt once per feed update',
    setup(ctx) {
      this.ctx = ctx;
      this.overlay = new deck.MapboxOverlay({ interleaved: true, layers: [] });
      ctx.map.addControl(this.overlay);
      this.data = [];
    },
    // Each vehicle becomes a short path: a tail one vehicle length behind the earlier position,
    // then the shape from the earlier position to the later one, timed over the update interval.
    // The layer draws the path up to currentTime, so the head is the vehicle's drawn position.
    onUpdate() {
      const fleet = this.ctx.fleet, interval = fleet.updateMs / 1000;
      const out = { lon: 0, lat: 0, bearing: 0, seg: 0 };
      this.data = fleet.list.map((v) => {
        const sh = v.shape, len = SIZE_M[v.line.mode];
        const tail = Math.max(0, v.prevS - len);
        const head0 = v.prevS > tail ? v.prevS : Math.min(sh.length, v.prevS + 0.01);
        const path = [], times = [];
        pointAt(sh, tail, 0, out); path.push([out.lon, out.lat]); times.push(-1);
        pointAt(sh, head0, 0, out); path.push([out.lon, out.lat]); times.push(0);
        const dist = v.curS - head0;
        if (dist > 0) {
          for (let i = segmentAt(sh, head0, 0) + 1; i < sh.n && sh.cum[i] < v.curS; i++) {
            path.push([sh.xs[i] / M_PER_DEG, sh.ys[i] / M_PER_DEG]);
            times.push(((sh.cum[i] - head0) / dist) * interval);
          }
          pointAt(sh, v.curS, 0, out); path.push([out.lon, out.lat]); times.push(interval);
        }
        return { path, times, color: v.line.rgb, width: SIZE_PX[v.line.mode] / 2 };
      });
      this.version = (this.version || 0) + 1;
    },
    frame(now) {
      const fleet = this.ctx.fleet;
      this.overlay.setProps({ layers: [new deck.TripsLayer({
        id: 'vehicles', beforeId: 'buildings', data: this.data,
        getPath: (d) => d.path, getTimestamps: (d) => d.times, getColor: (d) => d.color,
        getWidth: (d) => d.width, widthUnits: 'pixels', capRounded: true, jointRounded: true,
        trailLength: 1e6, fadeTrail: false, currentTime: fleet.fraction(now) * fleet.updateMs / 1000,
        updateTriggers: { getPath: this.version, getTimestamps: this.version },
      })] });
    },
    teardown() { this.ctx.map.removeControl(this.overlay); this.overlay.finalize(); },
  },

  'maplibre-symbols': {
    label: 'MapLibre symbol layer, GeoJSON source setData each frame',
    setup(ctx) {
      this.ctx = ctx;
      const map = ctx.map;
      if (!map.hasImage('arrow')) {
        const c = arrowCanvas();
        map.addImage('arrow', c.getContext('2d').getImageData(0, 0, 64, 64), { sdf: true });
      }
      this.features = [];
      map.addSource('vehicles', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
      map.addLayer({ id: 'vehicles', type: 'symbol', source: 'vehicles',
        layout: { 'icon-image': 'arrow', 'icon-rotate': ['get', 'bearing'], 'icon-rotation-alignment': 'map',
          'icon-pitch-alignment': 'map', 'icon-allow-overlap': true, 'icon-ignore-placement': true,
          'icon-size': ['get', 'size'] },
        paint: { 'icon-color': ['get', 'colour'] } }, 'buildings');
      this.applied = 0;
      this.onData = (e) => { if (e.sourceId === 'vehicles' && e.sourceDataType === 'content') this.applied++; };
      map.on('data', this.onData);
    },
    onUpdate() {},
    frame(now) {
      const fleet = this.ctx.fleet;
      fleet.interpolate(now);
      for (const v of fleet.list) {
        const f = this.features[v.index] || (this.features[v.index] = {
          type: 'Feature', geometry: { type: 'Point', coordinates: [0, 0] },
          properties: { colour: v.line.colour, size: SIZE_PX[v.line.mode] / 64, bearing: 0 },
        });
        f.geometry.coordinates = [fleet.positions[v.index * 2], fleet.positions[v.index * 2 + 1]];
        f.properties.bearing = fleet.angles[v.index];
      }
      this.ctx.map.getSource('vehicles').setData({ type: 'FeatureCollection', features: this.features });
    },
    teardown() {
      const map = this.ctx.map;
      map.off('data', this.onData);
      map.removeLayer('vehicles');
      map.removeSource('vehicles');
    },
  },
};

// ---------------------------------------------------------------------------------------------
// The scripted camera: a fixed path as a function of progress p in [0, 1]. It circles downtown
// at 670 m from City Hall, zooms from 13.3 in to 15.8 and back, and turns 150 degrees, at pitch 50 throughout.

function cameraAt(p) {
  const a = 2 * Math.PI * p;
  return {
    center: [0.006 * Math.sin(a), 0.006 * Math.cos(a)],
    zoom: 13.3 + 2.5 * Math.sin(Math.PI * p),
    bearing: -30 + 150 * p,
    pitch: PITCH,
  };
}

// ---------------------------------------------------------------------------------------------
// Statistics over frame intervals (ms)

function quantile(sorted, q) {
  if (!sorted.length) return NaN;
  const i = Math.min(sorted.length - 1, Math.max(0, Math.ceil(q * sorted.length) - 1));
  return sorted[i];
}

function summarize(intervals, stamps, refreshMs, updateCosts, extra) {
  const sorted = Float64Array.from(intervals).sort();
  const total = intervals.reduce((a, b) => a + b, 0);
  let dropped = 0;
  for (const dt of intervals) dropped += Math.max(0, Math.round(dt / refreshMs) - 1);
  // Worst sustained: the lowest frame count in any 1 s window, as frames per second.
  let worst = Infinity;
  for (let i = 0, j = 0; i < stamps.length; i++) {
    while (j < stamps.length && stamps[j] - stamps[i] <= 1000) j++;
    if (stamps[stamps.length - 1] - stamps[i] < 1000) break;
    worst = Math.min(worst, j - i - 1);
  }
  const costs = Float64Array.from(updateCosts).sort();
  const r = (x, d = 1) => Math.round(x * 10 ** d) / 10 ** d;
  return {
    frames: intervals.length,
    seconds: r(total / 1000, 2),
    meanFps: r((intervals.length * 1000) / total),
    medianFps: r(1000 / quantile(sorted, 0.5)),
    p5Fps: r(1000 / quantile(sorted, 0.95)),
    onePctLowFps: r(1000 / quantile(sorted, 0.99)),
    worstSecondFps: worst === Infinity ? null : worst,
    frameMs: { p50: r(quantile(sorted, 0.5)), p95: r(quantile(sorted, 0.95)), p99: r(quantile(sorted, 0.99)), max: r(sorted[sorted.length - 1]) },
    droppedFrames: dropped,
    droppedPct: r((100 * dropped) / (dropped + intervals.length)),
    jsMsPerFrame: { p50: r(quantile(costs, 0.5), 2), p95: r(quantile(costs, 0.95), 2) },
    ...extra,
  };
}

// ---------------------------------------------------------------------------------------------
// The page

const $ = (id) => document.getElementById(id);
const state = { map: null, lines: null, fleet: null, layer: null, vehicles: null, simStart: 0, realStart: 0, nextUpdate: 0, bench: null };
window.__motion = { ready: false, errors: [], framesWithVehicles: 0, state };

function realToSim(now) { return state.simStart + ((now - state.realStart) / 1000) * CFG.speed; }

function deliverUpdate(simT, now) {
  state.fleet.ingest(feedAt(state.vehicles, simT), now, CFG.u * 1000);
  state.layer.onUpdate(now);
}

function startScene(approach, n) {
  if (state.layer) state.layer.teardown();
  state.vehicles = makeVehicles(state.lines, n, CFG.seed);
  state.fleet = new Fleet(state.lines, state.vehicles);
  window.__motion.framesWithVehicles = 0;
  state.layer = Object.create(Layers[approach]);
  state.layer.name = approach;
  state.layer.setup({ map: state.map, fleet: state.fleet });
  // Start one step in: two updates at once, so motion starts at once, one update behind.
  const now = performance.now();
  state.simStart = 8 * 3600;  // 08:00 simulated
  state.realStart = now;
  const step = CFG.u * CFG.speed;
  deliverUpdate(state.simStart - step, now);
  deliverUpdate(state.simStart, now);
  state.nextUpdate = now + CFG.u * 1000;
}

function tick(now) {
  if (now >= state.nextUpdate) {
    deliverUpdate(realToSim(state.nextUpdate), now);
    state.nextUpdate += CFG.u * 1000;
    if (state.nextUpdate < now) state.nextUpdate = now + CFG.u * 1000;
  }
  const t0 = performance.now();
  state.layer.frame(now);
  const cost = performance.now() - t0;
  if (state.fleet.list.length) window.__motion.framesWithVehicles++;
  return cost;
}

// Live loop, when no benchmark is running.
let live = { frames: 0, since: 0 };
function liveLoop(now) {
  if (!state.bench) {
    tick(now);
    live.frames++;
    if (now - live.since >= 1000) {
      $('live').textContent = `${live.frames} fps · ${state.fleet.list.length} vehicles · ${state.layer.name}`
        + ` · update every ${CFG.u} s · sim ${clock(realToSim(now))}`;
      live = { frames: 0, since: now };
    }
  }
  requestAnimationFrame(liveLoop);
}

function clock(t) {
  const s = Math.floor(t) % 86400;
  return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60].map((x) => String(x).padStart(2, '0')).join(':');
}

function nextFrame() { return new Promise((resolve) => requestAnimationFrame(resolve)); }
function wait(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

async function estimateRefresh() {
  const stamps = [];
  for (let i = 0; i < 61; i++) stamps.push(await nextFrame());
  const d = stamps.slice(1).map((t, i) => t - stamps[i]).sort((a, b) => a - b);
  return d[Math.floor(d.length / 2)];
}

function rendererInfo() {
  const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl');
  if (!gl) return { vendor: null, renderer: null };
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  return {
    vendor: gl.getParameter(ext ? ext.UNMASKED_VENDOR_WEBGL : gl.VENDOR),
    renderer: gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
    version: gl.getParameter(gl.VERSION),
  };
}

async function runBenchmark(presetName) {
  const preset = PRESETS[presetName];
  state.bench = presetName;
  $('run').disabled = true;
  $('copy').disabled = true;
  $('download').disabled = true;
  $('results').innerHTML = '';
  const refreshMs = await estimateRefresh();
  const result = {
    preset: presetName, startedAt: new Date().toISOString(), done: false,
    page: { url: location.href, userAgent: navigator.userAgent, hardwareConcurrency: navigator.hardwareConcurrency,
      devicePixelRatio: devicePixelRatio, viewport: [innerWidth, innerHeight], webgl: rendererInfo(),
      refreshMs: Math.round(refreshMs * 100) / 100 },
    settings: { look: CFG.look, seed: CFG.seed, updateSeconds: CFG.u, speed: CFG.speed, pitch: PITCH,
      warmupMs: preset.warmupMs, measureMs: preset.measureMs,
      placeholderBuildings: state.buildingCount,
      libraries: { 'maplibre-gl': maplibregl.getVersion(), 'deck.gl': deck.VERSION || null } },
    cells: [],
  };
  window.__benchResult = result;
  const total = preset.ns.length * preset.approaches.length;
  for (const n of preset.ns) {
    for (const approach of preset.approaches) {
      $('status').textContent = `Running ${result.cells.length + 1} of ${total}: ${approach}, ${n} vehicles`;
      if (state.map._hash) { state.map._hash.remove(); state.map._hash = undefined; }
      startScene(approach, n);
      state.map.jumpTo(cameraAt(0));
      await wait(300);
      // Warm up at the start pose, animating.
      let t = await nextFrame();
      const warmEnd = t + preset.warmupMs;
      while (t < warmEnd) { tick(t); t = await nextFrame(); }
      // Measure over the camera path.
      const intervals = [], stamps = [], costs = [];
      const start = t;
      let last = t;
      const applied0 = state.layer.applied || 0;
      const updates0 = state.fleet.updates;
      state.renderCosts.length = 0;
      while (t - start < preset.measureMs) {
        state.map.jumpTo(cameraAt((t - start) / preset.measureMs));
        costs.push(tick(t));
        t = await nextFrame();
        intervals.push(t - last);
        stamps.push(t);
        last = t;
      }
      const extra = { approach, n, feedUpdates: state.fleet.updates - updates0 };
      if (approach === 'maplibre-symbols') {
        extra.sourceUpdatesPerSec = Math.round(((state.layer.applied - applied0) * 1000) / (t - start) * 10) / 10;
      }
      extra.motionCheck = state.fleet.check(t);
      const rc = Float64Array.from(state.renderCosts).sort();
      extra.renderMsPerFrame = { p50: Math.round(quantile(rc, 0.5) * 100) / 100, p95: Math.round(quantile(rc, 0.95) * 100) / 100 };
      const cell = summarize(intervals, stamps, refreshMs, costs, extra);
      result.cells.push(cell);
      renderResults(result);
    }
  }
  result.done = true;
  result.finishedAt = new Date().toISOString();
  renderResults(result);
  $('status').textContent = `Done: ${total} runs. Download or copy the JSON, or copy the table.`;
  $('run').disabled = false;
  $('copy').disabled = false;
  $('download').disabled = false;
  state.bench = null;
  startScene(CFG.approach, CFG.n);
}

function benchFailed(e) {
  window.__motion.errors.push(String(e && e.stack || e));
  if (window.__benchResult) { window.__benchResult.error = String(e); window.__benchResult.done = true; }
  $('status').textContent = `Benchmark failed: ${e}`;
  console.error(e);
}

function renderResults(result) {
  const rows = result.cells.map((c) => `<tr><td>${c.approach}</td><td>${c.n}</td><td>${c.meanFps}</td>`
    + `<td>${c.p5Fps}</td><td>${c.frameMs.p99}</td><td>${c.frameMs.max}</td><td>${c.droppedPct}%</td></tr>`).join('');
  const w = result.page.webgl;
  $('results').innerHTML = `<div>${w.renderer || 'unknown renderer'} · ${result.page.viewport.join('x')} @${result.page.devicePixelRatio}x`
    + ` · ${Math.round(1000 / result.page.refreshMs)} Hz</div>`
    + `<table><tr><th>layer</th><th>N</th><th>mean fps</th><th>5th pct fps</th><th>p99 ms</th><th>max ms</th><th>dropped</th></tr>${rows}</table>`;
  $('json').textContent = JSON.stringify(result, null, 1);
}

function fillControls() {
  $('approach').value = CFG.approach;
  $('n').value = String(CFG.n);
  $('u').value = CFG.u;
  $('speed').value = CFG.speed;
  $('seed').value = CFG.seed;
  $('apply').onclick = () => {
    const q = new URLSearchParams({ approach: $('approach').value, n: $('n').value, u: $('u').value,
      speed: $('speed').value, seed: $('seed').value });
    location.search = q.toString();
  };
  $('run').onclick = () => runBenchmark('quick').catch(benchFailed);
  // A file download works on any address, plain http included.
  $('download').onclick = () => {
    const text = JSON.stringify(window.__benchResult, null, 1);
    const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `null-island-motion-benchmark-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    $('status').textContent = 'Downloaded.';
  };
  // The clipboard API exists only on https and localhost. Anywhere else (a phone
  // opening the page by a plain http address) select the JSON so it can be copied by hand.
  $('copy').onclick = () => {
    const text = JSON.stringify(window.__benchResult, null, 1);
    const byHand = () => {
      const pre = $('json');
      pre.textContent = text;
      pre.closest('details').open = true;
      const range = document.createRange();
      range.selectNodeContents(pre);
      const sel = getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      let ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      $('status').textContent = ok ? 'Copied.' : 'Result JSON is selected below: copy it from there.';
      pre.scrollIntoView({ block: 'nearest' });
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(() => { $('status').textContent = 'Copied.'; }, byHand);
    } else {
      byHand();
    }
  };
}

async function main() {
  addEventListener('error', (e) => window.__motion.errors.push(String(e.message)));
  fillControls();
  const [map, alignments, network] = await Promise.all(
    ['../../world/map.geojson', '../../world/alignments.geojson', 'network.json']
      .map((u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); })));
  state.lines = buildNetwork(alignments, network);
  state.map = new maplibregl.Map({
    container: 'map', style: baseStyle(map, alignments, network), ...cameraAt(0),
    hash: !CFG.bench, attributionControl: false, maxPitch: 70, canvasContextAttributes: { antialias: CFG.look !== 'plain' },
  });
  state.map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
  await new Promise((resolve) => state.map.once('load', resolve));
  // Time MapLibre's render pass on the main thread (deck.gl draws inside it when interleaved).
  // This is CPU time; the GPU's own work runs elsewhere and shows only in the frame interval.
  const render = state.map._render;
  state.renderCosts = [];
  state.map._render = function (t) {
    const s = performance.now();
    const r = render.call(this, t);
    state.renderCosts.push(performance.now() - s);
    return r;
  };
  startScene(CFG.approach, CFG.n);
  window.__motion.ready = true;
  live.since = performance.now();
  if (CFG.bench && PRESETS[CFG.bench]) runBenchmark(CFG.bench).catch(benchFailed);
  requestAnimationFrame(liveLoop);
}

main().catch((e) => {
  window.__motion.errors.push(String(e && e.stack || e));
  $('live').textContent = `Failed: ${e}`;
  console.error(e);
});
