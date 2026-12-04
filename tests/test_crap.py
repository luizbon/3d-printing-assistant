"""Unit tests for scripts/dev/crap.py."""

import io
import json
from types import SimpleNamespace

import pytest

from scripts.dev import crap
from scripts.dev.crap import (
    crap_score,
    extract_blocks,
    find_offenders,
    function_coverage,
    load_coverage,
    report,
    run_radon,
)


def test_crap_score_formula():
    assert crap_score(1, 1.0) == pytest.approx(1.0)
    assert crap_score(5, 1.0) == pytest.approx(5.0)
    assert crap_score(5, 0.0) == pytest.approx(30.0)
    assert crap_score(6, 0.0) == pytest.approx(42.0)
    assert crap_score(10, 0.5) == pytest.approx(100 * 0.125 + 10)


def test_function_coverage_ranges_and_zero_lines():
    executed = {1, 10, 11, 12, 30}
    missing = {13, 40}
    assert function_coverage(10, 15, executed, missing) == pytest.approx(0.75)
    assert function_coverage(20, 25, executed, missing) == pytest.approx(1.0)


def test_extract_blocks_and_find_offenders():
    radon_data = {
        "scripts/example.py": [
            {"type": "class", "name": "Foo", "lineno": 1, "endline": 30, "complexity": 9},
            {
                "type": "method",
                "classname": "Foo",
                "name": "risky",
                "lineno": 2,
                "endline": 10,
                "complexity": 6,
            },
            {"type": "function", "name": "safe", "lineno": 12, "endline": 20, "complexity": 2},
        ]
    }
    cov_data = {
        "files": {
            "abs/path/scripts/example.py": {
                "executed_lines": [12, 13],
                "missing_lines": [3, 4],
            }
        }
    }
    records = extract_blocks(radon_data, cov_data)
    assert [r["name"] for r in records] == ["Foo.risky", "safe"]
    assert records[0]["crap"] == pytest.approx(42.0)
    assert records[1]["crap"] == pytest.approx(2.0)

    offenders = find_offenders(records, threshold=30.0)
    assert len(offenders) == 1
    assert offenders[0]["name"] == "Foo.risky"


def test_run_radon_and_load_coverage(tmp_path):
    cov_file = tmp_path / ".coverage.json"
    cov_file.write_text('{"files": {}}')
    assert load_coverage(cov_file) == {"files": {}}

    with pytest.raises(FileNotFoundError):
        load_coverage(tmp_path / "missing.json")

    def ok_runner(cmd, **kw):
        return SimpleNamespace(returncode=0, stdout='{"a.py": []}', stderr="")

    assert run_radon("scripts", runner=ok_runner) == {"a.py": []}

    def fail_runner(cmd, **kw):
        return SimpleNamespace(returncode=1, stdout="", stderr="boom")

    with pytest.raises(RuntimeError, match="boom"):
        run_radon("scripts", runner=fail_runner)


def test_report_and_main(tmp_path):
    cov_file = tmp_path / ".coverage.json"
    cov_file.write_text(
        json.dumps({"files": {"scripts/a.py": {"executed_lines": [1, 2], "missing_lines": []}}})
    )
    radon_payload = json.dumps(
        {
            "scripts/a.py": [
                {"type": "function", "name": "ok_fn", "lineno": 1, "endline": 2, "complexity": 2}
            ]
        }
    )

    def ok_runner(cmd, **kw):
        return SimpleNamespace(returncode=0, stdout=radon_payload, stderr="")

    assert crap.main([str(cov_file)], runner=ok_runner) == 0
    assert crap.main([str(tmp_path / "nope.json")], runner=ok_runner) == 1

    out, err = io.StringIO(), io.StringIO()
    bad_rec = [{"crap": 42.0, "complexity": 6, "coverage": 0.0, "file": "a.py", "lineno": 1, "name": "bad"}]
    assert report(bad_rec, threshold=30.0, out=out, err=err) == 1
    assert "bad" in err.getvalue()
