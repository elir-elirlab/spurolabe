"""Unit tests for JUnit XML parser and three-tier TestMatcher."""

from __future__ import annotations

import os
from pathlib import Path

from spurolabe.model import ScannedTest, match_test_results, parse_junit_reports


# @req REQ-MOD-0003
def test_parse_multiple_junit_xmls_combines_cases_and_picks_latest_mtime(tmp_path: Path) -> None:
    """Verify multi-XML loading joins report paths and records the latest timestamp."""
    reports = tmp_path / ".spurolabe" / "reports"
    reports.mkdir(parents=True)

    older_xml = reports / "pytest.xml"
    newer_xml = reports / "vitest.xml"

    older_xml.write_text(
        """<?xml version="1.0"?>
<testsuite name="pytest" tests="2">
  <testcase classname="tests.test_api" name="test_ok[1]" file="tests/test_api.py" time="0.010" />
  <testcase classname="tests.test_api" name="test_ok[2]" file="tests/test_api.py" time="0.020">
    <skipped message="wip" />
  </testcase>
</testsuite>
""",
        encoding="utf-8",
    )
    newer_xml.write_text(
        """<?xml version="1.0"?>
<testsuites>
  <testsuite name="tests/ui.test.tsx">
    <testcase classname="tests/ui.test.tsx" name="Suite &gt; renders ok" time="0.005" />
  </testsuite>
</testsuites>
""",
        encoding="utf-8",
    )

    os.utime(older_xml, (1_700_000_000, 1_700_000_000))
    os.utime(newer_xml, (1_700_000_500, 1_700_000_500))

    parsed = parse_junit_reports(tmp_path, [".spurolabe/reports/*.xml"])
    assert len(parsed.cases) == 3
    assert parsed.report_path == ".spurolabe/reports/pytest.xml, .spurolabe/reports/vitest.xml"
    assert parsed.report_timestamp is not None
    assert parsed.diagnostics == []

    scanned = [
        ScannedTest(
            test_id="tests/test_api.py::test_ok",
            req_ids=["REQ-API-0001"],
            file="tests/test_api.py",
            line=3,
            symbol="test_ok",
            snippet="def test_ok(): pass",
            snippet_truncated=False,
        ),
        ScannedTest(
            test_id="tests/ui.test.tsx::renders ok",
            req_ids=["REQ-UI-0001"],
            file="tests/ui.test.tsx",
            line=4,
            symbol="renders ok",
            snippet="it('renders ok', () => {})",
            snippet_truncated=False,
        ),
        ScannedTest(
            test_id="tests/test_unrun.py::test_pending",
            req_ids=["REQ-API-0002"],
            file="tests/test_unrun.py",
            line=2,
            symbol="test_pending",
            snippet="def test_pending(): pass",
            snippet_truncated=False,
        ),
    ]

    matched = match_test_results(scanned, parsed.cases)
    assert matched.structural_errors == 0
    assert matched.diagnostics == []

    by_id = {tc["test_id"]: tc for tc in matched.test_cases}
    assert by_id["tests/test_api.py::test_ok"]["execution_status"] == "executed"
    assert [r["status"] for r in by_id["tests/test_api.py::test_ok"]["results"]] == [
        "pass",
        "skip",
    ]
    assert by_id["tests/ui.test.tsx::renders ok"]["execution_status"] == "executed"
    assert by_id["tests/ui.test.tsx::renders ok"]["results"][0]["duration_ms"] == 5.0
    assert by_id["tests/test_unrun.py::test_pending"]["execution_status"] == "not_executed"


def test_matcher_flags_ambiguous_name_collision_and_handles_bad_or_missing_xml(
    tmp_path: Path,
) -> None:
    """Verify AMBIGUOUS_TEST_MATCH, INVALID_JUNIT_XML, and JUNIT_REPORT_NOT_FOUND diagnostics."""
    bad_xml = tmp_path / "broken.xml"
    bad_xml.write_text("<testsuite><broken", encoding="utf-8")

    bad_res = parse_junit_reports(tmp_path, ["broken.xml", "missing_*.xml"], explicit_patterns=True)
    codes = {d["code"] for d in bad_res.diagnostics}
    assert "INVALID_JUNIT_XML" in codes
    assert "JUNIT_REPORT_NOT_FOUND" in codes

    # Two scanned tests share the same symbol across different files without file/classname match.
    scanned = [
        ScannedTest(
            test_id="tests/a.py::test_dup",
            req_ids=["REQ-API-0001"],
            file="tests/a.py",
            line=1,
            symbol="test_dup",
            snippet="def test_dup(): pass",
            snippet_truncated=False,
        ),
        ScannedTest(
            test_id="tests/b.py::test_dup",
            req_ids=["REQ-API-0002"],
            file="tests/b.py",
            line=1,
            symbol="test_dup",
            snippet="def test_dup(): pass",
            snippet_truncated=False,
        ),
    ]
    from spurolabe.model import JUnitTestCase

    ambiguous = match_test_results(
        scanned,
        [
            JUnitTestCase(
                classname="unrelated.module",
                name="test_dup",
                file=None,
                status="pass",
                duration_ms=1.0,
                message=None,
                source_xml="junit.xml",
            )
        ],
    )
    assert ambiguous.structural_errors == 1
    assert ambiguous.diagnostics[0]["code"] == "AMBIGUOUS_TEST_MATCH"
    assert ambiguous.diagnostics[0]["source"] == "test_matcher"
