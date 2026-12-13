// Null Island map viewer (specs/screens/map-viewer.md). Display only: it reads the same public
// endpoints any client uses and changes nothing. The only controls are the camera and the time,
// and the time lives in the URL.
//
// Vehicles come from the real GTFS Realtime VehiclePositions feed, decoded with protobuf.js and the
// official gtfs-realtime.proto. Each vehicle is drawn about one update behind the feed: it slides along its
// trip's shape from where it is drawn toward its newest position, and never past the newest update.
'use strict';

// ---------------------------------------------------------------------------------------------
// Settings from the URL

const QS = new URLSearchParams(location.search);
// Feed parameters taken from the page's URL and passed to the feed (specs/screens/map-viewer.md#route).
const PASS_THROUGH = ['at', 'speed', 'profile', 'seed'];
// Parameters the time form keeps when it changes the time.
const KEEP = ['profile', 'seed'];
// Under /p/<profile>/ the page reads the feeds under the same prefix, so it shows that profile. On /
// the null-island-profile cookie, if the browser has one, or the default chooses. The viewer never
// sets the cookie.
const PREFIX = (location.pathname.match(/^\/p\/[^/]+/) || [''])[0];
const LOADED_AT = new Date();
// The files this script fetches itself, at the versioned addresses the page lists in its viewer-assets
// block, so a changed file has a changed address (specs/screens/map-viewer.md#assets). Without the block,
// the plain addresses.
const ASSETS = Object.assign({
  proto: '/viewer/vendor/gtfs-realtime.proto',
  buildings: '/viewer/buildings.geojson',
  glyphs: '/viewer/vendor/fonts/{fontstack}/{range}.pbf',
}, readAssets());

function readAssets() {
  const el = document.getElementById('viewer-assets');
  try {
    return el ? JSON.parse(el.textContent) : {};
  } catch (e) {
    return {};
  }
}
const HAD_HASH = Boolean(location.hash);   // read before MapLibre writes the camera into it
const STEP_S = 5;                    // the feed's update step, specs/feeds/gtfs-realtime.md
const M_PER_DEG = 111320;            // the distance rule, specs/world/format.md
const PITCH = 50;                    // the default pitch
const SPEED = QS.has('speed') ? Number(QS.get('speed')) : (QS.has('at') ? 0 : 1);   // the speed the page loaded at
const FIXED = !(SPEED > 0);          // loaded on a fixed moment: read the feed once
// The speed Resume plays at: the page's speed, else `resume` from the URL, else 1
// (specs/screens/map-viewer.md#time-controls).
const RESUME = (() => {
  if (!FIXED) return SPEED;
  const r = Number(QS.get('resume'));
  return QS.has('resume') && r > 0 && r <= 1000 ? r : 1;
})();

// Real milliseconds between polls at a speed: one feed step of simulated time, but at most once a second.
function pollMs(speed) {
  return Math.max(1000, (STEP_S * 1000) / speed);
}

// Simulated seconds in one update interval at a speed: the lag aimed for while playing.
function intervalS(speed) {
  return speed > 0 ? speed * pollMs(speed) / 1000 : 0;
}

// One step of the time controls: one update interval at the resume speed, in whole feed steps.
function stepS(speed) {
  return Math.max(1, Math.round(Math.max(STEP_S, intervalS(speed)) / STEP_S)) * STEP_S;
}

// The feed's query. Without `anchor`, the page's own time parameters, as loaded. With one, a fixed moment
// ({ at }) or the clock a Resume started ({ at, speed, from }).
function feedQuery(anchor) {
  const q = new URLSearchParams();
  if (anchor) {
    q.set('at', isoSecond(anchor.at));
    if (anchor.speed) { q.set('speed', String(anchor.speed)); q.set('from', anchor.from.toISOString()); }
    for (const name of KEEP) if (QS.has(name)) q.set(name, QS.get(name));
    return q;
  }
  for (const name of PASS_THROUGH) if (QS.has(name)) q.set(name, QS.get(name));
  if (q.has('speed')) q.set('from', LOADED_AT.toISOString());
  return q;
}

// Unix seconds as ISO 8601 UTC to the second: 2027-03-01T08:03:15Z.
function isoSecond(t) {
  return `${new Date(Math.floor(t) * 1000).toISOString().slice(0, 19)}Z`;
}

// ---------------------------------------------------------------------------------------------
// Look. Few colours, plain fills.

const COLOURS = {
  water: '#b9d3e3', waterLabel: '#17425e', land: '#f2efe6', residential: '#ece6d8', commercial: '#f1e0d2',
  industrial: '#e3e2e6', park: '#cfe2bf', road: '#ffffff', casing: '#cdc7ba', building: '#d9d3c7',
  label: '#2a2a2a', halo: '#ffffff',
};
const MODE_OF_TYPE = { 1: 'subway', 2: 'rail', 3: 'bus' };
const MODE_NAMES = { subway: 'Subway', rail: 'Rail', bus: 'Bus' };
const ICON_PX = { bus: 22, subway: 26, rail: 32 };   // marker size in CSS pixels
const FONT = ['Noto Sans Regular'];
const FONT_BOLD = ['Noto Sans Medium'];

// Vehicle markers, pointing north in a 64 x 64 box: an arrow for a bus, one long car for a subway
// train, two cars for a rail train. Shapes and sizes both tell the modes apart.
const MARKERS = {
  bus: [[[32, 6], [54, 58], [32, 46], [10, 58]]],
  subway: [[[32, 3], [44, 17], [44, 61], [20, 61], [20, 17]]],
  rail: [[[32, 2], [43, 14], [43, 33], [21, 33], [21, 14]], [[21, 38], [43, 38], [43, 62], [21, 62]]],
};

// ---------------------------------------------------------------------------------------------
// Small helpers

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const hex = (c) => `#${(c || '888888').toLowerCase()}`;
const rgb = (c) => [0, 2, 4].map((i) => parseInt((c || '888888').slice(i, i + 2), 16));

window.__viewer = { ready: false, errors: [], updates: 0, feedCount: null, tCur: null, frameMs: [], state: null };

function fail(message) {
  window.__viewer.errors.push(message);
  const s = $('status');
  s.textContent = message;
  s.classList.add('error');
}

async function getOk(url, as) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} answered ${r.status}`);
  return as === 'json' ? r.json() : as === 'text' ? r.text() : r.arrayBuffer();
}

// RFC 4180 CSV into objects keyed by the header.
function parseCsv(text) {
  const rows = [];
  let row = [], field = '', quoted = false;
  if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false; } else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(field); field = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(field); field = '';
      if (row.length > 1 || row[0] !== '') rows.push(row);
      row = [];
    } else field += c;
  }
  if (field !== '' || row.length) { row.push(field); rows.push(row); }
  const head = rows.shift() || [];
  return rows.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] === undefined ? '' : r[i]])));
}

// ---------------------------------------------------------------------------------------------
// Shapes: polylines in planar metres, with distance along them (carried over from the motion prototype)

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

// Project a reported point onto the shape, searching forward from distance `from`, so a loop or a
// doubled-back shape does not make the vehicle jump. Takes the first forward segment within 1 m of
// the point, else the closest forward segment.
function projectForward(shape, lon, lat, from) {
  const px = lon * M_PER_DEG, py = lat * M_PER_DEG;
  let best = null, bestD = Infinity;
  for (let i = segmentAt(shape, from, 0); i < shape.n - 1; i++) {
    const ax = shape.xs[i], ay = shape.ys[i];
    const dx = shape.xs[i + 1] - ax, dy = shape.ys[i + 1] - ay;
    const len2 = dx * dx + dy * dy;
    const segLen = Math.sqrt(len2);
    let t = len2 > 0 ? ((px - ax) * dx + (py - ay) * dy) / len2 : 0;
    const tMin = segLen > 0 ? Math.max(0, (from - shape.cum[i]) / segLen) : 0;
    t = Math.min(1, Math.max(tMin, t));
    const d = Math.hypot(ax + dx * t - px, ay + dy * t - py);
    const s = shape.cum[i] + segLen * t;
    if (d < 1) return s;
    if (d < bestD) { bestD = d; best = s; }
  }
  return best === null ? from : best;
}

// Whether a reported point lies on the shape at or past distance `from`, within 1 m: a vehicle whose
// next trip starts where its previous trip ends.
function onRestOfShape(shape, lon, lat, from) {
  const at = pointAt(shape, projectForward(shape, lon, lat, from), 0, { lon: 0, lat: 0, bearing: 0, seg: 0 });
  return Math.hypot(at.lon - lon, at.lat - lat) * M_PER_DEG <= 1;
}

// Project a reported point onto the shape at the distance nearest `near`: among the places within 1 m of
// the point, the one closest along the shape to `near`, else the closest place. Used when the time controls
// move a vehicle forward or back on its trip.
function projectNear(shape, lon, lat, near) {
  const px = lon * M_PER_DEG, py = lat * M_PER_DEG;
  let best = null, bestKey = Infinity;
  for (let i = 0; i < shape.n - 1; i++) {
    const ax = shape.xs[i], ay = shape.ys[i];
    const dx = shape.xs[i + 1] - ax, dy = shape.ys[i + 1] - ay;
    const len2 = dx * dx + dy * dy;
    const t = len2 > 0 ? Math.min(1, Math.max(0, ((px - ax) * dx + (py - ay) * dy) / len2)) : 0;
    const d = Math.hypot(ax + dx * t - px, ay + dy * t - py);
    const s = shape.cum[i] + Math.sqrt(len2) * t;
    const key = d < 1 ? Math.abs(s - near) : 1e12 + d;
    if (key < bestKey) { bestKey = key; best = s; }
  }
  return best === null ? near : best;
}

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
// The schedule: routes, stops, trips and shapes from /gtfs/schedule.zip. stop_times.txt is never
// unpacked.

const WANTED = new Set(['routes.txt', 'stops.txt', 'trips.txt', 'shapes.txt', 'feed_info.txt']);

function readSchedule(buffer) {
  const files = fflate.unzipSync(new Uint8Array(buffer), { filter: (f) => WANTED.has(f.name) });
  const dec = new TextDecoder();
  const table = (name) => (files[name] ? parseCsv(dec.decode(files[name])) : []);
  // The calendar range the service answers, as the first and last moment on the feed's step
  // (specs/api/endpoints.md#time-parameters).
  const info = table('feed_info.txt')[0];
  const day = (s) => Date.UTC(Number(s.slice(0, 4)), Number(s.slice(4, 6)) - 1, Number(s.slice(6, 8))) / 1000;
  const range = info && /^\d{8}$/.test(info.feed_start_date) && /^\d{8}$/.test(info.feed_end_date)
    ? [day(info.feed_start_date), day(info.feed_end_date) + 86400 - STEP_S] : [-Infinity, Infinity];
  const routes = new Map();
  for (const r of table('routes.txt')) {
    routes.set(r.route_id, { id: r.route_id, ref: r.route_short_name, name: r.route_long_name,
      mode: MODE_OF_TYPE[r.route_type] || 'bus', colour: hex(r.route_color), rgb: rgb(r.route_color) });
  }
  const stops = new Map();
  for (const s of table('stops.txt')) {
    stops.set(s.stop_id, { id: s.stop_id, name: s.stop_name, lat: Number(s.stop_lat), lon: Number(s.stop_lon),
      type: s.location_type || '0', parent: s.parent_station, lines: [] });
  }
  for (const s of stops.values()) {
    if (s.parent && stops.has(s.parent)) {
      const line = routes.get(`line/${s.id.slice(s.id.lastIndexOf('/') + 1)}`);
      if (line) stops.get(s.parent).lines.push(line);
    }
  }
  const trips = new Map();
  for (const t of table('trips.txt')) {
    trips.set(t.trip_id, { id: t.trip_id, route: t.route_id, shape: t.shape_id, headsign: t.trip_headsign });
  }
  const points = new Map();
  for (const p of table('shapes.txt')) {
    if (!points.has(p.shape_id)) points.set(p.shape_id, []);
    points.get(p.shape_id).push([Number(p.shape_pt_sequence), Number(p.shape_pt_lon), Number(p.shape_pt_lat)]);
  }
  const shapes = new Map();
  for (const [id, pts] of points) {
    pts.sort((a, b) => a[0] - b[0]);
    shapes.set(id, makeShape(pts.map((p) => [p[1], p[2]])));
  }
  return { routes, stops, trips, shapes, range };
}

// ---------------------------------------------------------------------------------------------
// The vehicles as drawn: about one update behind the feed (specs/screens/map-viewer.md#vehicles)
//
// Every vehicle is drawn at one drawn time. Each update re-plans it as a straight line in real time that
// starts where it is, runs between half and twice the page's speed, and stops at the newest update's
// timestamp. Each vehicle slides from where it is drawn when an update arrives to its new position, which
// it reaches when the drawn time reaches the update. So nothing jumps however unevenly updates arrive.

const RATE_MIN = 0.5, RATE_MAX = 2;          // the drawn time's pace, as a multiple of the page's speed
const STEER_INTERVALS = 2;                   // a clock error is closed over about this many intervals
const RISE = 0.1;                            // how far the arrival estimate rises per earlier-than-expected update
const SNAP_INTERVALS = 4;                    // a longer gap between drawn and newest is drawn at once
const SLIDE_MS = 250;                        // a step or a pause slides every vehicle there in this much real time

// A vehicle's distance along its shape at drawn time d: its slide from (t0, s0) to (t1, s1).
function slideAt(v, d) {
  if (!(v.t1 > v.t0) || d >= v.t1) return v.s1;
  if (d <= v.t0) return v.s0;
  return v.s0 + (v.s1 - v.s0) * (d - v.t0) / (v.t1 - v.t0);
}

class Fleet {
  // speed: simulated seconds per real second while playing; 0 while the time stands still.
  constructor(schedule, speed = FIXED ? 0 : SPEED) {
    this.schedule = schedule;
    this.list = [];
    this.byId = new Map();
    this.tCur = null;         // header.timestamp of the newest update
    this.clockAt = 0;         // the drawn time's plan: drawn time clockD at real time clockAt (ms,
    this.clockD = null;       // performance.now), running at clockRate times the speed
    this.clockRate = 1;
    this.offset = null;       // estimate of (timestamp - speed * arrival time) of updates arriving early
    this.tween = null;        // a step's slide in real time: { at, ms, d0, d1 }
    this.updates = 0;
    this.snaps = 0;           // updates drawn at once: the first, and any after a long gap
    this.skipped = 0;         // entities whose trip or shape the schedule does not have
    this.out = { lon: 0, lat: 0, bearing: 0, seg: 0 };
    this.setSpeed(speed);
    this.realloc(0);
  }

  setSpeed(speed) {
    this.speed = speed > 0 ? speed : 0;
    this.interval = intervalS(this.speed);   // simulated seconds in one update interval: the lag aimed for
  }

  realloc(n) {
    this.positions = new Float32Array(n * 2);
    this.angles = new Float32Array(n);
    this.colors = new Uint8Array(n * 4);
    this.sizes = new Float32Array(n);
  }

  // The simulated time of the vehicles as drawn at real time `now`.
  drawnTime(now) {
    if (this.tCur === null) return null;
    const tw = this.tween;
    if (tw) return tw.d0 + (tw.d1 - tw.d0) * this.tweenAt(now);
    if (!(this.speed > 0)) return this.clockD;
    const d = this.clockD + this.speed * this.clockRate * Math.max(0, now - this.clockAt) / 1000;
    return Math.min(this.tCur, d);
  }

  // How far a step's slide has gone at real time `now`, 0 to 1.
  tweenAt(now) {
    const tw = this.tween;
    return tw ? Math.min(1, Math.max(0, now - tw.at) / tw.ms) : 1;
  }

  // Real milliseconds left in a step's slide.
  tweenLeft(now) {
    return this.tween ? Math.max(0, this.tween.at + this.tween.ms - now) : 0;
  }

  // Re-plan the drawn time at an update with timestamp t arriving at real time now, from drawn time d.
  steer(t, now, d, snap) {
    const sample = t - this.speed * now / 1000;
    if (snap || this.offset === null || sample < this.offset) this.offset = sample;
    else this.offset += RISE * (sample - this.offset);
    let rate = 1;
    if (!snap && this.interval > 0) {
      const error = (this.speed * now / 1000 + this.offset - this.interval) - d;
      rate = Math.min(RATE_MAX, Math.max(RATE_MIN, 1 + error / (STEER_INTERVALS * this.interval)));
    }
    this.clockAt = now;
    this.clockD = d;
    this.clockRate = rate;
  }

  // Take one decoded FeedMessage that arrived at real time `now`. Returns false if it is not new.
  ingest(feed, now) {
    const t = Number(feed.header.timestamp);
    if (this.tCur !== null && t <= this.tCur) return false;
    const was = this.drawnTime(now);
    this.tween = null;
    const snap = was === null || !(this.speed > 0) || t - was > SNAP_INTERVALS * this.interval;
    const d = snap ? t : was;
    const next = new Map();
    let skipped = 0;
    for (const e of feed.entity || []) {
      const vp = e.vehicle;
      if (!vp || !vp.position || !vp.trip) continue;
      const trip = this.schedule.trips.get(vp.trip.tripId);
      const shape = trip && this.schedule.shapes.get(trip.shape);
      if (!shape) { skipped++; continue; }
      const id = (vp.vehicle && vp.vehicle.id) || e.id;
      const lon = vp.position.longitude, lat = vp.position.latitude;
      const route = this.schedule.routes.get(trip.route) || this.schedule.routes.get(vp.trip.routeId);
      let v = this.byId.get(id);
      if (v && v.next) {
        if (v.next.trip === trip) {
          // Still running in, or just in: the position waiting on the new trip moves on, the run is not cut.
          const n = v.next, s = projectForward(n.shape, lon, lat, n.feedS);
          v.vmax = Math.max(v.vmax, (s - n.feedS) / (t - n.feedT));
          Object.assign(n, { route, vp, feedS: s, feedT: t });
          if (snap || d >= v.t1) this.takeNextTrip(v, d, t, snap);
          next.set(id, v);
          continue;
        }
        v = null;   // yet another trip: drawn where the feed puts it
      }
      if (v && v.trip !== trip && !snap && onRestOfShape(v.shape, lon, lat, v.feedS)) {
        // It reached the end of its trip and the feed already has it on the next one, at the same place.
        // It runs along the old shape to that point; it takes up the new trip once it is drawn there.
        const end = projectForward(v.shape, lon, lat, v.feedS);
        v.vmax = Math.max(v.vmax, (end - v.feedS) / (t - v.feedT));
        this.slide(v, d, slideAt(v, d), t, end);
        v.feedS = end;
        v.feedT = t;
        const start = projectForward(shape, lon, lat, 0);
        v.next = { trip, shape, route, vp, feedS: start, feedT: t, startS: start };
        next.set(id, v);
        continue;
      }
      if (!v || v.trip !== trip) {
        // New vehicle, or a new trip that starts somewhere else: drawn at its new position without animation.
        const s = projectForward(shape, lon, lat, 0);
        v = { id, trip, shape, route, vp, seg: 0, next: null, vmax: 0, feedS: s, feedT: t, drawnS: s, checkAt: null };
        this.slide(v, t, s, t, s);
      } else {
        const s = projectForward(shape, lon, lat, v.feedS);
        v.vmax = Math.max(v.vmax, (s - v.feedS) / (t - v.feedT));
        this.slide(v, d, snap ? s : slideAt(v, d), t, s);
        if (snap) v.checkAt = null;
        Object.assign(v, { route, vp, feedS: s, feedT: t });
      }
      next.set(id, v);
    }
    this.adopt(next, skipped);
    this.tCur = t;
    this.steer(t, now, d, snap);
    if (snap) this.snaps++;
    this.updates++;
    return true;
  }

  adopt(next, skipped) {
    this.byId = next;
    this.list = [...next.values()];
    this.skipped = skipped;
    this.realloc(this.list.length);
    this.list.forEach((v, i) => {
      const c = v.route ? v.route.rgb : [136, 136, 136];
      this.colors.set([c[0], c[1], c[2], 255], i * 4);
      this.sizes[i] = ICON_PX[v.route ? v.route.mode : 'bus'];
    });
  }

  // Stop the drawn time where it is at real time `now` (Pause). Returns the drawn time.
  freeze(now) {
    const d = this.drawnTime(now);
    if (d === null) return null;
    this.tween = null;
    this.clockD = d;
    this.clockAt = now;
    this.setSpeed(0);
    return d;
  }

  // Run the drawn time again at `speed` from where it stands at real time `now` (Resume). Every vehicle
  // holds where it is drawn until the next update slides it on.
  play(speed, now) {
    const d = this.drawnTime(now);
    this.tween = null;
    this.setSpeed(speed);
    this.clockD = d;
    this.clockAt = now;
    this.clockRate = 1;
    this.offset = null;
    for (const v of this.list) v.checkAt = null;
  }

  // Show the feed at a fixed moment (Pause and the steps), taken at real time `now`. Each vehicle that keeps
  // its trip slides along its shape, forward or back, from where it is drawn to its new position over `ms` of
  // real time, and the drawn time runs to the moment with it. A vehicle whose new position is on the rest of
  // the shape it is drawn on runs along that shape, then takes its new trip; stepping back, one whose drawn
  // position is on the rest of its earlier trip's shape runs back along it. Any other is drawn there at once.
  place(feed, now, ms) {
    const t = Number(feed.header.timestamp);
    const d0 = this.drawnTime(now);
    if (d0 !== null) this.interpolate(now);
    const back = d0 !== null && t < d0;
    const at = { lon: 0, lat: 0, bearing: 0, seg: 0 };
    const next = new Map();
    let skipped = 0;
    for (const e of feed.entity || []) {
      const vp = e.vehicle;
      if (!vp || !vp.position || !vp.trip) continue;
      const trip = this.schedule.trips.get(vp.trip.tripId);
      const shape = trip && this.schedule.shapes.get(trip.shape);
      if (!shape) { skipped++; continue; }
      const id = (vp.vehicle && vp.vehicle.id) || e.id;
      const lon = vp.position.longitude, lat = vp.position.latitude;
      const route = this.schedule.routes.get(trip.route) || this.schedule.routes.get(vp.trip.routeId);
      const old = d0 === null ? null : this.byId.get(id);
      let s, tw = null;
      if (old && old.trip === trip && old.drawShape === shape) {
        s = projectNear(shape, lon, lat, old.drawnS);
        tw = { shape, s0: old.drawnS, s1: s };
      } else {
        s = projectForward(shape, lon, lat, 0);
        const cur = old && old.drawShape;
        if (cur && !back && onRestOfShape(cur, lon, lat, old.drawnS)) {
          tw = { shape: cur, s0: old.drawnS, s1: projectForward(cur, lon, lat, old.drawnS) };
        } else if (cur && back) {
          pointAt(cur, old.drawnS, 0, at);
          if (onRestOfShape(shape, at.lon, at.lat, s)) tw = { shape, s0: projectForward(shape, at.lon, at.lat, s), s1: s };
        }
      }
      const v = old || { id, vmax: 0 };
      Object.assign(v, { trip, shape, route, vp, seg: 0, next: null, feedS: s, feedT: t, checkAt: null, tw });
      if (!tw) { v.drawnS = s; v.drawShape = shape; }
      this.slide(v, t, s, t, s);
      next.set(id, v);
    }
    this.adopt(next, skipped);
    this.tCur = t;
    this.clockD = t;
    this.clockAt = now;
    this.clockRate = 1;
    this.offset = null;
    this.setSpeed(0);
    this.tween = d0 !== null && ms > 0 ? { at: now, ms, d0, d1: t } : null;
    this.updates++;
  }

  slide(v, t0, s0, t1, s1) {
    v.t0 = t0; v.s0 = s0; v.t1 = t1; v.s1 = s1;
  }

  // A vehicle drawn at the end of its trip (or any vehicle after a long gap) takes up its next trip, from
  // that trip's first stop at drawn time d toward the newest position.
  takeNextTrip(v, d, t, snap) {
    const n = v.next;
    Object.assign(v, { trip: n.trip, shape: n.shape, route: n.route, vp: n.vp, feedS: n.feedS, feedT: n.feedT, seg: 0, next: null });
    this.slide(v, d, snap ? n.feedS : n.startS, t, n.feedS);
    if (snap) v.checkAt = null;
  }

  interpolate(now) {
    const d = this.drawnTime(now), out = this.out, list = this.list;
    const f = this.tween && now < this.tween.at + this.tween.ms ? this.tweenAt(now) : null;
    for (let i = 0; i < list.length; i++) {
      const v = list[i];
      let shape = v.shape, s;
      if (f !== null && v.tw) {
        shape = v.tw.shape;
        s = v.tw.s0 + (v.tw.s1 - v.tw.s0) * f;
      } else {
        s = slideAt(v, d);
      }
      v.drawnS = s;
      v.drawShape = shape;
      pointAt(shape, s, shape === v.shape ? v.seg : 0, out);
      if (shape === v.shape) v.seg = out.seg;
      this.positions[i * 2] = out.lon;
      this.positions[i * 2 + 1] = out.lat;
      this.angles[i] = out.bearing;
    }
  }

  // The motion rule, checked on the state drawn at real time `now` against the state the previous check
  // saw (used by the headless check): each vehicle on its shape, between where it was last drawn and its
  // newest position, and no faster than the bound since the last check.
  check(now) {
    this.interpolate(now);
    let maxOff = 0, ahead = 0, behind = 0, fast = 0;
    this.list.forEach((v, i) => {
      maxOff = Math.max(maxOff, distanceToShape(v.drawShape, this.positions[i * 2], this.positions[i * 2 + 1]));
      if (v.drawShape === v.shape && v.drawnS > v.feedS + 1e-6) ahead++;
      if (v.checkAt !== null && v.checkTrip === v.trip && now > v.checkAt) {
        if (v.drawnS < v.checkS - 1e-6) behind++;
        if (v.drawnS - v.checkS > RATE_MAX * this.speed * v.vmax * (now - v.checkAt) / 1000 + 1e-3) fast++;
      }
      v.checkAt = now; v.checkS = v.drawnS; v.checkTrip = v.trip;
    });
    return { vehicles: this.list.length, maxOffShapeM: maxOff, aheadOfLatestUpdate: ahead, behindPreviousDrawn: behind,
      fasterThanBound: fast };
  }

  snapshot() {
    return this.list.map((v, i) => ({ id: v.id, trip: v.trip.id, lon: this.positions[i * 2], lat: this.positions[i * 2 + 1], s: v.drawnS }));
  }
}

// ---------------------------------------------------------------------------------------------
// The feed

let FeedMessage = null;

async function loadDecoder() {
  const proto = await getOk(ASSETS.proto, 'text');
  FeedMessage = protobuf.parse(proto, { keepCase: false }).root.lookupType('transit_realtime.FeedMessage');
}

async function readFeed(query, signal) {
  const r = await fetch(`${PREFIX}/gtfs-rt/vehicle-positions?${query}`, { cache: 'no-store', signal });
  if (!r.ok) {
    let message = `the feed answered ${r.status}`;
    try { const body = await r.json(); if (body.message) message = `The feed says: ${body.message}`; } catch (e) { /* not JSON */ }
    throw new Error(message);
  }
  const msg = FeedMessage.decode(new Uint8Array(await r.arrayBuffer()));
  const feed = FeedMessage.toObject(msg, { longs: Number, enums: String, defaults: false });
  // What produced the response (specs/api/endpoints.md#what-produced-the-response).
  feed.producedBy = { profile: r.headers.get('Null-Island-Profile'), seed: r.headers.get('Null-Island-Seed') };
  return feed;
}

// ---------------------------------------------------------------------------------------------
// The map style, from the world files and the schedule

function labelPoints(world) {
  const features = [];
  const centre = (ring) => {
    let a = 0, x = 0, y = 0;
    for (let i = 0; i < ring.length - 1; i++) {
      const [x0, y0] = ring[i], [x1, y1] = ring[i + 1];
      const c = x0 * y1 - x1 * y0;
      a += c; x += (x0 + x1) * c; y += (y0 + y1) * c;
    }
    return a ? [x / (3 * a), y / (3 * a)] : ring[0];
  };
  for (const f of world.features) {
    const kind = f.id.split('/')[0], p = f.properties;
    if (!['island', 'district', 'water', 'park', 'place'].includes(kind) || !p.name) continue;
    const at = p.label_point || (f.geometry.type === 'Point' ? f.geometry.coordinates : centre(f.geometry.coordinates[0]));
    features.push({ type: 'Feature', properties: { kind, name: p.name }, geometry: { type: 'Point', coordinates: at } });
  }
  return { type: 'FeatureCollection', features };
}

function networkSources(alignments, schedule) {
  const lines = alignments.features.map((f) => {
    const r = schedule.routes.get(f.id) || { mode: 'bus', colour: '#888888', ref: '', name: '' };
    return { type: 'Feature', properties: { id: f.id, mode: r.mode, colour: r.colour, ref: r.ref, name: r.name }, geometry: f.geometry };
  });
  const stations = [], busStops = [];
  for (const s of schedule.stops.values()) {
    const geometry = { type: 'Point', coordinates: [s.lon, s.lat] };
    if (s.type === '1') {
      const mode = s.lines.some((l) => l.mode === 'rail') ? 'rail' : 'subway';
      stations.push({ type: 'Feature', properties: { id: s.id, name: s.name, mode }, geometry });
    } else if (!s.parent) {
      busStops.push({ type: 'Feature', properties: { id: s.id, name: s.name }, geometry });
    }
  }
  const fc = (features) => ({ type: 'FeatureCollection', features });
  return { lines: fc(lines), stations: fc(stations), busStops: fc(busStops) };
}

// The ids of base-map buildings drawn in parts: a part's slug is its building's slug, a hyphen and more
// (specs/world/base-map.md#rules-per-kind).
function withParts(world) {
  const slugs = world.features.filter((f) => f.id.startsWith('building-part/')).map((f) => f.id.slice('building-part/'.length));
  return world.features.filter((f) => f.id.startsWith('building/'))
    .filter((f) => slugs.some((s) => s.startsWith(`${f.id.slice('building/'.length)}-`))).map((f) => f.id);
}

function style(world, alignments, buildings, schedule) {
  const kind = (k) => ['==', ['slice', ['get', 'id'], 0, k.length + 1], `${k}/`];
  const net = networkSources(alignments, schedule);
  const byClass = (primary, secondary, residential) => ['match', ['get', 'highway'], 'primary', primary, 'secondary', secondary, residential];
  return {
    version: 8,
    glyphs: `${location.origin}${ASSETS.glyphs}`,
    sources: {
      world: { type: 'geojson', data: world },
      labels: { type: 'geojson', data: labelPoints(world) },
      lines: { type: 'geojson', data: net.lines },
      stations: { type: 'geojson', data: net.stations },
      busStops: { type: 'geojson', data: net.busStops },
      buildings: { type: 'geojson', data: buildings },
    },
    layers: [
      { id: 'water', type: 'background', paint: { 'background-color': COLOURS.water } },
      { id: 'island', type: 'fill', source: 'world', filter: kind('island'), paint: { 'fill-color': COLOURS.land } },
      { id: 'district', type: 'fill', source: 'world', filter: kind('district'),
        paint: { 'fill-color': ['match', ['get', 'landuse'], 'commercial', COLOURS.commercial, 'industrial', COLOURS.industrial, COLOURS.residential] } },
      { id: 'park', type: 'fill', source: 'world', filter: kind('park'), paint: { 'fill-color': COLOURS.park } },
      { id: 'lake', type: 'fill', source: 'world', filter: kind('water'), paint: { 'fill-color': COLOURS.water } },
      { id: 'road-casing', type: 'line', source: 'world', filter: ['all', kind('road'), ['!=', ['get', 'highway'], 'residential']],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': COLOURS.casing, 'line-width': ['interpolate', ['linear'], ['zoom'], 11, byClass(2.5, 1.6, 0), 16, byClass(15, 11, 0)] } },
      { id: 'road-grid-casing', type: 'line', source: 'world', minzoom: 13.5, filter: ['all', kind('road'), ['==', ['get', 'highway'], 'residential']],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': COLOURS.casing, 'line-width': ['interpolate', ['linear'], ['zoom'], 13.5, 1, 16, 8] } },
      { id: 'road', type: 'line', source: 'world', filter: ['all', kind('road'), ['!=', ['get', 'highway'], 'residential']],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': COLOURS.road, 'line-width': ['interpolate', ['linear'], ['zoom'], 11, byClass(1.6, 1, 0), 16, byClass(12, 8.5, 0)] } },
      { id: 'road-grid', type: 'line', source: 'world', minzoom: 13.5, filter: ['all', kind('road'), ['==', ['get', 'highway'], 'residential']],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': COLOURS.road, 'line-width': ['interpolate', ['linear'], ['zoom'], 13.5, 0.5, 16, 6] } },
      { id: 'bridge', type: 'line', source: 'world', filter: kind('bridge'),
        paint: { 'line-color': '#8a8577', 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 5, 16, 16] } },
      // The network. Subway: thin, light, dashed (underground). Rail: dark with a white dash. Bus: thin solid.
      { id: 'route-subway', type: 'line', source: 'lines', filter: ['==', ['get', 'mode'], 'subway'],
        paint: { 'line-color': ['get', 'colour'], 'line-opacity': 0.7, 'line-dasharray': [2, 1.2],
          'line-width': ['interpolate', ['linear'], ['zoom'], 11, 2, 16, 4] } },
      { id: 'route-bus', type: 'line', source: 'lines', filter: ['==', ['get', 'mode'], 'bus'],
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': ['get', 'colour'], 'line-opacity': 0.85, 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 1.6, 16, 3.5] } },
      { id: 'route-rail', type: 'line', source: 'lines', filter: ['==', ['get', 'mode'], 'rail'],
        layout: { 'line-join': 'round' },
        paint: { 'line-color': ['get', 'colour'], 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 3.5, 16, 7] } },
      { id: 'route-rail-dash', type: 'line', source: 'lines', filter: ['==', ['get', 'mode'], 'rail'],
        paint: { 'line-color': '#ffffff', 'line-dasharray': [3, 3], 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 1.2, 16, 2.5] } },
      // Stations and stops sit on the ground: under the vehicles and the buildings, labels on top.
      { id: 'bus-stops', type: 'circle', source: 'busStops', minzoom: 14.5,
        paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 14.5, 2.5, 17, 5], 'circle-color': '#ffffff',
          'circle-stroke-color': '#555555', 'circle-stroke-width': 1.5, 'circle-pitch-alignment': 'map' } },
      { id: 'stations', type: 'circle', source: 'stations',
        paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 3.5, 16, 8], 'circle-color': '#ffffff',
          'circle-stroke-color': '#2b2b2b', 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 11, 1.5, 16, 2.5] } },
      // Vehicles are drawn here by deck.gl, below the buildings.
      { id: 'buildings', type: 'fill-extrusion', source: 'buildings', minzoom: 12,
        paint: { 'fill-extrusion-color': COLOURS.building, 'fill-extrusion-height': ['get', 'height'], 'fill-extrusion-opacity': 0.9 } },
      // Base-map buildings, one layer, solid: a building with parts is drawn by its parts alone, each from
      // its min_height to its height, in its building:colour if it has one.
      { id: 'buildings-world', type: 'fill-extrusion', source: 'world',
        filter: ['any', kind('building-part'), ['all', kind('building'), ['!', ['in', ['get', 'id'], ['literal', withParts(world)]]]]],
        paint: { 'fill-extrusion-color': ['coalesce', ['get', 'building:colour'], COLOURS.building], 'fill-extrusion-opacity': 1,
          'fill-extrusion-base': ['to-number', ['coalesce', ['get', 'min_height'], 0]],
          'fill-extrusion-height': ['to-number', ['coalesce', ['get', 'height'], ['*', 3, ['to-number', ['get', 'building:levels']]]]] } },
      { id: 'label-road', type: 'symbol', source: 'world', minzoom: 15, filter: kind('road'),
        layout: { 'symbol-placement': 'line', 'text-field': ['get', 'name'], 'text-font': FONT, 'text-size': 11 },
        paint: { 'text-color': '#4a4a4a', 'text-halo-color': COLOURS.halo, 'text-halo-width': 1.5 } },
      { id: 'label-bus-stop', type: 'symbol', source: 'busStops', minzoom: 16.5,
        layout: { 'text-field': ['get', 'name'], 'text-font': FONT, 'text-size': 11, 'text-anchor': 'left', 'text-offset': [0.7, 0], 'text-optional': true },
        paint: { 'text-color': '#3d3d3d', 'text-halo-color': COLOURS.halo, 'text-halo-width': 1.5 } },
      { id: 'label-park', type: 'symbol', source: 'labels', minzoom: 13, filter: ['==', ['get', 'kind'], 'park'],
        layout: { 'text-field': ['get', 'name'], 'text-font': FONT, 'text-size': 12 },
        paint: { 'text-color': '#2f5d1e', 'text-halo-color': COLOURS.halo, 'text-halo-width': 1.5 } },
      { id: 'label-district', type: 'symbol', source: 'labels', minzoom: 11.5, filter: ['==', ['get', 'kind'], 'district'],
        layout: { 'text-field': ['upcase', ['get', 'name']], 'text-font': FONT_BOLD, 'text-size': 12, 'text-letter-spacing': 0.12 },
        paint: { 'text-color': '#5a5246', 'text-halo-color': COLOURS.halo, 'text-halo-width': 1.5 } },
      { id: 'label-island', type: 'symbol', source: 'labels', maxzoom: 11.5, filter: ['==', ['get', 'kind'], 'island'],
        layout: { 'text-field': ['get', 'name'], 'text-font': FONT_BOLD, 'text-size': 15 },
        paint: { 'text-color': COLOURS.label, 'text-halo-color': COLOURS.halo, 'text-halo-width': 2 } },
      // Water names sit above the district names in the stack so they win a collision,
      // and are drawn dark with a solid halo: pale blue text on blue water was hard to see.
      { id: 'label-water', type: 'symbol', source: 'labels', filter: ['in', ['get', 'kind'], ['literal', ['water', 'place']]],
        layout: { 'text-field': ['get', 'name'], 'text-font': FONT_BOLD, 'text-size': ['interpolate', ['linear'], ['zoom'], 10, 12, 14, 15],
          'text-letter-spacing': 0.08, 'text-padding': 1 },
        paint: { 'text-color': COLOURS.waterLabel, 'text-halo-color': COLOURS.halo, 'text-halo-width': 1.8 } },
      { id: 'label-station', type: 'symbol', source: 'stations', minzoom: 11.8,
        layout: { 'text-field': ['get', 'name'], 'text-font': FONT_BOLD, 'text-size': ['interpolate', ['linear'], ['zoom'], 12, 11, 16, 14],
          'text-anchor': 'top', 'text-offset': [0, 0.7], 'text-optional': true },
        paint: { 'text-color': COLOURS.label, 'text-halo-color': COLOURS.halo, 'text-halo-width': 2 } },
    ],
  };
}

// ---------------------------------------------------------------------------------------------
// Vehicle layer: deck.gl IconLayer interleaved in MapLibre, below the buildings, positions
// interpolated on the CPU each frame (specs/screens/map-viewer.md#vehicle-layer)

function markerAtlas() {
  const modes = Object.keys(MARKERS);
  const c = document.createElement('canvas');
  c.width = 64 * modes.length * 2;
  c.height = 64;
  const g = c.getContext('2d');
  const mapping = {};
  modes.forEach((mode, k) => {
    for (const [j, halo] of [[0, false], [1, true]]) {
      const x0 = (k * 2 + j) * 64;
      g.save();
      g.translate(x0 + 32, 32);
      g.scale(halo ? 0.8 : 0.66, halo ? 0.8 : 0.66);
      g.translate(-32, -32);
      g.fillStyle = '#ffffff';
      g.strokeStyle = '#ffffff';
      g.lineJoin = 'round';
      g.lineWidth = 12;
      for (const poly of MARKERS[mode]) {
        g.beginPath();
        poly.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
        g.closePath();
        g.fill();
        if (halo) g.stroke();
      }
      g.restore();
      mapping[halo ? `${mode}-halo` : mode] = { x: x0, y: 0, width: 64, height: 64, mask: true };
    }
  });
  return { atlas: c.toDataURL(), mapping };
}

function markerSvg(mode, colour) {
  const polys = MARKERS[mode].map((p) => `<polygon points="${p.map((q) => q.join(',')).join(' ')}" fill="${colour}" stroke="#fff" stroke-width="6" paint-order="stroke" stroke-linejoin="round"/>`).join('');
  return `<svg width="16" height="16" viewBox="0 0 64 64" aria-hidden="true">${polys}</svg>`;
}

class VehicleLayer {
  constructor(map, fleet) {
    this.map = map;
    this.fleet = fleet;
    this.frameNo = 0;
    this.version = 0;
    const { atlas, mapping } = markerAtlas();
    this.atlas = atlas;
    this.mapping = mapping;
    this.overlay = new deck.MapboxOverlay({ interleaved: true, layers: [] });
    map.addControl(this.overlay);
  }

  frame(now) {
    const f = this.fleet;
    f.interpolate(now);
    this.frameNo++;
    if (f.updates !== this.version) this.version = f.updates;
    const n = f.list.length;
    const pos = f.positions, ang = f.angles, col = f.colors, size = f.sizes, list = f.list;
    // Markers grow as the camera comes closer, up to two and a half times their size at the whole island.
    const sizeScale = Math.min(2.5, Math.max(1, 2 ** ((this.map.getZoom() - 12.5) * 0.45)));
    const common = {
      data: { length: n }, iconAtlas: this.atlas, iconMapping: this.mapping, billboard: false, sizeUnits: 'pixels', sizeScale,
      beforeId: 'buildings',
      getPosition: (d, { index, target }) => { target[0] = pos[index * 2]; target[1] = pos[index * 2 + 1]; target[2] = 0; return target; },
      getAngle: (d, { index }) => -ang[index],
      getSize: (d, { index }) => size[index],
      updateTriggers: { getPosition: this.frameNo, getAngle: this.frameNo, getSize: this.version, getIcon: this.version, getColor: this.version },
    };
    this.overlay.setProps({ layers: [
      new deck.IconLayer({ ...common, id: 'vehicle-halos', getIcon: (d, { index }) => `${list[index].route ? list[index].route.mode : 'bus'}-halo`,
        getColor: [255, 255, 255, 255] }),
      new deck.IconLayer({ ...common, id: 'vehicles', pickable: true,
        getIcon: (d, { index }) => (list[index].route ? list[index].route.mode : 'bus'),
        getColor: (d, { index, target }) => { for (let k = 0; k < 4; k++) target[k] = col[index * 4 + k]; return target; } }),
    ] });
  }

  pick(point) {
    const info = this.overlay.pickObject({ x: point.x, y: point.y, radius: 6, layerIds: ['vehicles'] });
    return info && info.index >= 0 ? this.fleet.list[info.index] : null;
  }
}

// ---------------------------------------------------------------------------------------------
// Panel: clock, status, time form, legend, details

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function clockText(t) {
  const d = new Date(Math.floor(t) * 1000);
  const iso = d.toISOString();
  return `${WEEKDAYS[d.getUTCDay()]} ${iso.slice(0, 10)} ${iso.slice(11, 19)} UTC`;
}

function speedText() {
  return T.playing ? `${T.speed}x` : 'paused';
}

// ---------------------------------------------------------------------------------------------
// Time controls: step back, pause and resume, step forward, copy link
// (specs/screens/map-viewer.md#time-controls)

const HOLD_MS = 400, REPEAT_MS = 250;   // a held step button or key: first repeat, then every

const T = {
  playing: !FIXED,
  speed: RESUME,        // the speed while playing, and the speed Resume plays at
  moment: null,         // the paused moment, Unix seconds on the feed's step
  anchor: null,         // the feed's clock after a Resume: { at, speed, from }
  gen: 0,               // bumped to stop a polling loop
  seq: 0,               // the newest fixed-moment read; older answers are ignored
  abort: null,
  pending: false,       // a fixed-moment read is in flight
  hold: null,
  resumeTimer: null,
};

function stepText(seconds) {
  return seconds % 60 === 0 ? `±${seconds / 60} min` : `±${seconds} s`;
}

// The address of what is on screen: paused, the moment and the speed to resume at; playing, the moment
// Resume was pressed and the speed. Keeps the path, profile, seed and camera.
function sessionPath() {
  const parts = T.playing
    ? [`at=${isoSecond(T.anchor.at)}`, `speed=${T.speed}`]
    : [`at=${isoSecond(T.moment)}`, ...(T.speed !== 1 ? [`resume=${T.speed}`] : [])];
  for (const name of KEEP) if (QS.has(name)) parts.push(`${name}=${encodeURIComponent(QS.get(name))}`);
  return `${location.pathname}?${parts.join('&')}${location.hash}`;
}

function writeAddress() {
  history.replaceState(history.state, '', sessionPath());
}

// The link Copy link copies: the full address of the paused moment. Null while playing.
function momentLink() {
  return T.playing || T.moment === null ? null : `${location.origin}${sessionPath()}`;
}

let flashTimer = null;
function flash(text) {
  const el = $('flash');
  el.textContent = text;
  $('status-line').classList.add('flashing');
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { $('status-line').classList.remove('flashing'); el.textContent = ''; }, 2000);
}

function renderTime(state) {
  const ready = Boolean(state.fleet && state.fleet.tCur !== null) && (T.playing || T.moment !== null);
  const range = state.schedule ? state.schedule.range : [-Infinity, Infinity];
  const step = stepS(T.speed);
  const pp = $('play-pause');
  pp.setAttribute('aria-pressed', String(!T.playing));
  pp.title = T.playing ? 'Pause (Space)' : 'Resume (Space)';
  pp.disabled = !ready;
  $('step-back').disabled = !ready || (!T.playing && T.moment - step < range[0]);
  $('step-forward').disabled = !ready || (!T.playing && T.moment + step > range[1]);
  $('copy-link').disabled = !ready || T.playing;
  $('step-size').textContent = stepText(step);
  if (T.playing) $('link-box').hidden = true;
  if (state.report) setStatus(state.report);
}

function setStatus(r) {
  const s = $('status');
  s.textContent = (r.n ? `${r.n} vehicle${r.n === 1 ? '' : 's'} in service` : 'No vehicles in service at this time')
    + ` · ${speedText()}${r.produced}`;
}

// Read the feed at a fixed moment and show it, sliding every vehicle there. One request per call; a newer
// call cancels this one, and an answer that arrives after a newer call is ignored.
async function showMoment(state, t) {
  writeAddress();
  if (T.abort) T.abort.abort();
  const ctl = new AbortController(), seq = ++T.seq;
  T.abort = ctl;
  T.pending = true;
  try {
    const feed = await readFeed(feedQuery({ at: t }), ctl.signal);
    if (seq !== T.seq || T.playing) return;
    state.fleet.place(feed, performance.now(), SLIDE_MS);
    report(state, feed);
  } catch (e) {
    if (seq !== T.seq || T.playing || e.name === 'AbortError') return;
    // The service refused the moment: stay on the moment shown.
    T.moment = Math.floor(state.fleet.drawnTime(performance.now()) / STEP_S) * STEP_S;
    writeAddress();
    fail(String(e.message || e));
  } finally {
    if (seq === T.seq) { T.pending = false; T.abort = null; }
    renderTime(state);
  }
}

function pause(state) {
  if (!T.playing || !state.fleet || state.fleet.tCur === null) return;
  T.playing = false;
  T.gen++;
  const d = state.fleet.freeze(performance.now());
  const range = state.schedule.range;
  T.moment = Math.min(range[1], Math.max(range[0], Math.floor(d / STEP_S) * STEP_S));
  renderTime(state);
  showMoment(state, T.moment);
}

function resume(state) {
  if (T.playing || T.moment === null || !state.fleet) return;
  // Let a step's slide finish, so nothing jumps.
  const left = state.fleet.tweenLeft(performance.now());
  clearTimeout(T.resumeTimer);
  if (left > 0) { T.resumeTimer = setTimeout(() => resume(state), left + 1); return; }
  if (T.abort) T.abort.abort();
  T.seq++;
  T.pending = false;
  T.playing = true;
  T.anchor = { at: T.moment, speed: T.speed, from: new Date() };
  state.fleet.play(T.speed, performance.now());
  writeAddress();
  renderTime(state);
  startPolling(state);
}

function toggle(state) {
  if (T.playing) pause(state); else resume(state);
}

function step(state, dir) {
  if (!state.fleet || state.fleet.tCur === null) return;
  clearTimeout(T.resumeTimer);
  if (T.playing) pause(state);
  if (T.moment === null) return;
  const to = T.moment + dir * stepS(T.speed);
  const range = state.schedule.range;
  if (to < range[0] || to > range[1]) return;
  T.moment = to;
  renderTime(state);
  showMoment(state, to);
}

function hold(state, dir) {
  release();
  step(state, dir);
  T.hold = setTimeout(() => { T.hold = setInterval(() => step(state, dir), REPEAT_MS); }, HOLD_MS);
}

function release() {
  clearTimeout(T.hold);
  clearInterval(T.hold);
  T.hold = null;
}

async function copyLink() {
  const url = momentLink();
  if (!url) return;
  if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
    try {
      await navigator.clipboard.writeText(url);
      flash('Link copied');
      return;
    } catch (e) { /* refused: fall back to a field */ }
  }
  const field = $('link-field');
  $('link-box').hidden = false;
  field.value = url;
  field.focus();
  field.select();
  let copied = false;
  try { copied = document.execCommand('copy'); } catch (e) { copied = false; }
  flash(copied ? 'Link copied' : 'Copy the selected link');
}

function setupTimeControls(state) {
  $('play-pause').onclick = () => toggle(state);
  $('copy-link').onclick = () => copyLink();
  for (const [id, dir] of [['step-back', -1], ['step-forward', 1]]) {
    const b = $(id);
    let pressed = false;   // a pointer press already stepped; its click must not step again
    b.addEventListener('pointerdown', (e) => {
      if (b.disabled || e.button !== 0) return;
      pressed = true;
      hold(state, dir);
    });
    for (const ev of ['pointerup', 'pointerleave', 'pointercancel']) b.addEventListener(ev, release);
    b.addEventListener('contextmenu', (e) => e.preventDefault());
    b.addEventListener('click', () => {
      if (pressed) { pressed = false; return; }
      step(state, dir);
    });
  }
  // Keys: Space pauses and resumes; comma and full stop step; the arrows step only on the bar, since the map
  // pans with them. Never while typing in a form field, and Space keeps its meaning on other buttons.
  let held = null;
  addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const el = e.target instanceof Element ? e.target : null;
    const tag = el ? el.tagName : '';
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || (el && el.isContentEditable)) return;
    const onBar = Boolean(el && el.closest('#transport'));
    let dir = 0;
    if (e.key === ',') dir = -1;
    else if (e.key === '.') dir = 1;
    else if (onBar && e.key === 'ArrowLeft') dir = -1;
    else if (onBar && e.key === 'ArrowRight') dir = 1;
    if (dir) {
      e.preventDefault();
      if (e.repeat) return;   // the hold timer repeats, at its own pace
      held = e.key;
      hold(state, dir);
      return;
    }
    if (e.key === ' ' && !e.repeat && tag !== 'BUTTON' && tag !== 'A' && tag !== 'SUMMARY') {
      e.preventDefault();
      toggle(state);
    }
  });
  addEventListener('keyup', (e) => { if (e.key === held) { held = null; release(); } });
  addEventListener('blur', () => { held = null; release(); });
  renderTime(state);
}

function setupTimeForm(state) {
  const form = $('time-form'), toggle = $('time-toggle');
  toggle.onclick = () => {
    const open = form.hidden;
    form.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    if (open) {
      const t = state.fleet && state.fleet.drawnTime(performance.now());
      const d = new Date((t === null || t === undefined ? Date.now() / 1000 : t) * 1000).toISOString();
      $('time-date').value = d.slice(0, 10);
      $('time-time').value = d.slice(11, 16);
      const speed = T.playing ? T.speed : 0;
      $('time-speed').value = [...$('time-speed').options].some((o) => Number(o.value) === speed) ? String(speed) : '1';
    }
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    const q = new URLSearchParams({ at: `${$('time-date').value}T${$('time-time').value}:00Z` });
    if ($('time-speed').value !== '0') q.set('speed', $('time-speed').value);
    for (const name of KEEP) if (QS.has(name)) q.set(name, QS.get(name));
    location.assign(`${location.pathname}?${q}${location.hash}`);
  };
  $('time-now').onclick = () => {
    const q = new URLSearchParams();
    for (const name of KEEP) if (QS.has(name)) q.set(name, QS.get(name));
    location.assign(`${location.pathname}${q.toString() ? `?${q}` : ''}${location.hash}`);
  };
}

function setupLegend(schedule) {
  const toggle = $('legend-toggle'), legend = $('legend');
  const groups = { subway: [], rail: [], bus: [] };
  for (const r of schedule.routes.values()) (groups[r.mode] || groups.bus).push(r);
  const order = (a, b) => (Number(a.ref) - Number(b.ref)) || a.ref.localeCompare(b.ref);
  let html = '';
  for (const mode of ['subway', 'rail', 'bus']) {
    if (!groups[mode].length) continue;
    html += `<h2>${markerSvg(mode, mode === 'rail' ? '#2b2b2b' : '#666666')}${MODE_NAMES[mode]}</h2><ul>`;
    for (const r of groups[mode].sort(order)) {
      html += `<li><span class="swatch ${mode}" style="border-top-color:${esc(r.colour)}"></span><span class="ref">${esc(r.ref)}</span>${esc(r.name)}</li>`;
    }
    html += '</ul>';
  }
  html += '<div class="stops"><span class="dot"></span> station &nbsp; <span class="dot small"></span> bus stop (zoom in)</div>';
  html += '<div class="stops">Subway lines are dashed: they run underground. Markers point the way each vehicle is going.</div>';
  legend.innerHTML = html;
  const wide = matchMedia('(min-width: 900px) and (min-height: 700px)').matches;
  legend.hidden = !wide;
  toggle.setAttribute('aria-expanded', String(wide));
  toggle.onclick = () => {
    legend.hidden = !legend.hidden;
    toggle.setAttribute('aria-expanded', String(!legend.hidden));
  };
}

const STATUS_TEXT = { STOPPED_AT: 'Stopped at', IN_TRANSIT_TO: 'In transit to', INCOMING_AT: 'Arriving at' };

function vehicleDetails(v, schedule) {
  const vp = v.vp, r = v.route;
  const stop = schedule.stops.get(vp.stopId);
  const stopName = stop ? stop.name : vp.stopId;
  const label = (vp.vehicle && vp.vehicle.label) || v.id;
  return `<h2>${esc(label)}</h2>`
    + (r ? `<div><span class="badge" style="background:${esc(r.colour)}">${esc(r.ref)}</span>${esc(MODE_NAMES[r.mode])}, ${esc(r.name)}</div>` : '')
    + (v.trip.headsign ? `<div>To ${esc(v.trip.headsign)}</div>` : '')
    + (stopName ? `<div>${esc(STATUS_TEXT[vp.currentStatus] || 'Next')} ${esc(stopName)}</div>` : '')
    + `<div class="muted">vehicle ${esc(v.id)}<br>trip ${esc(v.trip.id)}</div>`;
}

function stopDetails(props, schedule) {
  const s = schedule.stops.get(props.id);
  const lines = s ? s.lines.map((l) => `<span class="badge" style="background:${esc(l.colour)}">${esc(l.ref)}</span>`).join('') : '';
  return `<h2>${esc(props.name)}</h2>`
    + (lines ? `<div>${lines} ${esc(s.lines.map((l) => l.name).join(', '))}</div>` : '<div>Bus stop</div>')
    + `<div class="muted">${esc(props.id)}</div>`;
}

function setupDetails(state) {
  const box = $('details'), body = $('details-body');
  let pinned = false;
  const show = (html) => { body.innerHTML = html; box.hidden = false; };
  const hide = () => { box.hidden = true; pinned = false; };
  $('details-close').onclick = hide;
  const find = (point) => {
    const v = state.vehicles.pick(point);
    if (v) return vehicleDetails(v, state.schedule);
    const box2 = [[point.x - 6, point.y - 6], [point.x + 6, point.y + 6]];
    const hits = state.map.queryRenderedFeatures(box2, { layers: ['stations', 'bus-stops'] });
    return hits.length ? stopDetails(hits[0].properties, state.schedule) : null;
  };
  state.map.on('click', (e) => {
    const html = find(e.point);
    if (html) { show(html); pinned = true; } else hide();
  });
  state.map.on('mousemove', (e) => {
    if (pinned) return;
    const html = find(e.point);
    state.map.getCanvas().style.cursor = html ? 'pointer' : '';
    if (html) show(html); else box.hidden = true;
  });
}

// ---------------------------------------------------------------------------------------------
// The page

function defaultCamera(map) {
  // The whole island, tilted. On a wide screen the panel sits on the left, so leave room for it.
  const wide = innerWidth >= 900;
  map.fitBounds([[-0.053, -0.05], [0.055, 0.052]], { padding: { top: wide ? 40 : 150, bottom: 40, left: wide ? 300 : 12, right: wide ? 60 : 12 }, animate: false });
  // Tilting shrinks the far half and grows the near one; a tall screen has room to come closer.
  map.jumpTo({ pitch: PITCH, bearing: 0, zoom: map.getZoom() + (innerWidth > innerHeight ? 0.15 : 0.3) });
}

// What the status line and the headless check read after an update or a fixed moment is shown.
function report(state, feed) {
  state.feedCount = (feed.entity || []).length;
  window.__viewer.updates = state.fleet.updates;
  window.__viewer.feedCount = state.feedCount;
  window.__viewer.tCur = state.fleet.tCur;
  const p = feed.producedBy;
  window.__viewer.producedBy = p;
  $('status').classList.remove('error');
  state.report = { n: state.fleet.list.length, produced: p.profile ? ` · profile ${p.profile}, seed ${p.seed}` : '' };
  setStatus(state.report);
  if (state.fleet.skipped) fail(`${state.fleet.skipped} vehicles name a trip the schedule does not have`);
}

async function poll(state, gen) {
  try {
    const feed = await readFeed(feedQuery(T.anchor));
    if (gen !== T.gen) return;
    state.fleet.ingest(feed, performance.now());
    if (!T.playing && T.moment === null) T.moment = state.fleet.tCur;   // loaded on a fixed moment
    report(state, feed);
    renderTime(state);
  } catch (e) {
    if (gen === T.gen) fail(String(e.message || e));
  }
}

function startPolling(state) {
  const gen = ++T.gen;
  if (!T.playing) { poll(state, gen); return; }
  // Polls on a fixed cadence from the start. After a slow response it skips the polls it missed and waits
  // for the next one on the cadence, rather than sending them back to back. Stops when paused.
  const ms = pollMs(T.speed);
  const start = performance.now();
  let k = 0;
  const next = async () => {
    if (gen !== T.gen) return;
    await poll(state, gen);
    if (gen !== T.gen) return;
    k = Math.max(k + 1, Math.ceil((performance.now() - start) / ms));
    setTimeout(next, Math.max(0, start + k * ms - performance.now()));
  };
  next();
}

function loop(state) {
  let last = performance.now(), clockShown = '';
  const frame = (now) => {
    state.vehicles.frame(now);
    const t = state.fleet.drawnTime(now);
    if (t !== null) {
      const text = clockText(t);
      if (text !== clockShown) { $('clock').textContent = text; clockShown = text; }
    }
    const ms = window.__viewer.frameMs;
    ms.push(now - last);
    if (ms.length > 600) ms.shift();
    last = now;
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

async function main() {
  addEventListener('error', (e) => window.__viewer.errors.push(String(e.message)));
  if (typeof maplibregl === 'undefined' || typeof deck === 'undefined' || typeof protobuf === 'undefined' || typeof fflate === 'undefined') {
    fail("The viewer's libraries are not installed on this server. Run null-island viewer-assets, then restart null-island serve.");
    $('clock').textContent = '';
    return;
  }
  const state = { map: null, schedule: null, fleet: null, vehicles: null, feedCount: null };
  window.__viewer.state = state;
  window.__viewer.time = T;
  window.__viewer.link = momentLink;
  window.__viewer.stepS = () => stepS(T.speed);
  setupTimeForm(state);
  const [world, alignments, buildings, zip] = await Promise.all([
    getOk('/world/map.geojson', 'json'), getOk('/world/alignments.geojson', 'json'),
    getOk(ASSETS.buildings, 'json'), getOk('/gtfs/schedule.zip'), loadDecoder()]);
  state.schedule = readSchedule(zip);
  $('note-buildings').hidden = !buildings.features.some((f) => f.properties && f.properties.provisional);
  setupLegend(state.schedule);
  state.map = new maplibregl.Map({
    container: 'map', style: style(world, alignments, buildings, state.schedule), hash: true,
    center: [0, 0], zoom: 12, pitch: PITCH, maxPitch: 70, attributionControl: false,
    maxBounds: [[-0.2, -0.2], [0.2, 0.2]], minZoom: 10,
  });
  state.map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'top-right');
  await new Promise((resolve) => state.map.once('load', resolve));
  if (!HAD_HASH) defaultCamera(state.map);
  state.fleet = new Fleet(state.schedule);
  state.vehicles = new VehicleLayer(state.map, state.fleet);
  setupDetails(state);
  setupTimeControls(state);
  $('status').textContent = 'Reading the feed';
  startPolling(state);
  loop(state);
  window.__viewer.ready = true;
}

main().catch((e) => {
  fail(`The viewer failed to start: ${e.message || e}`);
  console.error(e);
});
