"""Test helpers: a copy of the committed world in a temporary directory, and ways to break it.

Records are read and written through the gitsheets Python package, so a broken record is still
canonical unless a test means it not to be. GeoJSON files are written in canonical form.
"""
import json
import os
import shutil
from pathlib import Path

import gitsheets
import pytest

from null_island import geojson, validate, world

REPO = Path(__file__).resolve().parents[1]
MAP = "world/map.geojson"
ALIGNMENTS = "world/alignments.geojson"


AIRPORT_ROADS = ("road/airport-way", "road/nanosecond-way")


class WithoutAirportRoads:
    """A world read as it is, except that its map leaves out the airport's two roads, the only roads added since the
    stadium, the university and the depots were placed (specs/world/streets.md#the-streets-today). Their tests check
    with it that they added no street."""

    def __init__(self, w):
        self._w = w
        self.map = [f for f in w.map if f["id"] not in AIRPORT_ROADS]

    def __getattr__(self, name):
        return getattr(self._w, name)


class WorldCopy:
    def __init__(self, root):
        self.root = Path(root)

    def path(self, rel):
        return self.root / rel

    # -- running the validator

    def problems(self):
        return validate.run(world.load(self.root))

    def codes(self):
        return {p.code for p in self.problems()}

    # -- GeoJSON

    def features(self, rel):
        with open(self.path(rel), encoding="utf-8") as fh:
            return json.load(fh)["features"]

    def write_features(self, rel, features):
        geojson.write(self.path(rel), features)

    def feature(self, rel, fid):
        return next(f for f in self.features(rel) if f["id"] == fid)

    def edit_feature(self, rel, fid, fn):
        feats = self.features(rel)
        fn(next(f for f in feats if f["id"] == fid))
        self.write_features(rel, feats)

    def add_feature(self, rel, feature):
        self.write_features(rel, self.features(rel) + [feature])

    def remove_feature(self, rel, fid):
        self.write_features(rel, [f for f in self.features(rel) if f["id"] != fid])

    # -- records

    def record(self, rel):
        return gitsheets.parse_records([self.path(rel).read_text(encoding="utf-8")])[0]

    def write_record(self, rel, record):
        p = self.path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(gitsheets.serialize_records([record])[0], encoding="utf-8")

    def edit_record(self, rel, fn):
        r = self.record(rel)
        fn(r)
        self.write_record(rel, r)

    def records(self, sheet_dir):
        """(relative path, record) for every record under a sheet root, in path order."""
        out = []
        for dirpath, _, names in os.walk(self.path(sheet_dir)):
            for n in sorted(names):
                rel = os.path.relpath(os.path.join(dirpath, n), self.root)
                out.append((rel, self.record(rel)))
        return sorted(out)

    def remove(self, rel):
        os.remove(self.path(rel))


def pytest_addoption(parser):
    parser.addoption("--gtfs-validator", action="store_true",
                     help="also run the pinned GTFS validator on the built feed (needs Docker or GTFS_VALIDATOR_JAR)")
    parser.addoption("--gtfs-rt-js", action="store_true",
                     help="also decode the realtime feeds with the npm gtfs-realtime-bindings (needs node and npm)")
    parser.addoption("--viewer", action="store_true",
                     help="also run the headless browser check of the map viewer (needs the browser extra, "
                          "Playwright's Chromium and null-island viewer-assets)")
    parser.addoption("--viewer-part", default=None, metavar="K/N",
                     help="run only part K of N of the map viewer tests, every Nth in collection order from the Kth, "
                          "as CI's parallel viewer jobs do (specs/architecture.md, check 9)")


VIEWER_TESTS = "test_viewer_browser.py"


def viewer_part(option):
    """(k, n) from 'K/N', with 1 <= K <= N."""
    k, sep, n = (option or "").partition("/")
    if not (sep and k.isdigit() and n.isdigit() and 1 <= int(k) <= int(n)):
        raise pytest.UsageError(f"--viewer-part wants K/N with 1 <= K <= N, not {option!r}")
    return int(k), int(n)


def pytest_collection_modifyitems(config, items):
    # The viewer tests in collection order, dealt out in turn: neighbours, which test the same feature and take
    # about the same time, go to different parts, so the parts stay even as tests are added.
    option = config.getoption("--viewer-part")
    if option is None:
        return
    k, n = viewer_part(option)
    viewer = [item for item in items if item.path.name == VIEWER_TESTS]
    drop = {id(item) for i, item in enumerate(viewer) if i % n != k - 1}
    if drop:
        config.hook.pytest_deselected(items=[item for item in items if id(item) in drop])
        items[:] = [item for item in items if id(item) not in drop]


@pytest.fixture
def w(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copytree(REPO / "world", root / "world")
    shutil.copytree(REPO / ".gitsheets", root / ".gitsheets")
    return WorldCopy(root)
