"""The validator gate (tools/gtfs-validator/gate.py) on fixture reports.

The fixtures in tests/fixtures/gtfs-validator/ are trimmed validator 9.0.1 reports. The script runs as
CI runs it, in a subprocess, so the exit code is what is tested.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "tools/gtfs-validator/gate.py"
ALLOWLIST = REPO / "tools/gtfs-validator/allowed-notices.txt"
FIXTURES = Path(__file__).resolve().parent / "fixtures/gtfs-validator"


def run(*args):
    return subprocess.run([sys.executable, str(GATE), *map(str, args)], capture_output=True, text=True)


@pytest.mark.parametrize("fixture, code, verdict", [
    ("clean", 0, "gate: PASS, no notices of severity ERROR"),
    ("only-allowed-errors", 0, "gate: PASS, the only ERROR notices are allowed: point_near_origin"),
    ("one-other-error", 1, "gate: FAIL, ERROR notices not in the allowlist: missing_required_field"),
    ("warnings-only", 0, "gate: PASS, no notices of severity ERROR"),
])
def test_gate_on_fixture_reports(fixture, code, verdict):
    r = run(FIXTURES / f"{fixture}.json", "--version", "9.0.1")
    assert r.returncode == code, r.stdout + r.stderr
    assert r.stdout.splitlines()[-1] == verdict


def test_summary_lists_every_code_by_severity_and_marks_the_allowed_ones():
    r = run(FIXTURES / "one-other-error.json")
    assert r.stdout.splitlines()[:4] == [
        "gtfs-validator 9.0.1: 3 notice codes, 303 notices",
        "  ERROR   missing_required_field 1  (fails the gate)",
        "  ERROR   point_near_origin 300  (allowed)",
        "  INFO    service_extends_far_in_the_future 2",
    ]


def test_an_allowed_code_that_is_not_reported_is_noted_not_failed():
    r = run(FIXTURES / "warnings-only.json")
    assert r.returncode == 0
    assert "  note: allowed code point_near_origin was not reported" in r.stdout.splitlines()


def test_the_allowlist_holds_exactly_point_near_origin_with_reason_and_date():
    lines = [line for line in ALLOWLIST.read_text().splitlines() if line.strip() and not line.startswith("#")]
    assert len(lines) == 1
    code, _, reason = lines[0].partition("#")
    assert code.strip() == "point_near_origin"
    assert "2026-12-12" in reason


def test_without_the_allowlist_the_origin_errors_fail(tmp_path):
    empty = tmp_path / "allow.txt"
    empty.write_text("# nothing allowed\n")
    r = run(FIXTURES / "only-allowed-errors.json", "--allow", empty)
    assert r.returncode == 1
    assert "gate: FAIL, ERROR notices not in the allowlist: point_near_origin" in r.stdout


def test_system_errors_fail_the_gate(tmp_path):
    errors = tmp_path / "system_errors.json"
    errors.write_text(json.dumps({"notices": [{"code": "runtime_exception_in_validator_error",
                                               "severity": "ERROR", "totalNotices": 1}]}))
    r = run(FIXTURES / "clean.json", "--system-errors", errors)
    assert r.returncode == 1
    assert "gate: FAIL, the validator reported system errors: runtime_exception_in_validator_error" in r.stdout
    errors.write_text('{"notices": []}')
    assert run(FIXTURES / "clean.json", "--system-errors", errors).returncode == 0


def test_a_report_from_another_validator_version_fails():
    r = run(FIXTURES / "clean.json", "--version", "9.1.0")
    assert r.returncode == 1
    assert "gate: FAIL, report is from validator 9.0.1, not the pinned 9.1.0" in r.stdout


@pytest.mark.parametrize("text, message", [
    ("point_near_origin\n", "has no reason"),
    ("Point Near Origin  # reason\n", "not a notice code"),
])
def test_a_malformed_allowlist_is_refused(tmp_path, text, message):
    bad = tmp_path / "allow.txt"
    bad.write_text(text)
    r = run(FIXTURES / "clean.json", "--allow", bad)
    assert r.returncode == 2
    assert message in r.stderr


def test_a_missing_report_is_refused(tmp_path):
    r = run(tmp_path / "nowhere.json")
    assert r.returncode == 2
    assert "cannot read report" in r.stderr
