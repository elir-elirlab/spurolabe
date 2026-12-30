"""Three-tier matcher linking scanned @req tests with JUnit XML execution results."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from spurolabe.model.code_scanner import ScannedTest
from spurolabe.model.junit_parser import JUnitTestCase


@dataclass(slots=True)
class TestMatchResult:
    """Matched TestCase entries and any ambiguity diagnostics."""

    # Prevent pytest from treating this dataclass as a test suite when imported.
    __test__ = False

    test_cases: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    structural_errors: int = 0


def _candidate_names(raw_name: str) -> list[str]:
    """Generate normalized test-name candidates across pytest and Vitest formats."""
    candidates: list[str] = []

    def _add(value: str) -> None:
        cleaned = value.strip()
        if cleaned and cleaned not in candidates:
            candidates.append(cleaned)

    _add(raw_name)

    # Strip pytest parametrized suffix such as 'test_create[case1]'.
    if "[" in raw_name and raw_name.endswith("]"):
        _add(raw_name[: raw_name.index("[")])

    # Extract leaf test title from Vitest 'Describe > Sub > it title' names.
    if " > " in raw_name:
        leaf = raw_name.split(" > ")[-1].strip()
        _add(leaf)
        if "[" in leaf and leaf.endswith("]"):
            _add(leaf[: leaf.index("[")])

    # Handle nodeid-style 'module::test_name' strings if emitted by a runner.
    if "::" in raw_name:
        tail = raw_name.split("::")[-1].strip()
        _add(tail)
        if "[" in tail and tail.endswith("]"):
            _add(tail[: tail.index("[")])

    return candidates


def _normalize_file_attr(raw_file: str) -> str:
    """Normalize JUnit 'file' attribute into a slash-separated relative path."""
    norm = raw_file.replace("\\", "/").strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _file_matches(junit_file: str, scanned_file: str) -> bool:
    """Check whether a JUnit 'file' attribute matches a scanned repo-relative path."""
    norm = _normalize_file_attr(junit_file)
    if not norm:
        return False
    if norm == scanned_file:
        return True
    # Support absolute paths emitted by some runners by checking trailing repo path.
    if norm.startswith("/") and norm.endswith("/" + scanned_file):
        return True
    return scanned_file.endswith("/" + norm)


def _classname_matches_file(classname: str, scanned_file: str) -> bool:
    """Check whether a JUnit 'classname' corresponds to a scanned test file."""
    if not classname:
        return False
    norm_cls = _normalize_file_attr(classname)
    if norm_cls == scanned_file or scanned_file.endswith("/" + norm_cls):
        return True

    # Convert Python file path 'tests/test_api.py' -> dotted module 'tests.test_api'.
    file_no_ext = (
        scanned_file[:-3]
        if scanned_file.endswith(".py")
        else str(Path(scanned_file).with_suffix(""))
    )
    dotted_file = file_no_ext.replace("/", ".")

    # Match full module path or module prefix of 'package.module.TestClass'.
    parts = classname.split(".")
    for end in range(len(parts), 0, -1):
        prefix = ".".join(parts[:end])
        if prefix == dotted_file or dotted_file.endswith("." + prefix):
            return True
    return False


# @func FUNC-MOD-0003
def match_test_results(
    scanned_tests: Sequence[ScannedTest],
    junit_cases: Sequence[JUnitTestCase],
) -> TestMatchResult:
    """Match scanned @req test definitions against parsed JUnit XML test cases."""
    results_by_test_id: dict[str, list[dict[str, Any]]] = {st.test_id: [] for st in scanned_tests}
    diagnostics: list[dict[str, Any]] = []
    structural_errors = 0
    seen_ambiguous_keys: set[tuple[str, str]] = set()

    for jc in junit_cases:
        names = _candidate_names(jc.name)
        name_matched = [st for st in scanned_tests if st.symbol in names]
        if not name_matched:
            continue

        chosen: ScannedTest | None = None

        # Tier 1: match by JUnit file attribute + test name.
        if jc.file:
            tier1 = [st for st in name_matched if _file_matches(jc.file, st.file)]
            if len(tier1) == 1:
                chosen = tier1[0]
            elif len(tier1) > 1:
                key = (jc.file, jc.name)
                if key not in seen_ambiguous_keys:
                    seen_ambiguous_keys.add(key)
                    structural_errors += 1
                    diagnostics.append(
                        {
                            "severity": "error",
                            "source": "test_matcher",
                            "code": "AMBIGUOUS_TEST_MATCH",
                            "message": (
                                f"Multiple @req test definitions named '{jc.name}' "
                                f"matched file '{jc.file}'."
                            ),
                            "location": {
                                "file": tier1[0].file,
                                "line": tier1[0].line,
                                "column": None,
                                "end_line": None,
                                "end_column": None,
                            },
                        }
                    )
                continue

        # Tier 2: match by JUnit classname + test name.
        if chosen is None and jc.classname:
            tier2 = [st for st in name_matched if _classname_matches_file(jc.classname, st.file)]
            if len(tier2) == 1:
                chosen = tier2[0]
            elif len(tier2) > 1:
                key = (jc.classname, jc.name)
                if key not in seen_ambiguous_keys:
                    seen_ambiguous_keys.add(key)
                    structural_errors += 1
                    diagnostics.append(
                        {
                            "severity": "error",
                            "source": "test_matcher",
                            "code": "AMBIGUOUS_TEST_MATCH",
                            "message": (
                                f"Multiple @req test definitions named '{jc.name}' "
                                f"matched classname '{jc.classname}'."
                            ),
                            "location": {
                                "file": tier2[0].file,
                                "line": tier2[0].line,
                                "column": None,
                                "end_line": None,
                                "end_column": None,
                            },
                        }
                    )
                continue

        # Tier 3: unique global name match across all scanned tests.
        if chosen is None:
            if len(name_matched) == 1:
                chosen = name_matched[0]
            else:
                key = (jc.classname, jc.name)
                if key not in seen_ambiguous_keys:
                    seen_ambiguous_keys.add(key)
                    structural_errors += 1
                    diagnostics.append(
                        {
                            "severity": "error",
                            "source": "test_matcher",
                            "code": "AMBIGUOUS_TEST_MATCH",
                            "message": (
                                f"Ambiguous JUnit test '{jc.name}' matched "
                                f"{len(name_matched)} @req test definitions."
                            ),
                            "location": {
                                "file": name_matched[0].file,
                                "line": name_matched[0].line,
                                "column": None,
                                "end_line": None,
                                "end_column": None,
                            },
                        }
                    )
                continue

        result_name = f"{jc.classname}::{jc.name}" if jc.classname else jc.name
        results_by_test_id[chosen.test_id].append(
            {
                "name": result_name,
                "status": jc.status,
                "duration_ms": jc.duration_ms,
                "message": jc.message,
            }
        )

    test_cases: list[dict[str, Any]] = []
    for st in sorted(scanned_tests, key=lambda item: item.test_id):
        matched_results = results_by_test_id.get(st.test_id, [])
        test_cases.append(
            {
                "test_id": st.test_id,
                "req_ids": list(st.req_ids),
                "file": st.file,
                "line": st.line,
                "symbol": st.symbol,
                "snippet": st.snippet,
                "snippet_truncated": st.snippet_truncated,
                "execution_status": "executed" if matched_results else "not_executed",
                "results": matched_results,
            }
        )

    return TestMatchResult(
        test_cases=test_cases,
        diagnostics=diagnostics,
        structural_errors=structural_errors,
    )
