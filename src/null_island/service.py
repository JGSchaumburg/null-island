"""The HTTP service of specs/api/endpoints.md: a thin Starlette app over null_island.realtime.

    from null_island import service
    app = service.create_app()          # builds everything from the world at the repo root
    # null-island serve runs it with uvicorn

The app reads the world once, when it is created, and holds only what it built from it. A request
reads the wall clock at most once (`clock`, injectable for tests), turns its parameters into the
effective time `t`, the profile and the seed with resolve_time, and asks the pure function
realtime.feed for the bytes. The profile comes from the query, the /p/<profile> path prefix or the
null-island-profile cookie, in that order (specs/api/endpoints.md#choosing-the-profile).
"""
import calendar
import datetime
import functools
import gzip
import re
import time
import urllib.parse
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from importlib import metadata

from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Route

from . import gtfs, profiles, realtime, schedule, streets, tods, validate, viewer, world

PROTOBUF = "application/x-protobuf"
GEOJSON = "application/geo+json"
FIXED_MAX_AGE = 86400
FILE_MAX_AGE = 300
SPEED_MAX = 1000
TIME_PARAMS = ("at", "from", "speed", "profile", "seed", "format", "non_revenue")
VERSION_PARAMS = ("profile", "seed")
COOKIE = "null-island-profile"
PREFIX = "/p/{profile}"
EXPOSED = b"ETag, Null-Island-Profile, Null-Island-Profile-Source, Null-Island-Seed"
UNIX = re.compile(r"-?[0-9]+")
DECIMAL = re.compile(r"[0-9]+(\.[0-9]+)?")
INTEGER = re.compile(r"[0-9]+")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TODS_PARAMS = ("date",)


def service_version():
    try:
        return metadata.version("null-island")
    except metadata.PackageNotFoundError:
        return "unknown"


class BadParameter(Exception):
    def __init__(self, parameter, message, source=None):
        super().__init__(message)
        self.parameter, self.message, self.source = parameter, message, source

    def body(self):
        b = {"error": "bad_parameter", "parameter": self.parameter}
        if self.source:
            b["source"] = self.source
        b["message"] = self.message
        return b


class UnknownFactor(Exception):
    def __init__(self, name, source, factors=None):
        super().__init__(name)
        self.name, self.source = name, source
        self.factors = profiles.FACTORS if factors is None else factors

    def body(self):
        return {"error": "unknown_factor", "parameter": "profile", "source": self.source, "name": self.name,
                "message": f"no profile or factor named {self.name}",
                "profiles": sorted(profiles.NAMED), "factors": sorted(self.factors)}


@dataclass(frozen=True)
class Resolved:
    t: int                  # the effective time
    profile: profiles.Profile
    source: str             # where the profile came from: query, path, cookie or default
    seed: int
    fmt: str                # "pb" or "json"
    non_revenue: bool       # the non-revenue flag (specs/api/endpoints.md#the-non-revenue-flag)
    fixed: bool             # True when t does not depend on the clock
    max_age: int


def parse_instant(name, value):
    """An ISO 8601 instant with Z or an offset, or whole Unix seconds, as exact seconds since the epoch."""
    if UNIX.fullmatch(value):
        return Fraction(int(value))
    try:
        d = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise BadParameter(name, f"{name} must be an ISO 8601 instant with Z or an offset, or whole Unix seconds")
    if d.tzinfo is None or d.utcoffset() is None:
        raise BadParameter(name, f"{name} must carry Z or an offset")
    u = d.astimezone(datetime.timezone.utc)
    return Fraction(calendar.timegm(u.timetuple())) + Fraction(u.microsecond, 1_000_000)


def collect(params, names):
    """The parameters of interest from a list of (name, value) pairs; one given twice is a 400."""
    given = {}
    for name, value in params:
        if name in names:
            if name in given:
                raise BadParameter(name, f"{name} is given more than once")
            given[name] = value
    return given


def resolve_profile(given, prefix=None, cookie=None, factors=None):
    """The profile and the seed, and where the profile came from (specs/api/endpoints.md#choosing-the-profile).

    given holds the query's profile and seed, if any; prefix is the /p/<profile> segment, percent-decoded;
    cookie is the raw value of the null-island-profile cookie. factors is what a profile may name: the rule
    factors and the world's disruption records (realtime.Model.factors). Raises BadParameter or UnknownFactor.
    """
    if "profile" in given and prefix is not None:
        raise BadParameter("profile", "give the profile in the path or in the query, not both", "path")
    if "profile" in given:
        text, source = given["profile"], "query"
    elif prefix is not None:
        text, source = prefix, "path"
    elif cookie is not None:
        text, source = urllib.parse.unquote(cookie), "cookie"
    else:
        text, source = None, "default"
    if text is None:
        profile = profiles.default()
    else:
        try:
            profile = profiles.parse(text, factors)
        except profiles.BadProfile as e:
            raise BadParameter("profile", str(e), source)
        except profiles.UnknownName as e:
            raise UnknownFactor(e.name, source, factors)
    if "seed" in given:
        v = given["seed"]
        if not INTEGER.fullmatch(v) or int(v) > profiles.SEED_MAX:
            raise BadParameter("seed", f"seed must be an integer from 0 to {profiles.SEED_MAX}")
        seed = int(v)
    else:
        seed = profile.pinned_seed
    return profile, source, seed


def resolve_time(params, now_ns, model, prefix=None, cookie=None):
    """Turn a request's parameters into the effective time and the rest (specs/api/endpoints.md#time-parameters).

    params is a list of (name, value) pairs. now_ns is the wall clock in nanoseconds since the epoch; it is
    the only place the clock enters. prefix and cookie are as in resolve_profile. Raises BadParameter or
    UnknownFactor.
    """
    given = collect(params, TIME_PARAMS)

    at = parse_instant("at", given["at"]) if "at" in given else None
    frm = parse_instant("from", given["from"]) if "from" in given else None
    speed = None
    if "speed" in given:
        v = given["speed"]
        try:
            speed = Fraction(Decimal(v)) if DECIMAL.fullmatch(v) else None
        except InvalidOperation:
            speed = None
        if speed is None or speed > SPEED_MAX:
            raise BadParameter("speed", f"speed must be a decimal from 0 to {SPEED_MAX}")
        if frm is None:
            raise BadParameter("from", "from is required when speed is given")
    elif frm is not None:
        raise BadParameter("from", "from is only used with speed")

    profile, source, seed = resolve_profile(given, prefix, cookie, getattr(model, "factors", None))
    fmt = given.get("format", "pb")
    if fmt not in ("pb", "json"):
        raise BadParameter("format", "format must be json, or absent for protobuf")
    flag = given.get("non_revenue", "0")
    if flag not in ("0", "1"):
        raise BadParameter("non_revenue", "non_revenue must be 1 to add vehicles out of service, or 0 or absent")

    now = Fraction(now_ns, 1_000_000_000)
    if speed is not None:
        sim = (frm if at is None else at) + speed * (now - frm)
        fixed = speed == 0
    elif at is not None:
        sim, fixed = at, True
    else:
        sim, speed, fixed = now, Fraction(1), False
    t = realtime.effective(sim)
    if not model.in_range(t):
        raise BadParameter("at", "the time falls outside the calendar range of the feed")
    if fixed:
        max_age = FIXED_MAX_AGE
    else:
        max_age = max(0, int((t + realtime.STEP - sim) / speed))
    return Resolved(t, profile, source, seed, fmt, flag == "1", fixed, max_age)


def error(status, body, headers=None):
    return JSONResponse(body, status_code=status, headers=headers)


def request_profile(request):
    """The prefix and the cookie of a request, as resolve_profile takes them."""
    return request.path_params.get("profile"), request.cookies.get(COOKIE)


def produced_by(profile, source, seed):
    """The headers that say what produced a profiled response, and Vary when the cookie could matter."""
    h = {"Null-Island-Profile": profile.canonical, "Null-Island-Profile-Source": source,
         "Null-Island-Seed": str(seed)}
    if source in ("cookie", "default"):
        h["Vary"] = "Cookie"
    return h


class Service:
    """Everything the service serves, built from the world once."""

    def __init__(self, root=None, clock=time.time_ns):
        w = world.load(root)
        problems = validate.run(w)
        if problems:
            raise RuntimeError(f"the world has {len(problems)} problems; run null-island validate")
        s = schedule.build(w)
        self.clock = clock
        self.feed_version = gtfs.feed_version(w.root)
        self.service_version = service_version()
        texts = {name: gtfs.csv(name, rows) for name, rows in gtfs.tables(s, self.feed_version).items()}
        self.schedule_zip = gtfs.zip_bytes(texts)
        self.world_files = {}
        for rel in world.GEOJSON_FILES:
            with open(f"{w.root}/{rel}", "rb") as fh:
                self.world_files[rel.split("/", 1)[1]] = fh.read()
        # The street model, derived from the base map (specs/world/streets.md#published).
        self.world_files["streets.geojson"] = streets.build(w).geojson().encode()
        self.model = realtime.Model(s)
        self.feed = functools.lru_cache(maxsize=64)(self._feed)
        self.viewer = viewer.Viewer(w, texts)   # the page at / and its files under /viewer/ (specs/screens/map-viewer.md)
        self._tods = None                       # the TODS export, planned on its first request
        self.tods_zip = functools.lru_cache(maxsize=16)(self._tods_zip)

    def _tods_zip(self, start):
        if self._tods is None:
            self._tods = tods.Export(self.model)
        return self._tods.zip(start)

    def tods_start(self, params):
        """(start date, max-age) of a /gtfs/tods.zip request (specs/api/endpoints.md#the-tods-export). The clock
        is read only without date. Raises BadParameter."""
        given = collect(params, TODS_PARAMS)
        if "date" in given:
            v = given["date"]
            try:
                start = datetime.date.fromisoformat(v) if ISO_DATE.fullmatch(v) else None
            except ValueError:
                start = None
            if start is None:
                raise BadParameter("date", "date must be a date YYYY-MM-DD")
            max_age = FIXED_MAX_AGE
        else:
            now = self.clock() // 1_000_000_000
            start = datetime.date.fromordinal(now // realtime.DAY + realtime.EPOCH)
            max_age = min(FILE_MAX_AGE, realtime.DAY - now % realtime.DAY)
        if not self.model.first_day <= start.toordinal() <= self.model.last_day:
            raise BadParameter("date", "the date falls outside the calendar range of the feed")
        return start, max_age

    def _feed(self, name, t, profile, seed, fmt, non_revenue=False):
        return realtime.feed(self.model, name, t, profiles.parse(profile, self.model.factors), seed, fmt,
                             non_revenue)

    # -- handlers

    def file_response(self, body, media_type):
        return Response(body, media_type=media_type, headers={
            "ETag": f'"{self.feed_version}"', "Cache-Control": f"public, max-age={FILE_MAX_AGE}"})

    def check_prefix(self, request):
        """Under /p/<profile>, the schedule and world files check the profile and otherwise ignore it."""
        prefix = request.path_params.get("profile")
        if prefix is not None:
            resolve_profile({}, prefix, factors=self.model.factors)

    async def schedule_zip_handler(self, request):
        try:
            self.check_prefix(request)
        except (BadParameter, UnknownFactor) as e:
            return error(400, e.body())
        return self.file_response(self.schedule_zip, "application/zip")

    async def tods_zip_handler(self, request):
        try:
            self.check_prefix(request)
            start, max_age = self.tods_start(request.query_params.multi_items())
        except (BadParameter, UnknownFactor) as e:
            return error(400, e.body())
        etag = f'"{self.feed_version}-{self.service_version}-tods-{start.strftime("%Y%m%d")}"'
        return Response(self.tods_zip(start), media_type="application/zip",
                        headers={"ETag": etag, "Cache-Control": f"public, max-age={max_age}"})

    async def world_handler(self, request):
        body = self.world_files.get(request.path_params["name"])
        if body is None:
            return error(404, {"error": "not_found"})
        try:
            self.check_prefix(request)
        except (BadParameter, UnknownFactor) as e:
            return error(400, e.body())
        return self.file_response(body, GEOJSON)

    async def realtime_handler(self, request):
        name = request.url.path.rsplit("/", 1)[1]
        try:
            r = resolve_time(request.query_params.multi_items(), self.clock(), self.model, *request_profile(request))
        except (BadParameter, UnknownFactor) as e:
            return error(400, e.body())
        # The flag changes only VehiclePositions: the other feeds share their cache and ETag without it.
        flagged = r.non_revenue and name == "vehicle-positions"
        body = self.feed(name, r.t, r.profile.canonical, r.seed, r.fmt, flagged)
        visibility = "private" if r.source == "cookie" else "public"
        headers = {"Cache-Control": f"{visibility}, max-age={r.max_age}", **produced_by(r.profile, r.source, r.seed)}
        if r.fixed:
            headers["ETag"] = (f'"{self.feed_version}-{self.service_version}-{name}-{r.profile.canonical}-{r.seed}'
                               f'-{r.fmt}{"-non_revenue" if flagged else ""}-{r.t}"')
        return Response(body, media_type="application/json" if r.fmt == "json" else PROTOBUF, headers=headers)

    async def version_handler(self, request):
        try:
            given = collect(request.query_params.multi_items(), VERSION_PARAMS)
            profile, source, seed = resolve_profile(given, *request_profile(request), self.model.factors)
        except (BadParameter, UnknownFactor) as e:
            return error(400, e.body())
        return JSONResponse({"feed_version": self.feed_version, "service_version": self.service_version,
                             "profile": profile.canonical, "profile_source": source, "seed": seed,
                             "default_profile": profiles.DEFAULT, "profiles": sorted(profiles.NAMED),
                             "factors": sorted(self.model.factors), "named_profiles": self.definitions()},
                            headers=produced_by(profile, source, seed))

    def definitions(self):
        """The named profiles' committed definitions: the rule factors' dated entries, then their records."""
        out = profiles.definitions()
        for name, d in out.items():
            d["entries"] = d["entries"] + self.model.disruptions.definitions(name)
        return out

    async def healthz_handler(self, request):
        return PlainTextResponse("ok")

    async def viewer_page_handler(self, request):
        """The viewer page at / and under /p/<profile>, where the profile is checked first."""
        try:
            self.check_prefix(request)
        except (BadParameter, UnknownFactor) as e:
            return error(400, e.body())
        return await self.viewer.page_handler(request)


async def _not_found(request, exc):
    return error(404, {"error": "not_found"})


class Edges:
    """ASGI wrapper: 405 for any method but GET and HEAD, and the CORS headers on every response."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_cors(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + [(b"access-control-allow-origin", b"*"),
                                                                 (b"access-control-expose-headers", EXPOSED)]
            await send(message)

        if scope["method"] not in ("GET", "HEAD"):
            response = error(405, {"error": "method_not_allowed"}, headers={"Allow": "GET, HEAD"})
            return await response(scope, receive, send_cors)
        return await self.app(scope, receive, send_cors)


COMPRESS_MIN = 1024
COMPRESS_TYPES = ("text/html", "text/css", "text/javascript", "text/plain", "application/javascript",
                  "application/json", "application/geo+json", "application/x-protobuf")
COMPRESS_CACHE_MAX = 256
FILE_GZIP_LEVEL = 9       # the page, /viewer/ and /world/ bodies, compressed once for the life of the service
FEED_GZIP_LEVEL = 6       # a feed body, new every update step (specs/api/endpoints.md#compression)
FEED_GZIP_CACHE_MAX = 64  # the feed bodies most recently sent, as many as the feed cache keeps


def unprefixed(path):
    """The path without its /p/<profile> prefix."""
    m = re.match(r"/p/[^/]+", path)
    return (path[m.end():] or "/") if m else path


def feed_path(path):
    """Whether a path is one of the GTFS Realtime feeds, with or without the profile prefix."""
    return unprefixed(path).startswith("/gtfs-rt/")


def compressed_path(path):
    """The paths sent with gzip when the client accepts it: the page, /viewer/, /world/ and the three feeds
    (specs/api/endpoints.md#compression)."""
    rest = unprefixed(path)
    return rest == "/" or path.startswith("/viewer/") or rest.startswith("/world/") or rest.startswith("/gtfs-rt/")


def accepts_gzip(header):
    """Whether an Accept-Encoding value accepts gzip: named, or covered by *, with a q above 0."""
    found = {}
    for part in header.split(","):
        token, *params = [p.strip() for p in part.split(";")]
        q = 1.0
        for p in params:
            if p.lower().startswith("q="):
                try:
                    q = float(p[2:])
                except ValueError:
                    q = 0.0
        found[token.lower()] = q
    for name in ("gzip", "x-gzip", "*"):
        if name in found:
            return found[name] > 0
    return False


def gzip_bytes(body, level=FILE_GZIP_LEVEL):
    """gzip with no file name and no time in the header, so the same body always gives the same bytes."""
    return gzip.compress(body, compresslevel=level, mtime=0)


class Compress:
    """ASGI wrapper: gzip for the page, /viewer/ and /world/ files and the feeds (specs/api/endpoints.md#compression).

    The files are fixed for the life of the service, so each is compressed once and kept. A feed body is new every
    update step, so the feeds have their own smaller cache, the most recently sent kept, and never push the files
    out. The feed cache hands back the same bytes object for the same feed, step, profile, seed, format and flag,
    so keying on the body is keying on the feed's own cache key. A HEAD is answered as its GET would be, encoding
    and length included.
    """

    def __init__(self, app):
        self.app = app
        self.state = app.state   # the Starlette app's state, reached through the wrappers as before
        self.cache = {}
        self.feed_cache = {}

    def encode(self, body):
        z = self.cache.get(body)
        if z is None:
            z = gzip_bytes(body)
            if len(self.cache) >= COMPRESS_CACHE_MAX:
                self.cache.pop(next(iter(self.cache)))
            self.cache[body] = z
        return z

    def encode_feed(self, body):
        z = self.feed_cache.pop(body, None)
        if z is None:
            z = gzip_bytes(body, FEED_GZIP_LEVEL)
            if len(self.feed_cache) >= FEED_GZIP_CACHE_MAX:
                self.feed_cache.pop(next(iter(self.feed_cache)))
        self.feed_cache[body] = z   # (re)inserted last: the least recently sent is first
        return z

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not compressed_path(scope["path"]):
            return await self.app(scope, receive, send)
        head = scope["method"] == "HEAD"
        headers = dict((k.lower(), v) for k, v in scope.get("headers", []))
        gz = accepts_gzip(headers.get(b"accept-encoding", b"").decode("latin-1"))
        inner = dict(scope, method="GET") if head else scope
        start, chunks = None, []

        async def collect_send(message):
            nonlocal start
            if message["type"] == "http.response.start":
                start = message
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        await self.app(inner, receive, collect_send)
        body = b"".join(chunks)
        raw = [(k, v) for k, v in start.get("headers", [])]
        ctype = next((v.decode("latin-1") for k, v in raw if k.lower() == b"content-type"), "").split(";")[0].strip()
        kind = ctype in COMPRESS_TYPES
        has_encoding = any(k.lower() == b"content-encoding" for k, v in raw)
        vary = [v.decode("latin-1") for k, v in raw if k.lower() == b"vary"]
        encoded = False
        if kind and start["status"] == 200:
            vary.append("Accept-Encoding")
            if gz and not has_encoding and len(body) >= COMPRESS_MIN:
                body = self.encode_feed(body) if feed_path(scope["path"]) else self.encode(body)
                encoded = True
        # The headers in the order the app gave them, so a response sent as it is differs only by Vary.
        length = [(b"content-length", str(len(body)).encode("latin-1"))]
        length += [(b"content-encoding", b"gzip")] if encoded else []
        joined = [(b"vary", ", ".join(vary).encode("latin-1"))] if vary else []
        out = []
        for k, v in raw:
            if k.lower() == b"content-length":
                out, length = out + length, []
            elif k.lower() == b"vary":
                out, joined = out + joined, []
            else:
                out.append((k, v))
        out += length + joined
        await send({**start, "headers": out})
        await send({"type": "http.response.body", "body": b"" if head else body})


def create_app(root=None, clock=time.time_ns):
    svc = Service(root, clock)
    data = [
        ("/gtfs/schedule.zip", svc.schedule_zip_handler),
        ("/gtfs/tods.zip", svc.tods_zip_handler),
        *((f"/gtfs-rt/{name}", svc.realtime_handler) for name in realtime.FEEDS),
        ("/world/{name}", svc.world_handler),
        ("/version", svc.version_handler),
    ]
    routes = [
        *(Route(path, handler) for path, handler in data),
        *(Route(PREFIX + path, handler) for path, handler in data),
        Route("/healthz", svc.healthz_handler),
        # The map viewer: the page at / and under the profile prefix, its files under /viewer/ only.
        *(Route(path, svc.viewer_page_handler) for path in ("/", PREFIX, PREFIX + "/")),
        *svc.viewer.routes(),
    ]
    app = Starlette(routes=routes, exception_handlers={404: _not_found})
    app.state.service = svc
    return Edges(Compress(app))
