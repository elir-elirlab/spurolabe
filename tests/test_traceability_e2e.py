"""End-to-end traceability and V&V traffic-light tests across TaskApp and synthetic cases."""

from __future__ import annotations

from pathlib import Path

from spurolabe.config import load_config
from spurolabe.model import validate_ir
from spurolabe.service import AnalysisOptions, run_analysis

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"


# @req REQ-MOD-0003
def test_task_app_polyglot_e2e_traceability_and_provenance() -> None:
    """Verify TaskApp produces expected pass/warn/unlinked counts, impl_links, and provenance."""
    config = load_config(TASK_APP_ROOT)
    result = run_analysis(TASK_APP_ROOT, config, AnalysisOptions())
    ir = result.ir

    assert validate_ir(ir) == []
    counts = ir["summary"]["counts"]
    assert counts["leaf_requirements_total"] == 5
    assert counts["pass"] == 3
    assert counts["warn"] == 1
    assert counts["fail"] == 0
    assert counts["unlinked"] == 1
    assert counts["test_cases_total"] == 4
    assert counts["orphan_code_links"] == 0
    assert ir["summary"]["ci_gate"]["passed"] is True

    assert ir["provenance"]["test_report_path"] == (
        ".spurolabe/reports/pytest.xml, .spurolabe/reports/vitest.xml"
    )
    assert ir["provenance"]["test_report_timestamp"] is not None

    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-UI-0001"]["overall_status"] == "pass"
    assert reqs["REQ-API-0001"]["overall_status"] == "pass"
    assert reqs["REQ-STR-0001"]["overall_status"] == "pass"
    assert reqs["REQ-API-0002"]["overall_status"] == "warn"
    assert reqs["REQ-API-0002"]["warning_reasons"] == ["W2_NO_MODEL_ALLOCATION"]
    assert reqs["REQ-UI-0002"]["overall_status"] == "unlinked"
    assert reqs["REQ-SYS-0001"]["overall_status"] == "unlinked"


def test_task_app_with_failing_junit_override_blocks_ci(tmp_path: Path) -> None:
    """Verify a failing JUnit XML passed via --junit turns a requirement to fail and blocks CI."""
    fail_xml = tmp_path / "failing.xml"
    fail_xml.write_text(
        """<?xml version="1.0"?>
<testsuite name="pytest" tests="1">
  <testcase classname="tests.test_task_store" name="test_persist_tasks"
            file="tests/test_task_store.py" time="0.002">
    <failure message="AssertionError">assert 0 == 1</failure>
  </testcase>
</testsuite>
""",
        encoding="utf-8",
    )

    config = load_config(TASK_APP_ROOT)
    result = run_analysis(
        TASK_APP_ROOT,
        config,
        AnalysisOptions(junit_patterns=(str(fail_xml),)),
    )
    ir = result.ir
    assert validate_ir(ir) == []
    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-STR-0001"]["overall_status"] == "fail"
    assert ir["summary"]["counts"]["fail"] == 1
    assert ir["summary"]["ci_gate"]["passed"] is False
    assert ir["summary"]["ci_gate"]["exit_code"] == 1


def test_warning_reasons_w1_w3_w4_w5_and_orphan_gate(tmp_path: Path) -> None:
    """Cover W1_NO_IMPL_LINK, W3_PARTIAL_SKIP, W4_NON_LEAF_CODE_TAG, W5 rollup, and orphans."""
    (tmp_path / ".spurolabe" / "model").mkdir(parents=True)
    (tmp_path / ".spurolabe" / "reports").mkdir(parents=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    (tmp_path / ".spurolabe" / "config.toml").write_text(
        'model_paths = [".spurolabe/model"]\nsrc_paths = ["src"]\ntest_paths = ["tests"]\n'
        'junit_xml = [".spurolabe/reports/*.xml"]\n',
        encoding="utf-8",
    )
    (tmp_path / ".spurolabe" / "model" / "system.sysml").write_text(
        """
package WarnDemo {
    part def AppDef {
        perform action <'FUNC-APP-0001'> noImplFeature;
        perform action <'FUNC-APP-0002'> hasImplFeature;
    }
    part <'FUNC-SYS-0001'> app : AppDef;
    requirement <'REQ-SYS-0001'> rootReq {
        requirement <'REQ-APP-0001'> noImplReq;
        requirement <'REQ-APP-0002'> partialSkipReq;
    }
    allocate app.noImplFeature to rootReq.noImplReq;
    allocate app.hasImplFeature to rootReq.partialSkipReq;
}
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "src" / "app.py").write_text(
        "# @func FUNC-APP-0002\n# @func FUNC-ORP-9999\ndef impl_fn():\n    return 1\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_app.py").write_text(
        """
# @req REQ-APP-0001
def test_w1():
    assert True

# @req REQ-APP-0002
def test_w3():
    assert True

# @req REQ-SYS-0001
def test_w4_parent():
    assert True
""".lstrip(),
        encoding="utf-8",
    )
    (tmp_path / ".spurolabe" / "reports" / "pytest.xml").write_text(
        """<?xml version="1.0"?>
<testsuite name="pytest" tests="4">
  <testcase classname="tests.test_app" name="test_w1" file="tests/test_app.py" time="0.001" />
  <testcase classname="tests.test_app" name="test_w3[pass]" file="tests/test_app.py" time="0.001" />
  <testcase classname="tests.test_app" name="test_w3[skip]" file="tests/test_app.py" time="0.001">
    <skipped message="env" />
  </testcase>
  <testcase classname="tests.test_app" name="test_w4_parent"
            file="tests/test_app.py" time="0.001" />
</testsuite>
""",
        encoding="utf-8",
    )

    config = load_config(tmp_path)
    ir = run_analysis(tmp_path, config, AnalysisOptions()).ir

    assert validate_ir(ir) == []
    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-APP-0001"]["overall_status"] == "warn"
    assert reqs["REQ-APP-0001"]["warning_reasons"] == ["W1_NO_IMPL_LINK"]
    assert reqs["REQ-APP-0002"]["overall_status"] == "warn"
    assert reqs["REQ-APP-0002"]["warning_reasons"] == ["W3_PARTIAL_SKIP"]
    assert reqs["REQ-SYS-0001"]["overall_status"] == "warn"
    assert reqs["REQ-SYS-0001"]["warning_reasons"] == ["W4_NON_LEAF_CODE_TAG"]

    # Orphan @func link blocks CI gate even when all requirements warn/pass.
    assert ir["summary"]["counts"]["orphan_code_links"] == 1
    assert ir["summary"]["ci_gate"]["passed"] is False
    assert ir["summary"]["ci_gate"]["exit_code"] == 1


def test_parent_w5_child_warn_rollup(tmp_path: Path) -> None:
    """Verify parent requirement records W5_CHILD_WARN_ROLLUP when children only warn."""
    (tmp_path / ".spurolabe" / "model").mkdir(parents=True)
    (tmp_path / ".spurolabe" / "reports").mkdir(parents=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    (tmp_path / ".spurolabe" / "config.toml").write_text(
        'model_paths = [".spurolabe/model"]\nsrc_paths = ["src"]\ntest_paths = ["tests"]\n'
        'junit_xml = [".spurolabe/reports/*.xml"]\n',
        encoding="utf-8",
    )
    (tmp_path / ".spurolabe" / "model" / "system.sysml").write_text(
        """
package RollupDemo {
    part def AppDef {
        perform action <'FUNC-APP-0001'> noImplFeature;
    }
    part <'FUNC-SYS-0001'> app : AppDef;
    requirement <'REQ-SYS-0001'> rootReq {
        requirement <'REQ-APP-0001'> childReq;
    }
    allocate app.noImplFeature to rootReq.childReq;
}
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_app.py").write_text(
        "# @req REQ-APP-0001\ndef test_child():\n    assert True\n",
        encoding="utf-8",
    )
    (tmp_path / ".spurolabe" / "reports" / "pytest.xml").write_text(
        '<?xml version="1.0"?><testsuite name="pytest" tests="1">'
        '<testcase classname="tests.test_app" name="test_child" '
        'file="tests/test_app.py" time="0.001" />'
        "</testsuite>",
        encoding="utf-8",
    )

    ir = run_analysis(tmp_path, load_config(tmp_path)).ir
    assert validate_ir(ir) == []
    reqs = {r["req_id"]: r for r in ir["requirements"]}
    assert reqs["REQ-APP-0001"]["overall_status"] == "warn"
    assert reqs["REQ-SYS-0001"]["overall_status"] == "warn"
    assert reqs["REQ-SYS-0001"]["warning_reasons"] == ["W5_CHILD_WARN_ROLLUP"]
    assert ir["summary"]["ci_gate"]["exit_code"] == 0
