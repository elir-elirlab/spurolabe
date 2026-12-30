"""Scanner for DesignDecision (ADR) Markdown files with YAML frontmatter."""

from __future__ import annotations

import datetime
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from spurolabe.model.ir_builder import natural_id_key
from spurolabe.model.opensysml_adapter import FUNC_ID_PATTERN, REQ_ID_PATTERN, UC_ID_PATTERN

ADR_ID_PATTERN = re.compile(r"^ADR-\d{4,}$")
FILENAME_ADR_NUM_PATTERN = re.compile(r"^(\d{4,})(?:[-_.]|$)")

VALID_DECISION_STATUSES = frozenset({"proposed", "accepted", "deprecated", "superseded"})
ACTIVE_DECISION_STATUSES = frozenset({"proposed", "accepted"})

# Cap extracted Markdown sections so embedded HTML snapshots remain compact.
MAX_SECTION_CHARS = 2000

_H1_RE = re.compile(r"^#\s+(.+?)\s*$")
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


@dataclass(slots=True)
class DecisionScanResult:
    """Extracted DesignDecision records and non-fatal decision_scanner diagnostics."""

    decisions: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


def _diag(code: str, message: str, rel_file: str, line: int = 1) -> dict[str, Any]:
    """Build a warning Diagnostic dict matching ir.schema.json."""
    return {
        "severity": "warning",
        "source": "decision_scanner",
        "code": code,
        "message": message,
        "location": {
            "file": rel_file,
            "line": max(1, line),
            "column": None,
            "end_line": None,
            "end_column": None,
        },
    }


def _is_excluded(rel_posix: str, exclude: Sequence[str]) -> bool:
    """Return True if a repo-relative path falls under any configured exclude pattern."""
    parts = rel_posix.split("/")
    for raw_ex in exclude:
        ex = raw_ex.strip().strip("/")
        if not ex:
            continue
        if ex in parts or rel_posix == ex or rel_posix.startswith(f"{ex}/"):
            return True
    return False


def _split_frontmatter(lines: list[str]) -> tuple[str | None, list[str], int]:
    """Split a Markdown file into YAML frontmatter text, body lines, and 1-based body start line."""
    if not lines or lines[0].strip() != "---":
        return None, lines, 1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            fm_text = "\n".join(lines[1:idx])
            return fm_text, lines[idx + 1 :], idx + 2
    return None, lines, 1


def _normalize_date(raw_date: Any) -> str | None:
    """Convert YAML-parsed date/datetime or string values into an ISO date string."""
    if isinstance(raw_date, datetime.datetime):
        return raw_date.date().isoformat()
    if isinstance(raw_date, datetime.date):
        return raw_date.isoformat()
    if isinstance(raw_date, str):
        cleaned = raw_date.strip()
        return cleaned or None
    return None


def _classify_h2_heading(heading: str) -> str | None:
    """Map an H2 heading (English or Japanese) to context/decision/consequences."""
    norm = heading.strip().rstrip(":：").strip().lower()
    if norm.startswith("context") or norm.startswith("背景"):
        return "context"
    if norm.startswith("decision") or norm.startswith("決定"):
        return "decision"
    if (
        norm.startswith("consequences")
        or norm.startswith("結果")
        or norm.startswith("トレードオフ")
    ):
        return "consequences"
    return None


def _truncate_section(text: str) -> str | None:
    """Trim whitespace and enforce MAX_SECTION_CHARS on extracted Markdown prose."""
    cleaned = text.strip()
    if not cleaned:
        return None
    if len(cleaned) <= MAX_SECTION_CHARS:
        return cleaned
    return f"{cleaned[: MAX_SECTION_CHARS - 3].rstrip()}..."


def _extract_body_metadata(body_lines: list[str]) -> tuple[str | None, dict[str, str | None]]:
    """Extract the first H1 title and Context/Decision/Consequences H2 sections."""
    h1_title: str | None = None
    sections: dict[str, list[str]] = {
        "context": [],
        "decision": [],
        "consequences": [],
    }
    current_section: str | None = None
    in_fence = False

    for line in body_lines:
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            if current_section is not None:
                sections[current_section].append(line)
            continue

        if not in_fence:
            if h1_title is None:
                h1_match = _H1_RE.match(line)
                if h1_match:
                    h1_title = h1_match.group(1).strip()
                    continue

            h2_match = _H2_RE.match(line)
            if h2_match:
                current_section = _classify_h2_heading(h2_match.group(1))
                continue

        if current_section is not None:
            sections[current_section].append(line)

    normalized = {key: _truncate_section("\n".join(buf)) for key, buf in sections.items()}
    return h1_title, normalized


# @func FUNC-MOD-0007
def scan_decisions(
    workspace_root: Path | str,
    *,
    decision_paths: Sequence[str] = (".spurolabe/docs/decisions",),
    exclude: Sequence[str] = (),
    valid_req_ids: set[str] | None = None,
    valid_func_ids: set[str] | None = None,
    valid_uc_ids: set[str] | None = None,
) -> DecisionScanResult:
    """Scan ADR Markdown files under configured decision_paths into DesignDecision IR records."""
    root = Path(workspace_root).resolve()
    md_files: list[Path] = []
    seen_paths: set[Path] = set()

    for raw_path in decision_paths:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        candidate = candidate.resolve()
        # Missing ADR directory is valid for projects that have not created ADRs yet.
        if not candidate.exists():
            continue

        targets = [candidate] if candidate.is_file() else sorted(candidate.rglob("*.md"))
        for file_path in targets:
            if file_path.suffix.lower() != ".md" or file_path in seen_paths:
                continue
            try:
                rel_posix = file_path.relative_to(root).as_posix()
            except ValueError:
                continue
            if _is_excluded(rel_posix, exclude):
                continue
            seen_paths.add(file_path)
            md_files.append(file_path)

    md_files.sort(key=lambda p: p.relative_to(root).as_posix())

    diagnostics: list[dict[str, Any]] = []
    parsed_records: list[tuple[dict[str, Any], list[str]]] = []
    seen_ids: set[str] = set()

    for md_path in md_files:
        rel_file = md_path.relative_to(root).as_posix()
        try:
            raw_text = md_path.read_text(encoding="utf-8").lstrip("\ufeff")
        except (OSError, UnicodeDecodeError) as exc:
            diagnostics.append(
                _diag(
                    "ADR_INVALID_FRONTMATTER", f"Failed to read ADR '{rel_file}': {exc}", rel_file
                )
            )
            continue

        lines = raw_text.splitlines()
        fm_text, body_lines, _ = _split_frontmatter(lines)
        if fm_text is None:
            diagnostics.append(
                _diag(
                    "ADR_INVALID_FRONTMATTER",
                    f"ADR '{rel_file}' is missing a YAML frontmatter block delimited by '---'.",
                    rel_file,
                )
            )
            continue

        try:
            fm = yaml.safe_load(fm_text)
        except yaml.YAMLError as exc:
            diagnostics.append(
                _diag(
                    "ADR_INVALID_FRONTMATTER",
                    f"ADR '{rel_file}' contains invalid YAML frontmatter: {exc}",
                    rel_file,
                )
            )
            continue

        if not isinstance(fm, dict):
            diagnostics.append(
                _diag(
                    "ADR_INVALID_FRONTMATTER",
                    f"ADR '{rel_file}' YAML frontmatter must be a mapping/object.",
                    rel_file,
                )
            )
            continue

        # Resolve ADR-NNNN from frontmatter 'id' or fallback from filename prefix '0001-...'.
        raw_id = fm.get("id")
        if raw_id is not None and str(raw_id).strip():
            adr_id = str(raw_id).strip().upper()
            if not ADR_ID_PATTERN.match(adr_id):
                diagnostics.append(
                    _diag(
                        "ADR_INVALID_FRONTMATTER",
                        f"ADR '{rel_file}' has invalid id '{raw_id}' (expected ADR-NNNN).",
                        rel_file,
                    )
                )
                continue
        else:
            stem_match = FILENAME_ADR_NUM_PATTERN.match(md_path.stem)
            if not stem_match:
                diagnostics.append(
                    _diag(
                        "ADR_INVALID_FRONTMATTER",
                        f"ADR '{rel_file}' is missing 'id: ADR-NNNN' and a numeric filename "
                        "prefix.",
                        rel_file,
                    )
                )
                continue
            adr_id = f"ADR-{stem_match.group(1)}"

        if adr_id in seen_ids:
            diagnostics.append(
                _diag(
                    "ADR_DUPLICATE_ID",
                    f"Duplicate ADR id '{adr_id}' found in '{rel_file}'.",
                    rel_file,
                )
            )
            continue

        raw_status = fm.get("status")
        status = raw_status.strip().lower() if isinstance(raw_status, str) else ""
        if status not in VALID_DECISION_STATUSES:
            allowed = ", ".join(sorted(VALID_DECISION_STATUSES))
            diagnostics.append(
                _diag(
                    "ADR_INVALID_STATUS",
                    f"ADR '{adr_id}' in '{rel_file}' has invalid status '{raw_status}' "
                    f"(expected one of: {allowed}).",
                    rel_file,
                )
            )
            continue

        seen_ids.add(adr_id)

        raw_sup = fm.get("superseded_by")
        superseded_by: str | None = None
        if raw_sup is not None and str(raw_sup).strip():
            cand_sup = str(raw_sup).strip().upper() if isinstance(raw_sup, str) else ""
            if ADR_ID_PATTERN.match(cand_sup):
                superseded_by = cand_sup
            else:
                diagnostics.append(
                    _diag(
                        "ADR_INVALID_FRONTMATTER",
                        f"ADR '{adr_id}' in '{rel_file}' has invalid superseded_by "
                        f"'{raw_sup}' (expected ADR-NNNN).",
                        rel_file,
                    )
                )

        h1_title, sections = _extract_body_metadata(body_lines)
        raw_title = fm.get("title")
        if isinstance(raw_title, str) and raw_title.strip():
            title = raw_title.strip()
        elif h1_title:
            title = h1_title
        else:
            title = md_path.stem

        raw_links = fm.get("links")
        link_items: list[str] = []
        unrecognized_links: list[str] = []
        if isinstance(raw_links, str):
            link_items = [raw_links]
        elif isinstance(raw_links, list):
            link_items = [str(item) for item in raw_links if item is not None]
        elif raw_links is not None:
            unrecognized_links.append(str(raw_links))

        req_ids: set[str] = set()
        func_ids: set[str] = set()
        uc_ids: set[str] = set()
        for raw_link in link_items:
            token = raw_link.strip()
            if not token:
                continue
            if REQ_ID_PATTERN.match(token):
                req_ids.add(token)
            elif FUNC_ID_PATTERN.match(token):
                func_ids.add(token)
            elif UC_ID_PATTERN.match(token):
                uc_ids.add(token)
            else:
                unrecognized_links.append(token)

        record = {
            "adr_id": adr_id,
            "title": title,
            "status": status,
            "date": _normalize_date(fm.get("date")),
            "superseded_by": superseded_by,
            "linked_req_ids": sorted(req_ids, key=natural_id_key),
            "linked_func_ids": sorted(func_ids, key=natural_id_key),
            "linked_uc_ids": sorted(uc_ids, key=natural_id_key),
            "context": sections["context"],
            "decision": sections["decision"],
            "consequences": sections["consequences"],
            "file": rel_file,
            "line": 1,
        }
        parsed_records.append((record, unrecognized_links))

    # Validate links only for active ADRs so historical deprecated/superseded records stay intact.
    all_adr_ids = {rec["adr_id"] for rec, _ in parsed_records}
    decisions: list[dict[str, Any]] = []
    for rec, unrecognized_links in parsed_records:
        if rec["status"] in ACTIVE_DECISION_STATUSES:
            for token in unrecognized_links:
                diagnostics.append(
                    _diag(
                        "ADR_BROKEN_LINK",
                        f"ADR '{rec['adr_id']}' contains unrecognized link target '{token}' "
                        "(expected REQ-..., FUNC-..., or UC-...).",
                        rec["file"],
                    )
                )
            if valid_req_ids is not None:
                for rid in rec["linked_req_ids"]:
                    if rid not in valid_req_ids:
                        diagnostics.append(
                            _diag(
                                "ADR_BROKEN_LINK",
                                f"ADR '{rec['adr_id']}' links to unknown requirement '{rid}'.",
                                rec["file"],
                            )
                        )
            if valid_func_ids is not None:
                for fid in rec["linked_func_ids"]:
                    if fid not in valid_func_ids:
                        diagnostics.append(
                            _diag(
                                "ADR_BROKEN_LINK",
                                f"ADR '{rec['adr_id']}' links to unknown function '{fid}'.",
                                rec["file"],
                            )
                        )
            if valid_uc_ids is not None:
                for ucid in rec["linked_uc_ids"]:
                    if ucid not in valid_uc_ids:
                        diagnostics.append(
                            _diag(
                                "ADR_BROKEN_LINK",
                                f"ADR '{rec['adr_id']}' links to unknown use case '{ucid}'.",
                                rec["file"],
                            )
                        )
            sup_id = rec["superseded_by"]
            if sup_id is not None and sup_id not in all_adr_ids:
                diagnostics.append(
                    _diag(
                        "ADR_BROKEN_LINK",
                        f"ADR '{rec['adr_id']}' references missing superseded_by target "
                        f"'{sup_id}'.",
                        rec["file"],
                    )
                )
        decisions.append(rec)

    decisions.sort(key=lambda d: natural_id_key(d["adr_id"]))
    return DecisionScanResult(decisions=decisions, diagnostics=diagnostics)
