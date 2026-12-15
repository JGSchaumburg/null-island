"""The map viewer of specs/screens/map-viewer.md: the page, its pinned third-party files and the
provisional buildings, and the routes the service adds for them.

    from null_island.viewer import Viewer, fetch_vendor
    v = Viewer(w, texts)   # reads the page files and the vendor files, generates the buildings and the
                           # viewer's schedule tables from the schedule's texts
    v.page_handler         # the page, which the service routes at / and under /p/<profile>
    v.routes()             # "/viewer/{path}", the page's files, never under a prefix
    fetch_vendor(root)     # what `null-island viewer-assets` runs

The page is always revalidated, and every file it loads from /viewer/ is addressed by its content,
/viewer/<file>?v=<version>, and cached forever when the version is current (specs/api/endpoints.md#caching).
Versions are computed once, when the Viewer is built.

Third-party files are listed in vendor.json with a URL and a SHA-384 hash. They are never committed:
fetch_vendor downloads them into dist/viewer/vendor/ under the repo root and keeps only files whose hash
matches. The service loads them at startup and serves only those that match; without them the page
still answers and says how to install them.
"""
import base64
import hashlib
import json
import os
import urllib.parse
import urllib.request
from importlib import resources

from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .. import gtfs
from . import buildings

PAGE_FILES = ("index.html", "viewer.js", "viewer.css")
# The tables of the published schedule the map draws from, in a zip of their own: everything but
# stop_times.txt, agency.txt and calendar.txt (specs/screens/map-viewer.md#assets).
SCHEDULE_TABLES = ("stops.txt", "routes.txt", "trips.txt", "shapes.txt", "feed_info.txt")
PAGE_CACHE = "no-cache"
SHORT_CACHE = "public, max-age=300"
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
GLYPHS = "vendor/fonts/"
# The glyphs the map draws its first view with (the labels at the default camera); the others load when a label that
# needs them comes into view.
FIRST_GLYPHS = ("Noto Sans Medium/0-255.pbf",)
MEDIA_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".proto": "text/plain; charset=utf-8",
    ".pbf": "application/x-protobuf",
    ".geojson": "application/geo+json",
    ".zip": "application/zip",
}


def manifest():
    """The pinned third-party files: a list of {path, url, integrity, license}."""
    return json.loads(resources.files(__name__).joinpath("vendor.json").read_text("utf-8"))["files"]


def integrity(data):
    """The subresource integrity string of some bytes, SHA-384."""
    return "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode()


def vendor_dir(root):
    return os.path.join(root, "dist", "viewer", "vendor")


def fetch_vendor(root, log=print, opener=urllib.request.urlopen):
    """Download every file in the manifest into dist/viewer/vendor/ and check its hash.

    A file already there with the right hash is kept. A download whose hash does not match is not
    written. Returns the number of files that could not be fetched or did not match.
    """
    out = vendor_dir(root)
    failed = 0
    for entry in manifest():
        dest = os.path.join(out, *entry["path"].split("/"))
        if os.path.isfile(dest):
            with open(dest, "rb") as fh:
                if integrity(fh.read()) == entry["integrity"]:
                    log(f"viewer-assets: {entry['path']}: present")
                    continue
        try:
            req = urllib.request.Request(entry["url"], headers={"User-Agent": "null-island-viewer-assets"})
            with opener(req, timeout=60) as r:
                data = r.read()
        except OSError as e:
            log(f"viewer-assets: {entry['path']}: download failed: {e}")
            failed += 1
            continue
        if integrity(data) != entry["integrity"]:
            log(f"viewer-assets: {entry['path']}: hash mismatch, not written")
            failed += 1
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".part"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, dest)
        log(f"viewer-assets: {entry['path']}: fetched, {len(data)} bytes")
    return failed


def schedule_tables(texts):
    """The viewer's schedule: the published zip's tables the map draws from, each with the same bytes, zipped
    the same way. Same texts, same bytes."""
    return gtfs.zip_bytes({name: texts[name] for name in SCHEDULE_TABLES})


def _media_type(path):
    return MEDIA_TYPES.get(os.path.splitext(path)[1], "application/octet-stream")


def _etag(data):
    return '"' + hashlib.sha256(data).hexdigest()[:20] + '"'


def version(data):
    """The version a file is addressed by: the first 12 hex digits of the SHA-256 of its bytes."""
    return hashlib.sha256(data).hexdigest()[:12]


def glyphs_version(files):
    """One version for all the glyphs, which the map library addresses through one template."""
    h = hashlib.sha256()
    for path in sorted(files):
        h.update(path.encode("utf-8") + b"\0" + hashlib.sha256(files[path]).digest())
    return h.hexdigest()[:12]


class Viewer:
    """Everything the viewer serves, read or built once when the service starts."""

    def __init__(self, w, schedule_texts):
        self.vendor = {}        # path -> bytes, only files whose hash matches the manifest
        self.missing = []       # manifest paths that are absent or do not match
        for entry in manifest():
            p = os.path.join(vendor_dir(w.root), *entry["path"].split("/"))
            data = None
            if os.path.isfile(p):
                with open(p, "rb") as fh:
                    data = fh.read()
            if data is not None and integrity(data) == entry["integrity"]:
                self.vendor[entry["path"]] = data
            else:
                self.missing.append(entry["path"])
        static = resources.files(__name__).joinpath("static")
        own = {name: static.joinpath(name).read_bytes() for name in PAGE_FILES}
        self.files = {name: own[name] for name in PAGE_FILES if name != "index.html"}
        self.files["buildings.geojson"] = buildings.provisional(w).encode("utf-8")
        self.files["schedule-tables.zip"] = schedule_tables(schedule_texts)
        self.versions = self._versions()
        self.page = self._page(own["index.html"].decode("utf-8"))

    def _versions(self):
        """The current version of every file under /viewer/, keyed by its path below /viewer/."""
        out = {path: version(data) for path, data in self.files.items()}
        glyphs = {}
        for path, data in self.vendor.items():
            full = "vendor/" + path
            if full.startswith(GLYPHS):
                glyphs[full] = data
            else:
                out[full] = version(data)
        if glyphs:
            v = glyphs_version(glyphs)
            out.update({path: v for path in glyphs})
        return out

    def url(self, path):
        """The address the page uses for a file under /viewer/: versioned when the file is present."""
        quoted = "/viewer/" + urllib.parse.quote(path)
        v = self.versions.get(path)
        return f"{quoted}?v={v}" if v else quoted

    def glyphs_url(self):
        """The glyph template for the map library, versioned when any glyphs are present."""
        v = next((v for path, v in self.versions.items() if path.startswith(GLYPHS)), None)
        template = "/viewer/" + GLYPHS + "{fontstack}/{range}.pbf"
        return f"{template}?v={v}" if v else template

    def assets(self):
        """The versioned addresses of the files viewer.js fetches itself."""
        return {"proto": self.url("vendor/gtfs-realtime.proto"), "buildings": self.url("buildings.geojson"),
                "schedule": self.url("schedule-tables.zip"), "glyphs": self.glyphs_url()}

    def early(self):
        """The files the script reads before it can draw, asked for by the page itself as soon as it is parsed: the
        world files, the buildings, the schedule tables and the feed format, at the addresses the script reads."""
        return ["/world/map.geojson", "/world/alignments.geojson", self.url("buildings.geojson"),
                self.url("schedule-tables.zip"), self.url("vendor/gtfs-realtime.proto")]

    def first_glyphs(self):
        """The glyphs the map draws its first view with, preloaded for the map library."""
        return [self.url(GLYPHS + path) for path in FIRST_GLYPHS if GLYPHS + path in self.versions]

    def _page(self, template):
        """The page with the vendor and own files linked, each with its integrity hash."""
        assets = json.dumps(self.assets(), sort_keys=True).replace("</", "<\\/")
        styles, scripts = [], [f'<script type="application/json" id="viewer-assets">{assets}</script>']
        for entry in manifest():
            path, sri = entry["path"], entry["integrity"]
            if path.endswith(".css"):
                styles.append(f'<link rel="stylesheet" href="{self.url("vendor/" + path)}" integrity="{sri}">')
            elif path.endswith(".js"):
                scripts.append(f'<script src="{self.url("vendor/" + path)}" integrity="{sri}" defer></script>')
        css, js = self.files["viewer.css"], self.files["viewer.js"]
        styles.append(f'<link rel="stylesheet" href="{self.url("viewer.css")}" integrity="{integrity(css)}">')
        scripts.append(f'<script src="{self.url("viewer.js")}" integrity="{integrity(js)}" defer></script>')
        # The data the script reads, asked for beside the scripts rather than after they have run, so it downloads while
        # they do (specs/screens/map-viewer.md#assets). The scripts are deferred, so this runs as soon as it is parsed,
        # after they have been asked for. viewer.js takes each answer once; a Retry reads afresh.
        urls = json.dumps(self.early()).replace("</", "<\\/")
        scripts.append("<script>(function () { var early = window.__viewerEarly = {}; " + urls + ".forEach(function (url) { "
                       "var c = new AbortController(); var r = fetch(url, { signal: c.signal }); r.catch(function () {}); "
                       "early[url] = { controller: c, response: r }; }); })();</script>")
        scripts += [f'<link rel="preload" href="{href}" as="fetch" crossorigin="anonymous">' for href in self.first_glyphs()]
        page = template.replace("<!--styles-->", "\n".join(styles)).replace("<!--scripts-->", "\n".join(scripts))
        return page.encode("utf-8")

    def _respond(self, data, media_type, cache):
        return Response(data, media_type=media_type, headers={"ETag": _etag(data), "Cache-Control": cache})

    async def page_handler(self, request):
        return self._respond(self.page, MEDIA_TYPES[".html"], PAGE_CACHE)

    async def asset_handler(self, request):
        """A file under /viewer/: cached forever when the request names its current version, else briefly.

        A missing or stale version still gets the current bytes, so a page loaded before a deploy keeps working.
        """
        path = request.path_params["path"]
        if path.startswith("vendor/"):
            data = self.vendor.get(path[len("vendor/"):])
        else:
            data = self.files.get(path)
        if data is None:
            return JSONResponse({"error": "not_found"}, status_code=404)
        current = request.query_params.get("v") == self.versions.get(path)
        return self._respond(data, _media_type(path), IMMUTABLE_CACHE if current else SHORT_CACHE)

    def routes(self):
        return [Route("/viewer/{path:path}", self.asset_handler)]
