"""The map viewer of specs/screens/map-viewer.md: the page, its pinned third-party files and the
provisional buildings, and the routes the service adds for them.

    from null_island.viewer import Viewer, fetch_vendor
    v = Viewer(w)          # reads the page files and the vendor files, generates the buildings
    v.page_handler         # the page, which the service routes at / and under /p/<profile>
    v.routes()             # "/viewer/{path}", the page's files, never under a prefix
    fetch_vendor(root)     # what `null-island viewer-assets` runs

Third-party files are listed in vendor.json with a URL and a SHA-384 hash. They are never committed:
fetch_vendor downloads them into dist/viewer/vendor/ under the repo root and keeps only files whose hash
matches. The service loads them at startup and serves only those that match; without them the page
still answers and says how to install them.
"""
import base64
import hashlib
import json
import os
import urllib.request
from importlib import resources

from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import buildings

PAGE_FILES = ("index.html", "viewer.js", "viewer.css")
PAGE_MAX_AGE = 300
VENDOR_MAX_AGE = 86400
MEDIA_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".proto": "text/plain; charset=utf-8",
    ".pbf": "application/x-protobuf",
    ".geojson": "application/geo+json",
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


def _media_type(path):
    return MEDIA_TYPES.get(os.path.splitext(path)[1], "application/octet-stream")


def _etag(data):
    return '"' + hashlib.sha256(data).hexdigest()[:20] + '"'


class Viewer:
    """Everything the viewer serves, read or built once when the service starts."""

    def __init__(self, w):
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
        self.page = self._page(own["index.html"].decode("utf-8"))

    def _page(self, template):
        """The page with the vendor and own files linked, each with its integrity hash."""
        styles, scripts = [], []
        for entry in manifest():
            path, sri = entry["path"], entry["integrity"]
            if path.endswith(".css"):
                styles.append(f'<link rel="stylesheet" href="/viewer/vendor/{path}" integrity="{sri}">')
            elif path.endswith(".js"):
                scripts.append(f'<script src="/viewer/vendor/{path}" integrity="{sri}"></script>')
        css, js = self.files["viewer.css"], self.files["viewer.js"]
        styles.append(f'<link rel="stylesheet" href="/viewer/viewer.css" integrity="{integrity(css)}">')
        scripts.append(f'<script src="/viewer/viewer.js" integrity="{integrity(js)}"></script>')
        page = template.replace("<!--styles-->", "\n".join(styles)).replace("<!--scripts-->", "\n".join(scripts))
        return page.encode("utf-8")

    def _respond(self, data, media_type, max_age):
        return Response(data, media_type=media_type,
                        headers={"ETag": _etag(data), "Cache-Control": f"public, max-age={max_age}"})

    async def page_handler(self, request):
        return self._respond(self.page, MEDIA_TYPES[".html"], PAGE_MAX_AGE)

    async def asset_handler(self, request):
        path = request.path_params["path"]
        if path.startswith("vendor/"):
            data = self.vendor.get(path[len("vendor/"):])
            max_age = VENDOR_MAX_AGE
        else:
            data = self.files.get(path)
            max_age = PAGE_MAX_AGE
        if data is None:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return self._respond(data, _media_type(path), max_age)

    def routes(self):
        return [Route("/viewer/{path:path}", self.asset_handler)]
