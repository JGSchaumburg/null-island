"""The map viewer's routes, pinned files and provisional buildings (specs/screens/map-viewer.md).

The browser check of the page itself is tests/test_viewer_browser.py, outside the default run.
"""
import io
import json
import re
import shutil
import subprocess
import sys
import zipfile

import pytest
from starlette.testclient import TestClient

from conftest import REPO
from null_island import gtfs, service, validate, world
from null_island import viewer as viewer_pkg
from null_island.viewer import buildings


@pytest.fixture(scope="module")
def committed():
    return world.load(REPO)


@pytest.fixture(scope="module")
def client():
    return TestClient(service.create_app(REPO))


# -- the provisional buildings

def test_buildings_are_deterministic_and_canonical(committed):
    text = buildings.provisional(committed)
    assert text == buildings.provisional(world.load(REPO))
    doc = json.loads(text)
    assert doc["type"] == "FeatureCollection" and len(doc["features"]) > 300
    ids = [f["id"] for f in doc["features"]]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    for f in doc["features"]:
        assert re.fullmatch(r"building/provisional-[0-9]+-[0-9]+-[1-4]", f["id"])
        p = f["properties"]
        assert p["building"] == "yes" and p["provisional"] is True and p["id"] == f["id"]
        assert isinstance(p["height"], int) and buildings.HEIGHT_MIN <= p["height"] <= buildings.HEIGHT_MAX


def test_buildings_keep_the_rules_real_buildings_would(committed):
    """On land and clear of roads, surface alignments and each other: M4 and M6 would pass."""
    w = world.load(REPO)
    w.geo[world.MAP].features = w.map + buildings.features(committed)
    codes = {p.code for p in validate.run(w) if p.subject.startswith("building/")}
    # Only tag rules fail: they carry `provisional` and no name, so nobody mistakes them for world features.
    assert codes <= {"F4", "F5"}


def test_no_provisional_buildings_on_a_block_with_a_base_map_building(committed):
    before = buildings.features(committed)
    w = world.load(REPO)
    real = dict(before[0], id="building/real")
    w.geo[world.MAP].features = w.map + [real]
    after = buildings.features(w)
    block = before[0]["id"].rsplit("-", 1)[0] + "-"
    assert [f for f in after if f["id"].startswith(block)] == []
    assert after == [f for f in before if not f["id"].startswith(block)]


def test_buildings_are_never_written_to_the_world(client):
    before = (REPO / "world" / "map.geojson").read_bytes()
    assert client.get("/viewer/buildings.geojson").status_code == 200
    assert (REPO / "world" / "map.geojson").read_bytes() == before
    assert b"provisional" not in before


# -- the viewer's schedule tables (specs/screens/map-viewer.md#assets)

def test_the_schedule_tables_are_the_published_zips_own(client):
    published = client.get("/gtfs/schedule.zip").content
    r = client.get("/viewer/schedule-tables.zip", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "content-encoding" not in r.headers, "a zip is sent as it is"
    full, tables = zipfile.ZipFile(io.BytesIO(published)), zipfile.ZipFile(io.BytesIO(r.content))
    assert tables.namelist() == ["stops.txt", "routes.txt", "trips.txt", "shapes.txt", "feed_info.txt"]
    for name in tables.namelist():
        assert tables.read(name) == full.read(name), name
    assert len(r.content) < len(published) / 10, "stop_times.txt is most of the zip"


def test_the_schedule_tables_are_the_same_bytes_every_time_and_leave_the_zip_alone(client, committed):
    texts = gtfs.files(committed)
    assert client.app.app.state.service.schedule_zip == gtfs.zip_bytes(texts), "the published zip is built as before"
    assert viewer_pkg.schedule_tables(texts) == viewer_pkg.schedule_tables(gtfs.files(committed))
    assert viewer_pkg.schedule_tables(texts) == client.get("/viewer/schedule-tables.zip").content


# -- routes

def test_the_page_and_its_files(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Not for navigation" in r.text and "ETag" in r.headers
    for path, kind in (("/viewer/viewer.js", "text/javascript"), ("/viewer/viewer.css", "text/css"),
                       ("/viewer/buildings.geojson", "application/geo+json"),
                       ("/viewer/schedule-tables.zip", "application/zip")):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith(kind), path
        assert r.headers["cache-control"] == "public, max-age=300"
    assert client.head("/").status_code == 200


def test_the_page_links_every_pinned_script_with_its_hash(client):
    page = client.get("/").text
    viewer = client.app.app.state.service.viewer
    for entry in viewer_pkg.manifest():
        if entry["path"].endswith((".js", ".css")):
            url = viewer.url("vendor/" + entry["path"])   # versioned when the file is installed
            assert f'href="{url}" integrity="{entry["integrity"]}"' in page \
                or f'src="{url}" integrity="{entry["integrity"]}"' in page
    for own in ("viewer.js", "viewer.css"):
        body = client.get(f"/viewer/{own}").content
        assert f'/viewer/{own}?v={viewer_pkg.version(body)}" integrity="{viewer_pkg.integrity(body)}"' in page
    assert "https://" not in re.sub(r'<a href="https://github.com/[^"]*"', "", page)


# -- caching: the page is always revalidated, its files are addressed by content (specs/api/endpoints.md#caching)

# Vendor files stand in for the pinned ones, so these tests run without `null-island viewer-assets`.
VENDOR = {"lib.css": b"css", "lib.js": b"js", "gtfs-realtime.proto": b"proto",
          "fonts/F R/0-255.pbf": b"regular", "fonts/F M/0-255.pbf": b"medium"}


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """A client over a copy of the world with every vendor file installed, and the manifest it used."""
    root = tmp_path_factory.mktemp("installed")
    shutil.copytree(REPO / "world", root / "world")
    shutil.copytree(REPO / ".gitsheets", root / ".gitsheets")
    for path, data in VENDOR.items():
        p = root / "dist" / "viewer" / "vendor" / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    with pytest.MonkeyPatch.context() as mp:
        entries = fake_manifest(mp, VENDOR)
        c = TestClient(service.create_app(str(root)))
    assert c.app.app.state.service.viewer.missing == []
    return c, entries


def page_refs(page):
    """Every /viewer/ address the page names: in its links and scripts, and in its viewer-assets block."""
    refs = re.findall(r'(?:src|href)="(/viewer/[^"]*)"', page)
    block = re.search(r'<script type="application/json" id="viewer-assets">(.*?)</script>', page)
    return refs + list(json.loads(block.group(1)).values())


def test_the_page_is_always_revalidated(installed):
    client, _ = installed
    for path in ("/", "/p/baseline/", "/p/baseline"):
        r = client.get(path)
        assert r.headers["cache-control"] == "no-cache" and r.headers["etag"].startswith('"'), path


def test_every_reference_in_the_page_carries_the_current_version(installed):
    client, entries = installed
    page = client.get("/").text
    refs = page_refs(page)
    assert {"/viewer/viewer.js", "/viewer/viewer.css", "/viewer/buildings.geojson", "/viewer/vendor/lib.js",
            "/viewer/vendor/lib.css", "/viewer/vendor/gtfs-realtime.proto"} <= {u.split("?")[0] for u in refs}
    for url in refs:
        path, _, query = url.partition("?")
        assert re.fullmatch(r"v=[0-9a-f]{12}", query), url
        if "{fontstack}" in url:
            continue
        body = client.get(path).content
        assert query == "v=" + viewer_pkg.version(body), url
    glyphs = [u for u in refs if "{fontstack}" in u]
    assert len(glyphs) == 1
    fonts = {"vendor/" + e["path"]: client.get("/viewer/vendor/" + e["path"]).content
             for e in entries if e["path"].startswith("fonts/")}
    assert glyphs[0].endswith("?v=" + viewer_pkg.glyphs_version(fonts))


def test_a_versioned_file_is_cached_forever(installed):
    client, _ = installed
    for url in page_refs(client.get("/").text):
        url = url.replace("{fontstack}", "F R").replace("{range}", "0-255")
        r = client.get(url)
        assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=31536000, immutable", url
        assert r.headers["etag"]


@pytest.mark.parametrize("query", ["", "?v=000000000000", "?v=", "?x=1"])
def test_an_unversioned_or_stale_request_gets_current_bytes_briefly(installed, query):
    client, _ = installed
    current = client.get("/").text
    js = next(u for u in page_refs(current) if u.startswith("/viewer/viewer.js?"))
    want = client.get(js).content
    r = client.get("/viewer/viewer.js" + query)
    assert r.status_code == 200 and r.content == want and r.headers["cache-control"] == "public, max-age=300"
    r = client.get("/viewer/vendor/lib.js" + query)
    assert r.status_code == 200 and r.content == b"js" and r.headers["cache-control"] == "public, max-age=300"


def test_the_feeds_and_world_files_keep_their_caching(client):
    assert client.get("/gtfs/schedule.zip?v=x").headers["cache-control"] == "public, max-age=300"
    assert client.get("/world/map.geojson").headers["cache-control"] == "public, max-age=300"


def test_a_changed_file_has_a_changed_address(w, monkeypatch):
    fake_manifest(monkeypatch, {"lib.js": b"one"})
    vendor = w.root / "dist" / "viewer" / "vendor"
    vendor.mkdir(parents=True)
    (vendor / "lib.js").write_bytes(b"one")
    before = TestClient(service.create_app(str(w.root))).get("/").text
    assert f'src="/viewer/vendor/lib.js?v={viewer_pkg.version(b"one")}"' in before
    fake_manifest(monkeypatch, {"lib.js": b"two"})
    (vendor / "lib.js").write_bytes(b"two")
    c = TestClient(service.create_app(str(w.root)))
    after = c.get("/").text
    assert f'src="/viewer/vendor/lib.js?v={viewer_pkg.version(b"two")}"' in after
    assert viewer_pkg.version(b"one") != viewer_pkg.version(b"two")
    # The old address still answers, with the new bytes and a short cache.
    r = c.get(f"/viewer/vendor/lib.js?v={viewer_pkg.version(b'one')}")
    assert r.status_code == 200 and r.content == b"two" and r.headers["cache-control"] == "public, max-age=300"
    # Only lib.js changed, so the page's own files keep their addresses.
    assert re.search(r'/viewer/viewer\.js\?v=[0-9a-f]{12}', before).group(0) in after


def test_the_page_under_a_profile_prefix(client):
    for path in ("/p/baseline/", "/p/baseline"):
        r = client.get(path)
        assert r.status_code == 200 and r.content == client.get("/").content, path
    r = client.get("/p/no-such-profile/")
    assert r.status_code == 400 and r.json()["parameter"] == "profile"


def test_every_manifest_entry_is_pinned():
    entries = viewer_pkg.manifest()
    assert entries and len({e["path"] for e in entries}) == len(entries)
    for e in entries:
        assert e["url"].startswith("https://") and re.fullmatch(r"sha384-[A-Za-z0-9+/]{64}", e["integrity"])
        assert "@" in e["url"], f"{e['url']} names no exact version or commit"
        assert e["license"]


# -- vendor files

class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def fake_manifest(monkeypatch, files):
    entries = [{"path": p, "url": f"https://example.invalid/x@1/{p}", "integrity": viewer_pkg.integrity(data),
                "license": "MIT"} for p, data in files.items()]
    monkeypatch.setattr(viewer_pkg, "manifest", lambda: entries)
    return entries


def test_fetch_checks_hashes_and_keeps_good_files(tmp_path, monkeypatch):
    fake_manifest(monkeypatch, {"a.js": b"good", "fonts/F R/0-255.pbf": b"glyphs"})
    served = {"https://example.invalid/x@1/a.js": b"good", "https://example.invalid/x@1/fonts/F R/0-255.pbf": b"tampered"}
    opener = lambda req, timeout: FakeResponse(served[req.full_url])  # noqa: E731
    log = []
    assert viewer_pkg.fetch_vendor(str(tmp_path), log=log.append, opener=opener) == 1
    vendor = tmp_path / "dist" / "viewer" / "vendor"
    assert (vendor / "a.js").read_bytes() == b"good"
    assert not (vendor / "fonts" / "F R" / "0-255.pbf").exists()
    assert any("hash mismatch" in line for line in log)
    served["https://example.invalid/x@1/fonts/F R/0-255.pbf"] = b"glyphs"
    assert viewer_pkg.fetch_vendor(str(tmp_path), log=log.append, opener=opener) == 0
    assert any("a.js: present" in line for line in log)


def test_the_service_serves_only_vendor_files_that_match(w, monkeypatch):
    fake_manifest(monkeypatch, {"lib.js": b"lib", "bad.js": b"expected"})
    vendor = w.root / "dist" / "viewer" / "vendor"
    vendor.mkdir(parents=True)
    (vendor / "lib.js").write_bytes(b"lib")
    (vendor / "bad.js").write_bytes(b"changed")
    c = TestClient(service.create_app(str(w.root)))
    r = c.get("/viewer/vendor/lib.js")
    assert r.status_code == 200 and r.content == b"lib" and r.headers["cache-control"] == "public, max-age=300"
    r = c.get(f"/viewer/vendor/lib.js?v={viewer_pkg.version(b'lib')}")
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert c.get("/viewer/vendor/bad.js").status_code == 404
    assert c.app.app.state.service.viewer.missing == ["bad.js"]
    assert c.get("/").status_code == 200


# -- the browser check's parallel parts (specs/architecture.md, check 9)

def collected(*args):
    """The test ids pytest collects from the browser check with these options, without running any."""
    out = subprocess.run([sys.executable, "-m", "pytest", "tests/test_viewer_browser.py", "--viewer", "--collect-only",
                          "-q", "-p", "no:cacheprovider", *args], cwd=REPO, capture_output=True, text=True, check=True)
    return [line for line in out.stdout.splitlines() if "::" in line]


def ci_viewer_parts():
    """N, and the parts the viewer job's matrix lists, from the workflow."""
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text()
    job = ci.split("\n  viewer:\n", 1)[1].split("\n\n", 1)[0]
    parts = [int(x) for x in re.search(r"part: \[([\d, ]+)\]", job).group(1).split(",")]
    n = int(re.search(r"--viewer-part \"\$\{\{ matrix\.part \}\}/(\d+)\"", job).group(1))
    return n, parts, ci


def test_the_viewer_parts_run_every_browser_test_once():
    n, parts, ci = ci_viewer_parts()
    assert parts == list(range(1, n + 1)) and n >= 2
    every = collected()
    shares = [collected(f"--viewer-part={k}/{n}") for k in parts]
    assert sorted(t for share in shares for t in share) == sorted(every) and len(every) > 50
    assert max(map(len, shares)) - min(map(len, shares)) <= 1
    # Publish waits for the viewer job, so for every one of its parts; each part prints its slowest tests.
    publish = ci.split("\n  publish:\n", 1)[1]
    assert re.search(r"needs: \[[^\]]*\bviewer\b", publish)
    assert "--durations=15" in ci.split("\n  viewer:\n", 1)[1].split("\n\n", 1)[0]


def test_a_viewer_part_out_of_range_is_refused():
    for bad in ("0/3", "4/3", "2", "a/b"):
        out = subprocess.run([sys.executable, "-m", "pytest", "tests/test_viewer_browser.py", "--viewer", "--collect-only",
                              "-q", "-p", "no:cacheprovider", f"--viewer-part={bad}"], cwd=REPO, capture_output=True, text=True)
        assert out.returncode != 0 and "--viewer-part wants K/N" in out.stderr + out.stdout, (bad, out)
