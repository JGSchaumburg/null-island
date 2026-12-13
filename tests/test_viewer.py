"""The map viewer's routes, pinned files and provisional buildings (specs/screens/map-viewer.md).

The browser check of the page itself is tests/test_viewer_browser.py, outside the default run.
"""
import io
import json
import re

import pytest
from starlette.testclient import TestClient

from conftest import REPO
from null_island import service, validate, world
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


# -- routes

def test_the_page_and_its_files(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Not for navigation" in r.text and "Cache-Control" in r.headers and "ETag" in r.headers
    for path, kind in (("/viewer/viewer.js", "text/javascript"), ("/viewer/viewer.css", "text/css"),
                       ("/viewer/buildings.geojson", "application/geo+json")):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith(kind), path
        assert r.headers["cache-control"] == "public, max-age=300"
    assert client.head("/").status_code == 200


def test_the_page_links_every_pinned_script_with_its_hash(client):
    page = client.get("/").text
    for entry in viewer_pkg.manifest():
        if entry["path"].endswith((".js", ".css")):
            assert f'href="/viewer/vendor/{entry["path"]}" integrity="{entry["integrity"]}"' in page \
                or f'src="/viewer/vendor/{entry["path"]}" integrity="{entry["integrity"]}"' in page
    for own in ("viewer.js", "viewer.css"):
        body = client.get(f"/viewer/{own}").content
        assert f'integrity="{viewer_pkg.integrity(body)}"' in page
    assert "https://" not in re.sub(r'<a href="https://github.com/[^"]*"', "", page)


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
    assert r.status_code == 200 and r.content == b"lib" and r.headers["cache-control"] == "public, max-age=86400"
    assert c.get("/viewer/vendor/bad.js").status_code == 404
    assert c.app.app.state.service.viewer.missing == ["bad.js"]
    assert c.get("/").status_code == 200
