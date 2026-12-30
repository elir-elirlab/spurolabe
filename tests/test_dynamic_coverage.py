"""Tests for Phase 2 dynamic line-coverage integration (Cobertura XML / LCOV / U4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import (
    DEFAULT_CODE_ATTRIBUTION_COVERAGE_REPORTS,
    CodeAttributionConfig,
    ConfigValidationError,
    load_config,
)
from spurolabe.model import (
    analyze_code_attribution,
    build_ir,
    compute_semantic_diff,
    parse_coverage_reports,
    parse_junit_reports,
    validate_ir,
)
from spurolabe.model.ir_builder import apply_baseline_regression_gate
from spurolabe.model.opensysml_adapter import ModelExtractResult

runner = CliRunner()


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _minimal_model(root: Path) -> None:
    _write(
        root / ".spurolabe" / "config.toml",
        """
model_paths = [".spurolabe/model"]
src_paths = ["src"]
test_paths = ["tests"]
junit_xml = [".spurolabe/reports/junit/*.xml"]
strict = false

[code_attribution]
mode = "reachability"
scope = "all"
enforcement = "warn"
coverage_enforcement = "warn"
""",
    )
    _write(
        root / ".spurolabe" / "model" / "system.sysml",
        """
package CovApp {
    part def EngineDef {
        perform action <'FUNC-ENG-0001'> runEngine {
            doc /* Execute engine task. */
        }
        perform action <'FUNC-ENG-0002'> unusedEngine {
            doc /* Secondary engine task. */
        }
    }
    part app : EngineDef {
        doc /* Root application part. */
    }
    requirement <'REQ-ENG-0001'> engineReq {
        doc /* Engine task runs cleanly. */
    }
    allocate app.runEngine to engineReq;
    allocate app.unusedEngine to engineReq;
}
""",
    )


# @req REQ-MOD-0017
def test_config_default_coverage_reports_and_validation(tmp_path: Path) -> None:
    """Default config uses Pattern 2 coverage globs and rejects invalid coverage_enforcement."""
    cfg_path = _write(
        tmp_path / ".spurolabe" / "config.toml",
        "model_paths = ['.spurolabe/model']\n",
    )
    cfg = load_config(tmp_path)
    assert cfg.junit_xml == [".spurolabe/reports/junit/*.xml"]
    assert cfg.code_attribution.coverage_reports == DEFAULT_CODE_ATTRIBUTION_COVERAGE_REPORTS
    assert cfg.code_attribution.coverage_enforcement == "warn"

    cfg_path.write_text(
        "[code_attribution]\ncoverage_enforcement = 'invalid_mode'\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigValidationError, match="coverage_enforcement"):
        load_config(tmp_path)


# @req REQ-MOD-0017
def test_junit_parser_skips_cobertura_coverage_xml(tmp_path: Path) -> None:
    """JUnit parser defensively ignores Cobertura XML files with root tag <coverage>."""
    _write(
        tmp_path / "reports" / "coverage.xml",
        """<?xml version="1.0" ?>
<coverage version="7.0" line-rate="0.5">
  <packages>
    <package name="pkg">
      <classes>
        <class name="mod.py" filename="src/mod.py">
          <lines><line number="1" hits="1"/></lines>
        </class>
      </classes>
    </package>
  </packages>
</coverage>
""",
    )
    _write(
        tmp_path / "reports" / "pytest.xml",
        """<?xml version="1.0" ?>
<testsuite name="pytest" tests="1">
  <testcase classname="tests.test_mod" name="test_ok" file="tests/test_mod.py" time="0.01"/>
</testsuite>
""",
    )
    res = parse_junit_reports(tmp_path, ["reports/*.xml"])
    assert len(res.cases) == 1
    assert res.cases[0].name == "test_ok"
    assert res.report_path == "reports/pytest.xml"
    assert res.diagnostics == []


# @req REQ-MOD-0017
def test_coverage_parser_cobertura_sources_merge_and_errors(tmp_path: Path) -> None:
    """Cobertura parser resolves <sources>, avoids <methods> double-count, merges, and warns."""
    _write(tmp_path / "src" / "pkg" / "mod.py", "def f():\n    return 1\n")
    _write(
        tmp_path / "cov" / "r1.xml",
        """<?xml version="1.0" ?>
<coverage version="7.0">
  <sources><source>src</source></sources>
  <packages><package name="pkg"><classes>
    <class name="mod.py" filename="pkg/mod.py">
      <methods><method name="f"><lines><line number="2" hits="9"/></lines></method></methods>
      <lines>
        <line number="1" hits="1"/>
        <line number="2" hits="0"/>
      </lines>
    </class>
  </classes></package></packages>
</coverage>
""",
    )
    _write(
        tmp_path / "cov" / "r2.xml",
        """<?xml version="1.0" ?>
<coverage version="7.0">
  <packages><package name="pkg"><classes>
    <class name="mod.py" filename="src/pkg/mod.py">
      <lines>
        <line number="1" hits="0"/>
        <line number="2" hits="3"/>
      </lines>
    </class>
  </classes></package></packages>
</coverage>
""",
    )
    _write(tmp_path / "cov" / "bad.xml", "<testsuite name='wrong'/>")
    _write(tmp_path / "cov" / "corrupt.info", "not a valid lcov file\n")

    known = {"src/pkg/mod.py"}
    result = parse_coverage_reports(
        tmp_path,
        ["cov/*.xml", "cov/*.info", "cov/missing_*.xml"],
        known_files=known,
        src_paths=["src"],
        explicit_patterns=True,
    )
    assert result.report_paths == ["cov/r1.xml", "cov/r2.xml"]
    # Within r1, direct <lines> takes precedence over <methods>, so line 2 = 0 + 3 = 3.
    assert result.file_lines["src/pkg/mod.py"] == {1: 1, 2: 3}
    codes = sorted(d["code"] for d in result.diagnostics)
    assert codes == [
        "COVERAGE_REPORT_NOT_FOUND",
        "INVALID_COVERAGE_REPORT",
        "INVALID_COVERAGE_REPORT",
    ]


# @req REQ-MOD-0017
def test_coverage_parser_lcov_polyglot_merge(tmp_path: Path) -> None:
    """LCOV parser merges line hits across Python, TS, Rust, and C++ source files."""
    files = [
        "src/app.py",
        "src/ui.ts",
        "src/core.rs",
        "src/math.cpp",
    ]
    for rel in files:
        _write(tmp_path / rel, "// placeholder\n")

    _write(
        tmp_path / "cov" / "front.info",
        "\n".join(
            [
                "TN:",
                "SF:src/ui.ts",
                "DA:1,2",
                "DA:2,0",
                "end_of_record",
                "SF:src/core.rs",
                "DA:1,1",
                "end_of_record",
            ]
        )
        + "\n",
    )
    _write(
        tmp_path / "cov" / "native.lcov",
        "\n".join(
            [
                "SF:math.cpp",
                "DA:1,0",
                "DA:2,0",
                "end_of_record",
                "SF:app.py",
                "DA:1,4",
                "end_of_record",
            ]
        )
        + "\n",
    )

    res = parse_coverage_reports(
        tmp_path,
        ["cov/*.info", "cov/*.lcov"],
        known_files=set(files),
        src_paths=["src"],
    )
    assert res.file_lines["src/ui.ts"] == {1: 2, 2: 0}
    assert res.file_lines["src/core.rs"] == {1: 1}
    assert res.file_lines["src/math.cpp"] == {1: 0, 2: 0}
    assert res.file_lines["src/app.py"] == {1: 4}
    assert res.diagnostics == []


# @req REQ-MOD-0017
def test_python_def_line_import_hit_and_nested_child_span_exclusion(tmp_path: Path) -> None:
    """Import-time `def`-line hits and nested helper hits do not mask uncovered outer bodies."""
    _write(
        tmp_path / "src" / "service.py",
        """# @func FUNC-ENG-0001
def outer_fn():
    def inner_fn():
        return 1
    x = 2
    return x

# @func FUNC-ENG-0002
def executed_fn():
    return 10
""",
    )
    _write(
        tmp_path / "src" / "uncollected.py",
        """# @func FUNC-ENG-0003
def never_measured():
    return 99
""",
    )
    _write(
        tmp_path / "src" / "stray.py",
        """def active_stray():
    return 1

def dead_stray():
    return 2
""",
    )
    # Line 2 is `def outer_fn():` hit at import time; lines 3-4 are inner_fn; lines 5-6 are 0 hits.
    # Lines 9-10 are executed_fn (hit=1). uncollected.py is absent -> not_collected (no U4).
    _write(
        tmp_path / "cov" / "coverage.xml",
        """<?xml version="1.0" ?>
<coverage version="7.0">
  <packages><package name="src"><classes>
    <class name="service.py" filename="src/service.py">
      <lines>
        <line number="2" hits="1"/>
        <line number="4" hits="1"/>
        <line number="5" hits="0"/>
        <line number="6" hits="0"/>
        <line number="9" hits="1"/>
        <line number="10" hits="1"/>
      </lines>
    </class>
    <class name="stray.py" filename="src/stray.py">
      <lines>
        <line number="1" hits="1"/>
        <line number="2" hits="1"/>
        <line number="4" hits="1"/>
        <line number="5" hits="0"/>
      </lines>
    </class>
  </classes></package></packages>
</coverage>
""",
    )
    cfg = CodeAttributionConfig(
        mode="reachability",
        scope="all",
        enforcement="warn",
        coverage_reports=["cov/*.xml"],
        coverage_enforcement="warn",
    )
    result = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-ENG-0001", "FUNC-ENG-0002", "FUNC-ENG-0003"},
        config=cfg,
        func_to_req_ids={"FUNC-ENG-0001": ["REQ-ENG-0001"]},
    )
    assert result.payload is not None
    dyn = result.payload["dynamic_coverage"]
    assert dyn["enabled"] is True
    assert dyn["summary"]["lines_total"] == 10
    assert dyn["summary"]["lines_covered"] == 7
    assert dyn["summary"]["line_rate"] == 0.7
    assert dyn["summary"]["uncovered_attributed_symbols"] == 1

    u4_items = [f for f in result.payload["findings"] if f["code"] == "U4_UNCOVERED_BEHAVIOR"]
    assert len(u4_items) == 1
    assert u4_items[0]["symbol"] == "outer_fn"
    assert u4_items[0]["dynamic_coverage"] == {
        "status": "uncovered",
        "hit_lines": 0,
        "total_lines": 2,
        "reaching_func_ids": ["FUNC-ENG-0001"],
        "linked_req_ids": ["REQ-ENG-0001"],
    }

    # Unmodeled file U1 aggregates whole file hits (3/4 covered -> status="covered").
    u1_stray = next(f for f in result.payload["findings"] if f["code"] == "U1_UNMODELED_FILE")
    assert u1_stray["dynamic_coverage"]["status"] == "covered"
    assert u1_stray["dynamic_coverage"]["hit_lines"] == 3
    assert u1_stray["dynamic_coverage"]["total_lines"] == 4


# @req REQ-MOD-0017
def test_u1_u3_enrichment_active_stray_vs_dead_code(tmp_path: Path) -> None:
    """U3 findings inside modeled files distinguish covered vs uncovered vs not_collected."""
    _write(
        tmp_path / "src" / "mix.py",
        """# @func FUNC-ENG-0001
def modeled():
    return 1

def active_stray():
    return 2

def dead_stray():
    return 3
""",
    )
    _write(
        tmp_path / "cov" / "lcov.info",
        "\n".join(
            [
                "SF:src/mix.py",
                "DA:3,1",
                "DA:6,2",
                "DA:9,0",
                "end_of_record",
            ]
        )
        + "\n",
    )
    cfg = CodeAttributionConfig(coverage_reports=["cov/lcov.info"])
    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-ENG-0001"},
        config=cfg,
    )
    assert res.payload is not None
    by_sym = {f["symbol"]: f["dynamic_coverage"] for f in res.payload["findings"]}
    assert by_sym["active_stray"]["status"] == "covered"
    assert by_sym["active_stray"]["hit_lines"] == 1
    assert by_sym["dead_stray"]["status"] == "uncovered"
    assert by_sym["dead_stray"]["hit_lines"] == 0


# @req REQ-MOD-0017
def test_coverage_enforcement_fail_and_fail_on_new_gate(tmp_path: Path) -> None:
    """build_ir and apply_baseline_regression_gate enforce U4 fail and fail_on_new modes."""
    extract = ModelExtractResult(
        opensysml_version="0.14.0",
        model_files=[".spurolabe/model/system.sysml"],
        model_valid=True,
        structural_errors=0,
    )
    base_attr = {
        "policy": {
            "mode": "reachability",
            "scope": "all",
            "enforcement": "warn",
            "coverage_enforcement": "warn",
        },
        "metrics": {
            "total_files": 1,
            "modeled_files": 1,
            "unmodeled_files": 0,
            "ignored_files": 0,
            "total_executable_symbols": 2,
            "direct_symbols": 2,
            "lexical_symbols": 0,
            "transitive_symbols": 0,
            "ignored_symbols": 0,
            "unmodeled_symbols": 0,
            "unmodeled_entrypoints": 0,
            "attribution_ratio": 1.0,
        },
        "findings": [],
        "ignored": [],
        "file_func_map": {},
        "dynamic_coverage": {
            "enabled": True,
            "report_paths": ["cov.xml"],
            "summary": {
                "lines_total": 10,
                "lines_covered": 10,
                "line_rate": 1.0,
                "uncovered_attributed_symbols": 0,
            },
        },
    }
    curr_attr = json.loads(json.dumps(base_attr))
    curr_attr["policy"]["coverage_enforcement"] = "fail"
    curr_attr["findings"] = [
        {
            "finding_id": "src/a.py::fn::uncovered",
            "code": "U4_UNCOVERED_BEHAVIOR",
            "kind": "uncovered_behavior",
            "file": "src/a.py",
            "line": 1,
            "end_line": 3,
            "symbol": "fn",
            "visibility": "public",
            "language": "python",
            "is_changed_in_git": False,
            "dynamic_coverage": {
                "status": "uncovered",
                "hit_lines": 0,
                "total_lines": 2,
                "reaching_func_ids": ["FUNC-ENG-0001"],
                "linked_req_ids": ["REQ-ENG-0001"],
            },
        }
    ]
    curr_attr["dynamic_coverage"]["summary"] = {
        "lines_total": 10,
        "lines_covered": 8,
        "line_rate": 0.8,
        "uncovered_attributed_symbols": 1,
    }

    base_ir = build_ir(extract, tmp_path, code_attribution=base_attr)
    fail_ir = build_ir(extract, tmp_path, code_attribution=curr_attr)
    assert validate_ir(base_ir) == []
    assert validate_ir(fail_ir) == []
    assert fail_ir["summary"]["ci_gate"]["passed"] is False
    assert any(
        "coverage_enforcement=fail" in r for r in fail_ir["summary"]["ci_gate"]["blocking_reasons"]
    )

    # fail_on_new blocks when baseline diff reports added_uncovered, unless --allow-regression.
    curr_attr["policy"]["coverage_enforcement"] = "fail_on_new"
    new_ir = build_ir(extract, tmp_path, code_attribution=curr_attr)
    new_ir["diff"] = compute_semantic_diff(base_ir, new_ir)
    assert validate_ir(new_ir) == []
    assert new_ir["diff"]["code_attribution"]["added_uncovered"] == ["src/a.py::fn::uncovered"]
    assert new_ir["diff"]["code_attribution"]["line_rate_delta"] == -0.2

    apply_baseline_regression_gate(new_ir, allow_regression=False)
    assert new_ir["summary"]["ci_gate"]["passed"] is False
    assert any(
        "New uncovered attributed behaviors" in r
        for r in new_ir["summary"]["ci_gate"]["blocking_reasons"]
    )

    allowed_ir = build_ir(extract, tmp_path, code_attribution=curr_attr)
    allowed_ir["diff"] = compute_semantic_diff(base_ir, allowed_ir)
    apply_baseline_regression_gate(allowed_ir, allow_regression=True)
    assert allowed_ir["summary"]["ci_gate"]["passed"] is True


# @req REQ-MOD-0017
def test_cli_check_coverage_and_fail_on_uncovered(tmp_path: Path) -> None:
    """CLI `spurolabe check --coverage` reports Dynamic Coverage and gates --fail-on-uncovered."""
    _minimal_model(tmp_path)
    _write(
        tmp_path / "src" / "engine.py",
        """# @func FUNC-ENG-0001
def run_engine():
    return 1

# @func FUNC-ENG-0002
def unused_engine():
    return 2
""",
    )
    _write(
        tmp_path / "tests" / "test_engine.py",
        """# @req REQ-ENG-0001
def test_engine():
    assert True
""",
    )
    _write(
        tmp_path / ".spurolabe" / "reports" / "junit" / "pytest.xml",
        """<?xml version="1.0" ?>
<testsuite name="pytest" tests="1">
  <testcase classname="tests.test_engine" name="test_engine"
            file="tests/test_engine.py" time="0.01"/>
</testsuite>
""",
    )
    _write(
        tmp_path / ".spurolabe" / "reports" / "coverage" / "coverage.xml",
        """<?xml version="1.0" ?>
<coverage version="7.0">
  <packages><package name="src"><classes>
    <class name="engine.py" filename="src/engine.py">
      <lines>
        <line number="3" hits="1"/>
        <line number="7" hits="0"/>
      </lines>
    </class>
  </classes></package></packages>
</coverage>
""",
    )

    warn_res = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert warn_res.exit_code == 0, warn_res.stdout
    assert "Dynamic Coverage: 50.0% lines (1/2, uncovered_behaviors=1)" in warn_res.stdout
    assert "[U4_UNCOVERED_BEHAVIOR] unused_engine (src/engine.py:6, 0/1 lines)" in warn_res.stdout
    # U4 must be deduplicated from generic Diagnostics counter.
    assert "Diagnostics: 0 |" in warn_res.stdout

    fail_res = runner.invoke(app, ["check", "--fail-on-uncovered", "--workspace", str(tmp_path)])
    assert fail_res.exit_code == 1
    assert "--fail-on-uncovered" in fail_res.stdout

    # Explicit --coverage pointing at missing pattern emits COVERAGE_REPORT_NOT_FOUND.
    miss_res = runner.invoke(
        app,
        ["check", "--coverage", "missing/*.xml", "--workspace", str(tmp_path)],
    )
    assert miss_res.exit_code == 0
    assert "COVERAGE_REPORT_NOT_FOUND" in miss_res.stdout
