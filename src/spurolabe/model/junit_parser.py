"""Multi-file JUnit XML parser supporting pytest and Vitest report dialects."""

from __future__ import annotations

import glob
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

TestResultStatus = Literal["pass", "fail", "error", "skip"]


@dataclass(slots=True)
class JUnitTestCase:
    """Normalized execution record for a single <testcase> element in JUnit XML."""

    classname: str
    name: str
    file: str | None
    status: TestResultStatus
    duration_ms: float | None
    message: str | None
    source_xml: str


@dataclass(slots=True)
class JUnitParseResult:
    """Combined JUnit XML parse output and provenance metadata."""

    cases: list[JUnitTestCase] = field(default_factory=list)
    report_path: str | None = None
    report_timestamp: str | None = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


def _format_location(rel_path: str) -> dict[str, Any] | None:
    """Create an IR Location only when rel_path satisfies RepoRelativePath rules."""
    if not rel_path or rel_path.startswith("/") or "\\" in rel_path:
        return None
    return {
        "file": rel_path,
        "line": 1,
        "column": None,
        "end_line": None,
        "end_column": None,
    }


def _extract_outcome(tc_el: ET.Element) -> tuple[TestResultStatus, str | None]:
    """Map JUnit <failure>/<error>/<skipped> child elements to IR test result status."""
    for tag_name, status in (
        ("failure", "fail"),
        ("error", "error"),
        ("skipped", "skip"),
    ):
        child = tc_el.find(tag_name)
        if child is None:
            continue
        attr_msg = (child.attrib.get("message") or "").strip()
        body_msg = (child.text or "").strip()
        parts = [p for p in (attr_msg, body_msg) if p]
        if len(parts) == 2 and parts[0] == parts[1]:
            parts = [parts[0]]
        message = "\n".join(parts) if parts else None
        return status, message  # type: ignore[return-value]
    return "pass", None


def _parse_duration_ms(raw_time: str | None) -> float | None:
    """Convert JUnit 'time' (seconds) attribute to non-negative milliseconds."""
    if not raw_time:
        return None
    try:
        seconds = float(raw_time)
    except ValueError:
        return None
    if seconds < 0:
        return None
    return round(seconds * 1000.0, 3)


def _to_display_path(xml_path: Path, root: Path) -> str:
    """Return repo-relative POSIX path when inside workspace_root, else full POSIX path."""
    try:
        return xml_path.resolve().relative_to(root).as_posix()
    except ValueError:
        return xml_path.resolve().as_posix()


# @func FUNC-MOD-0003
def parse_junit_reports(
    workspace_root: Path | str,
    patterns: Sequence[str],
    *,
    explicit_patterns: bool = False,
) -> JUnitParseResult:
    """Load and merge all JUnit XML reports matching the configured paths or globs."""
    root = Path(workspace_root).resolve()
    matched_paths: list[Path] = []
    seen_paths: set[Path] = set()
    diagnostics: list[dict[str, Any]] = []

    for raw_pattern in patterns:
        pat = raw_pattern.strip()
        if not pat:
            continue
        pat_path = Path(pat)
        search_pattern = pat if pat_path.is_absolute() else str(root / pat)
        hits = sorted(
            Path(p).resolve()
            for p in glob.glob(search_pattern, recursive=True)
            if Path(p).is_file()
        )
        if not hits and explicit_patterns:
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "test_matcher",
                    "code": "JUNIT_REPORT_NOT_FOUND",
                    "message": f"No JUnit XML files matched '--junit {raw_pattern}'.",
                    "location": None,
                }
            )
        for hit in hits:
            if hit not in seen_paths:
                seen_paths.add(hit)
                matched_paths.append(hit)

    if not matched_paths:
        return JUnitParseResult(diagnostics=diagnostics)

    matched_paths.sort(key=lambda p: _to_display_path(p, root))
    cases: list[JUnitTestCase] = []
    used_display_paths: list[str] = []
    latest_mtime: float | None = None

    for xml_path in matched_paths:
        display_path = _to_display_path(xml_path, root)
        try:
            tree = ET.parse(xml_path)
            mtime = xml_path.stat().st_mtime
        except (ET.ParseError, OSError) as exc:
            diagnostics.append(
                {
                    "severity": "error",
                    "source": "test_matcher",
                    "code": "INVALID_JUNIT_XML",
                    "message": f"Failed to parse JUnit XML '{display_path}': {exc}",
                    "location": _format_location(display_path),
                }
            )
            continue

        xml_root = tree.getroot()
        # Defensively skip Cobertura XML coverage files even if placed beside JUnit XML reports.
        if xml_root.tag.rsplit("}", 1)[-1].lower() == "coverage":
            continue

        used_display_paths.append(display_path)
        if latest_mtime is None or mtime > latest_mtime:
            latest_mtime = mtime
        for tc_el in xml_root.iter("testcase"):
            name = (tc_el.attrib.get("name") or "").strip()
            if not name:
                continue
            classname = (tc_el.attrib.get("classname") or "").strip()
            raw_file = (tc_el.attrib.get("file") or "").strip()
            status, message = _extract_outcome(tc_el)
            duration_ms = _parse_duration_ms(tc_el.attrib.get("time"))
            cases.append(
                JUnitTestCase(
                    classname=classname,
                    name=name,
                    file=raw_file or None,
                    status=status,
                    duration_ms=duration_ms,
                    message=message,
                    source_xml=display_path,
                )
            )

    report_path = ", ".join(used_display_paths) if used_display_paths else None
    report_timestamp = (
        datetime.fromtimestamp(latest_mtime).astimezone().isoformat(timespec="seconds")
        if latest_mtime is not None
        else None
    )

    return JUnitParseResult(
        cases=cases,
        report_path=report_path,
        report_timestamp=report_timestamp,
        diagnostics=diagnostics,
    )
