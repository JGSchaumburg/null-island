"""The words for vehicles outside scheduled service (specs/behaviors/non-revenue.md#rule): deadhead, pull-out,
pull-in and non-revenue. The owner decided on 2026-12-14 that the earlier phrase for them is not used: a vehicle in
service with nobody on board is in service, not a deadhead. A plan that is done is frozen and keeps its words."""
import re
import subprocess

from conftest import REPO

# Built from parts, so this file does not match itself.
OLD = re.compile("empty" + r"[ _-]?" + "runs?", re.IGNORECASE)


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def frozen(path):
    """A done plan: never edited (plans/README.md)."""
    if not (path.startswith("plans/") and path.endswith(".md")):
        return False
    head = (REPO / path).read_text(encoding="utf-8").split("\n---", 1)[0]
    return "\nstatus: done" in head


def test_no_file_uses_the_old_phrase():
    found = []
    for path in tracked():
        p = REPO / path
        if frozen(path) or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if OLD.search(line):
                found.append(f"{path}:{n}")
    assert found == []


def test_the_viewer_plan_has_its_new_name():
    assert (REPO / "plans" / "viewer-deadheads.md").is_file()
    assert not (REPO / "plans" / ("viewer-" + "empty" + "-runs.md")).exists()
