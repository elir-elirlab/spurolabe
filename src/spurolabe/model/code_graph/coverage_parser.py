"""Stdlib-only Cobertura XML and LCOV line-coverage report parser."""

from __future__ import annotations

import glob
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from spurolabe.model.code_graph.base import make_diagnostic


@dataclass(slots=True)
class CoverageParseResult:
    """Normalized dynamic line-coverage output merged across one or more reports."""

    file_lines: dict[str, dict[int, int]] = field(default_factory=dict)
    report_paths: list[str] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


def _to_display_path(file_path: Path, root: Path) -> str:
    """Return repo-relative POSIX path when inside workspace_root, else full POSIX path."""
    try:
        return file_path.resolve().relative_to(root).as_posix()
    except ValueError:
        return file_path.resolve().as_posix()


def _normalize_posix(raw_path: str) -> str:
    """Normalize separators and remove redundant '.' segments without touching disk."""
    cleaned = raw_path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return PurePosixPath(cleaned).as_posix() if cleaned else ""


def _resolve_coverage_file_path(
    raw_filename: str,
    *,
    root: Path,
    src_anchors: list[Path],
    extra_sources: list[Path],
    known_files: set[str],
    suffix_index: dict[str, list[str]],
) -> str | None:
    """Normalize a filename reported by Cobertura/LCOV to a repo-relative known POSIX path."""
    raw = raw_filename.strip().replace("\\", "/")
    if not raw:
        return None

    direct_norm = _normalize_posix(raw)
    if direct_norm in known_files:
        return direct_norm

    # Try resolving absolute paths directly against workspace_root.
    raw_path = Path(raw)
    if raw_path.is_absolute():
        try:
            rel = raw_path.resolve().relative_to(root).as_posix()
            if rel in known_files:
                return rel
        except ValueError:
            pass

    # Try Cobertura <sources> and configured src_paths (plus package parent directories).
    for anchor in (*extra_sources, *src_anchors):
        try:
            cand = (anchor / raw).resolve()
            rel = cand.relative_to(root).as_posix()
        except (ValueError, OSError):
            continue
        if rel in known_files:
            return rel

    # Try stripping leading relative prefixes against workspace_root directly.
    parts = [p for p in direct_norm.split("/") if p and p != "."]
    for start in range(len(parts)):
        suffix = "/".join(parts[start:])
        if suffix in known_files:
            return suffix
        matches = suffix_index.get(suffix)
        if matches is not None:
            # Accept suffix fallback only when unambiguous.
            return matches[0] if len(matches) == 1 else None

    return None


def _build_suffix_index(known_files: set[str]) -> dict[str, list[str]]:
    """Precompute trailing POSIX path suffixes -> matching known_files list."""
    index: dict[str, list[str]] = {}
    for rel in sorted(known_files):
        parts = rel.split("/")
        for start in range(len(parts)):
            suffix = "/".join(parts[start:])
            index.setdefault(suffix, []).append(rel)
    return index


def _build_src_anchors(root: Path, src_paths: Sequence[str]) -> list[Path]:
    """Build ordered anchor directories from workspace_root and configured src_paths."""
    anchors: list[Path] = []
    seen: set[Path] = set()

    def add(p: Path) -> None:
        resolved = p.resolve()
        if resolved not in seen:
            seen.add(resolved)
            anchors.append(resolved)

    add(root)
    for raw_src in src_paths:
        cand = Path(raw_src)
        cand = (root / cand if not cand.is_absolute() else cand).resolve()
        if not cand.exists():
            continue
        base_dir = cand if cand.is_dir() else cand.parent
        add(base_dir)
        # Handle src_paths pointing at a package directory (e.g. "src/spurolabe" -> "src").
        if base_dir != root and base_dir.parent != base_dir:
            add(base_dir.parent)
    return anchors


def _parse_cobertura_xml(
    xml_path: Path,
    raw_text: str,
    *,
    root: Path,
    src_anchors: list[Path],
    known_files: set[str],
    suffix_index: dict[str, list[str]],
) -> tuple[dict[str, dict[int, int]], str | None]:
    """Parse one Cobertura XML coverage report into per-file line hits."""
    try:
        xml_root = ET.fromstring(raw_text)
    except ET.ParseError as exc:
        return {}, f"Failed to parse Cobertura XML '{_to_display_path(xml_path, root)}': {exc}"

    root_tag = xml_root.tag.rsplit("}", 1)[-1].lower()
    if root_tag != "coverage":
        return (
            {},
            f"Invalid Cobertura XML '{_to_display_path(xml_path, root)}': "
            f"expected root <coverage>, got <{root_tag}>.",
        )

    extra_sources: list[Path] = []
    for sources_el in xml_root.findall("sources"):
        for src_el in sources_el.findall("source"):
            raw_src = (src_el.text or "").strip()
            if not raw_src:
                continue
            src_path = Path(raw_src)
            extra_sources.append(src_path if src_path.is_absolute() else root / src_path)

    per_file: dict[str, dict[int, int]] = {}
    for cls_el in xml_root.iter("class"):
        filename = (cls_el.attrib.get("filename") or "").strip()
        if not filename:
            continue
        rel_posix = _resolve_coverage_file_path(
            filename,
            root=root,
            src_anchors=src_anchors,
            extra_sources=extra_sources,
            known_files=known_files,
            suffix_index=suffix_index,
        )
        if rel_posix is None:
            continue

        line_map = per_file.setdefault(rel_posix, {})
        # Prefer direct class <lines> over <methods>/<method>/<lines> to avoid double counting.
        lines_el = cls_el.find("lines")
        line_nodes = (
            list(lines_el.findall("line")) if lines_el is not None else list(cls_el.iter("line"))
        )
        for line_el in line_nodes:
            raw_num = line_el.attrib.get("number")
            raw_hits = line_el.attrib.get("hits")
            if raw_num is None or raw_hits is None:
                continue
            try:
                line_no = int(raw_num)
                hits = max(0, int(float(raw_hits)))
            except ValueError:
                continue
            if line_no < 1:
                continue
            # Use max within a single report when multiple <class> blocks share a file.
            prev = line_map.get(line_no)
            if prev is None or hits > prev:
                line_map[line_no] = hits

    return per_file, None


def _parse_lcov(
    lcov_path: Path,
    raw_text: str,
    *,
    root: Path,
    src_anchors: list[Path],
    known_files: set[str],
    suffix_index: dict[str, list[str]],
) -> tuple[dict[str, dict[int, int]], str | None]:
    """Parse one LCOV tracefile (`SF:` / `DA:` / `end_of_record`) into per-file line hits."""
    per_file: dict[str, dict[int, int]] = {}
    current_rel: str | None = None
    saw_record_marker = False

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("SF:"):
            saw_record_marker = True
            filename = line[3:].strip()
            current_rel = _resolve_coverage_file_path(
                filename,
                root=root,
                src_anchors=src_anchors,
                extra_sources=[],
                known_files=known_files,
                suffix_index=suffix_index,
            )
            continue
        if line == "end_of_record":
            saw_record_marker = True
            current_rel = None
            continue
        if line.startswith("DA:"):
            saw_record_marker = True
            if current_rel is None:
                continue
            payload = line[3:].strip()
            parts = payload.split(",")
            if len(parts) < 2:
                continue
            try:
                line_no = int(parts[0].strip())
                hits = max(0, int(float(parts[1].strip())))
            except ValueError:
                continue
            if line_no < 1:
                continue
            line_map = per_file.setdefault(current_rel, {})
            prev = line_map.get(line_no)
            if prev is None or hits > prev:
                line_map[line_no] = hits

    if raw_text.strip() and not saw_record_marker:
        return (
            {},
            f"Invalid coverage report '{_to_display_path(lcov_path, root)}': "
            "expected Cobertura XML or LCOV records (SF:/DA:).",
        )

    return per_file, None


def parse_coverage_reports(
    workspace_root: Path | str,
    patterns: Sequence[str],
    *,
    known_files: set[str],
    src_paths: Sequence[str],
    explicit_patterns: bool = False,
) -> CoverageParseResult:
    """Load and merge Cobertura XML and LCOV reports matching the given paths or globs."""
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
                    "source": "code_attribution",
                    "code": "COVERAGE_REPORT_NOT_FOUND",
                    "message": f"No coverage report files matched '--coverage {raw_pattern}'.",
                    "location": None,
                }
            )
        for hit in hits:
            if hit not in seen_paths:
                seen_paths.add(hit)
                matched_paths.append(hit)

    if not matched_paths:
        return CoverageParseResult(diagnostics=diagnostics)

    matched_paths.sort(key=lambda p: _to_display_path(p, root))
    src_anchors = _build_src_anchors(root, src_paths)
    suffix_index = _build_suffix_index(known_files)

    merged_lines: dict[str, dict[int, int]] = {}
    used_display_paths: list[str] = []

    for report_path in matched_paths:
        display_path = _to_display_path(report_path, root)
        try:
            raw_text = report_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            diagnostics.append(
                make_diagnostic(
                    code="INVALID_COVERAGE_REPORT",
                    message=f"Failed to read coverage report '{display_path}': {exc}",
                    rel_posix=display_path,
                    line=1,
                    severity="warning",
                )
            )
            continue

        stripped = raw_text.lstrip()
        is_xml = report_path.suffix.lower() == ".xml" or stripped.startswith("<")
        if is_xml:
            per_file, error_msg = _parse_cobertura_xml(
                report_path,
                raw_text,
                root=root,
                src_anchors=src_anchors,
                known_files=known_files,
                suffix_index=suffix_index,
            )
        else:
            per_file, error_msg = _parse_lcov(
                report_path,
                raw_text,
                root=root,
                src_anchors=src_anchors,
                known_files=known_files,
                suffix_index=suffix_index,
            )

        if error_msg is not None:
            diagnostics.append(
                make_diagnostic(
                    code="INVALID_COVERAGE_REPORT",
                    message=error_msg,
                    rel_posix=display_path,
                    line=1,
                    severity="warning",
                )
            )
            continue

        used_display_paths.append(display_path)
        # Sum hits across distinct reports so pytest + Vitest/C++/Rust combine cleanly.
        for rel_posix, line_map in per_file.items():
            target = merged_lines.setdefault(rel_posix, {})
            for line_no, hits in line_map.items():
                target[line_no] = target.get(line_no, 0) + hits

    return CoverageParseResult(
        file_lines=merged_lines,
        report_paths=used_display_paths,
        diagnostics=diagnostics,
    )
