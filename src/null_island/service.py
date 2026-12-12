"""The HTTP service of specs/api/endpoints.md: a thin Starlette app over null_island.realtime.

    from null_island import service
    app = service.create_app()          # builds everything from the world at the repo root
    # null-island serve runs it with uvicorn

The app reads the world once, when it is created, and holds only what it built from it. A request
reads the wall clock at most once (`clock`, injectable for tests), turns its parameters into the
effective time `t` with resolve_time, and asks the pure function realtime.feed for the bytes.
"""
import calendar
import datetime
import functools
import re
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from importlib import metadata

from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Route

from . import gtfs, realtime, schedule, validate, world

PROTOBUF = "application/x-protobuf"
GEOJSON = "application/geo+json"
FIXED_MAX_AGE = 86400
FILE_MAX_AGE = 300
SPEED_MAX = 1000
TIME_PARAMS = ("at", "from", "speed", "scenario", "seed", "format")
UNIX = re.compile(r"-?[0-9]+")
DECIMAL = re.compile(r"[0-9]+(\.[0-9]+)?")
INTEGER = re.compile(r"[0-9]+")


def service_version():
    try:
        return metadata.version("null-island")
    except metadata.PackageNotFoundError:
        return "unknown"


class BadParameter(Exception):
    def __init__(self, parameter, message):
        super().__init__(message)
        self.parameter, self.message = parameter, message


@dataclass(frozen=True)
class Resolved:
    t: int                  # the effective time
    scenario: str
    seed: int
    fmt: str                # "pb" or "json"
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


def resolve_time(params, now_ns, model):
    """Turn a request's query parameters into the effective time and the rest (specs/api/endpoints.md#time-parameters).

    params is a list of (name, value) pairs. now_ns is the wall clock in nanoseconds since the epoch; it is
    the only place the clock enters. Raises BadParameter or realtime.UnknownScenario.
    """
    given = {}
    for name, value in params:
        if name in TIME_PARAMS:
            if name in given:
                raise BadParameter(name, f"{name} is given more than once")
            given[name] = value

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

    scenario = given.get("scenario", "baseline")
    if scenario not in realtime.SCENARIOS:
        raise realtime.UnknownScenario(scenario)
    if "seed" in given:
        v = given["seed"]
        if not INTEGER.fullmatch(v) or int(v) > realtime.SEED_MAX:
            raise BadParameter("seed", f"seed must be an integer from 0 to {realtime.SEED_MAX}")
        seed = int(v)
    else:
        seed = realtime.SCENARIOS[scenario]
    fmt = given.get("format", "pb")
    if fmt not in ("pb", "json"):
        raise BadParameter("format", "format must be json, or absent for protobuf")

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
    return Resolved(t, scenario, seed, fmt, fixed, max_age)


def error(status, body, headers=None):
    return JSONResponse(body, status_code=status, headers=headers)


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
        self.model = realtime.Model(s)
        self.feed = functools.lru_cache(maxsize=64)(self._feed)

    def _feed(self, name, t, scenario, seed, fmt):
        return realtime.feed(self.model, name, t, scenario, seed, fmt)

    # -- handlers

    def file_response(self, body, media_type):
        return Response(body, media_type=media_type, headers={
            "ETag": f'"{self.feed_version}"', "Cache-Control": f"public, max-age={FILE_MAX_AGE}"})

    async def schedule_zip_handler(self, request):
        return self.file_response(self.schedule_zip, "application/zip")

    async def world_handler(self, request):
        body = self.world_files.get(request.path_params["name"])
        if body is None:
            return error(404, {"error": "not_found"})
        return self.file_response(body, GEOJSON)

    async def realtime_handler(self, request):
        name = request.url.path.rsplit("/", 1)[1]
        try:
            r = resolve_time(request.query_params.multi_items(), self.clock(), self.model)
        except BadParameter as e:
            return error(400, {"error": "bad_parameter", "parameter": e.parameter, "message": e.message})
        except realtime.UnknownScenario as e:
            return error(404, {"error": "unknown_scenario", "parameter": "scenario",
                               "message": f"no scenario named {e}; known: {', '.join(realtime.SCENARIOS)}"})
        body = self.feed(name, r.t, r.scenario, r.seed, r.fmt)
        headers = {"Cache-Control": f"public, max-age={r.max_age}"}
        if r.fixed:
            headers["ETag"] = (f'"{self.feed_version}-{self.service_version}-{name}-{r.scenario}-{r.seed}'
                               f'-{r.fmt}-{r.t}"')
        return Response(body, media_type="application/json" if r.fmt == "json" else PROTOBUF, headers=headers)

    async def version_handler(self, request):
        return JSONResponse({"feed_version": self.feed_version, "service_version": self.service_version,
                             "scenarios": list(realtime.SCENARIOS)})

    async def healthz_handler(self, request):
        return PlainTextResponse("ok")


async def _not_found(request, exc):
    return error(404, {"error": "not_found"})


class Edges:
    """ASGI wrapper: 405 for any method but GET and HEAD, and CORS on every response."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_cors(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + [(b"access-control-allow-origin", b"*")]
            await send(message)

        if scope["method"] not in ("GET", "HEAD"):
            response = error(405, {"error": "method_not_allowed"}, headers={"Allow": "GET, HEAD"})
            return await response(scope, receive, send_cors)
        return await self.app(scope, receive, send_cors)


def create_app(root=None, clock=time.time_ns):
    svc = Service(root, clock)
    routes = [
        Route("/gtfs/schedule.zip", svc.schedule_zip_handler),
        *(Route(f"/gtfs-rt/{name}", svc.realtime_handler) for name in realtime.FEEDS),
        Route("/world/{name}", svc.world_handler),
        Route("/version", svc.version_handler),
        Route("/healthz", svc.healthz_handler),
    ]
    app = Starlette(routes=routes, exception_handlers={404: _not_found})
    app.state.service = svc
    return Edges(app)
