"""Adapter that isolates opensysml SDK calls and normalizes data for Common IR v0.2.0."""

from __future__ import annotations

import os
import re
import sys
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import opensysml
from opensysml import ExperimentalFeatureWarning

# Official ID format rules from Common IR v0.2.0 Specification §3.2.
REQ_ID_PATTERN = re.compile(r"^REQ-[A-Z][A-Z0-9]{1,7}-\d{4,}$")
FUNC_ID_PATTERN = re.compile(r"^FUNC-[A-Z][A-Z0-9]{1,7}-\d{4,}$")
UC_ID_PATTERN = re.compile(r"^UC-[A-Z][A-Z0-9]{1,7}-\d{4,}$")
MAX_REQUIREMENT_DEPTH = 5

# Explicit normalization table mapping opensysml Verdict.status values to IR vocabulary.
VERDICT_STATUS_MAP: dict[str, Literal["holds", "fails", "unresolved"]] = {
    "holds": "holds",
    "satisfiable": "holds",
    "violated": "fails",
    "unsatisfiable": "fails",
    "undecided": "unresolved",
}

# Mapping from VerificationVerdict.kind to IR ModelVerification.verdict enum.
VERIFICATION_KIND_MAP: dict[str, Literal["pass", "fail", "error", "inconclusive"]] = {
    "pass": "pass",
    "fail": "fail",
    "error": "error",
    "inconclusive": "inconclusive",
}

# Mapping from api-json @type to IR FunctionElement.kind enum.
FUNC_KIND_MAP: dict[str, Literal["part", "perform action", "action", "state"]] = {
    "PartUsage": "part",
    "PerformActionUsage": "perform action",
    "ActionUsage": "action",
    "StateUsage": "state",
}

# Known OpenSysML 0.14.0 standard-library UUIDs for action flow start/done pseudo-nodes.
_ACTION_START_UUID = "9a0d2905-0f9c-5bb4-af74-9780d6db1817"
_ACTION_DONE_UUID = "0cdc3cd3-b06c-5c32-beda-0cf4ba164a64"

# Mapping from OpenSysML control-node @type names to IR ActivityNode.node_kind values.
_ACTIVITY_CONTROL_NODE_MAP: dict[str, Literal["decision", "merge", "fork", "join"]] = {
    "DecisionNode": "decision",
    "MergeNode": "merge",
    "ForkNode": "fork",
    "JoinNode": "join",
}


def normalize_verdict_status(verdict: Any) -> Literal["holds", "fails", "unresolved"]:
    """Normalize an opensysml Verdict object into IR satisfaction status.

    Any non-empty evaluation error always maps to 'unresolved' because the
    constraint could not be decided cleanly.
    """
    error_text = str(getattr(verdict, "error", "") or "").strip()
    if error_text:
        return "unresolved"

    raw_status = str(getattr(verdict, "status", "") or "").strip().lower()
    if raw_status in VERDICT_STATUS_MAP:
        return VERDICT_STATUS_MAP[raw_status]

    # Fallback when an older or minimal Verdict only populates the boolean holds flag.
    if hasattr(verdict, "holds"):
        return "holds" if bool(verdict.holds) else "fails"
    return "unresolved"


def normalize_model_check_status(
    verdict_statuses: Sequence[Literal["holds", "fails", "unresolved"]],
    has_constraints: bool,
) -> Literal["holds", "fails", "unresolved", "not_applicable"]:
    """Aggregate satisfaction verdict statuses into Requirement.model_check_status."""
    if "fails" in verdict_statuses:
        return "fails"
    if "unresolved" in verdict_statuses:
        return "unresolved"
    if "holds" in verdict_statuses:
        return "holds"
    if has_constraints:
        # Constraints exist on the requirement, but no satisfaction assertion evaluated them.
        return "unresolved"
    return "not_applicable"


@dataclass(slots=True)
class ModelExtractResult:
    """Normalized extraction result from OpenSysMLAdapter (never contains raw api-json)."""

    opensysml_version: str
    model_files: list[str]
    model_valid: bool
    structural_errors: int
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    requirements: list[dict[str, Any]] = field(default_factory=list)
    functions: list[dict[str, Any]] = field(default_factory=list)
    actors: list[dict[str, Any]] = field(default_factory=list)
    use_cases: list[dict[str, Any]] = field(default_factory=list)
    architecture: dict[str, Any] = field(
        default_factory=lambda: {"nodes": [], "connections": [], "mermaid": None}
    )
    behaviors: list[dict[str, Any]] = field(default_factory=list)
    activities: list[dict[str, Any]] = field(default_factory=list)
    raw_attachments_by_req: dict[str, list[tuple[str, str | None]]] = field(default_factory=dict)


def resolve_model_files(model_paths: Sequence[Path | str], workspace_root: Path) -> list[Path]:
    """Resolve configured model files or directories into sorted unique .sysml Paths."""
    root = workspace_root.resolve()
    resolved: list[Path] = []
    seen: set[Path] = set()

    for raw_path in model_paths:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        candidate = candidate.resolve()
        if not candidate.exists():
            raise FileNotFoundError(f"Model path does not exist: {candidate}")
        if candidate.is_dir():
            for sysml_file in sorted(candidate.rglob("*.sysml")):
                if sysml_file not in seen:
                    seen.add(sysml_file)
                    resolved.append(sysml_file)
        else:
            if candidate not in seen:
                seen.add(candidate)
                resolved.append(candidate)

    if not resolved:
        raise FileNotFoundError("No .sysml model files found in configured model_paths.")
    return resolved


def _to_repo_relative_posix(path_str: str | None, workspace_root: Path, fallback_rel: str) -> str:
    """Normalize any file path string into a repo-relative POSIX path without leading slash."""
    if not path_str:
        return fallback_rel
    candidate = Path(path_str)
    root = workspace_root.resolve()
    try:
        if candidate.is_absolute():
            rel = candidate.resolve().relative_to(root).as_posix()
        else:
            rel = (root / candidate).resolve().relative_to(root).as_posix()
    except ValueError:
        # Fall back to normalized POSIX string stripped of leading slashes if outside root.
        rel = candidate.as_posix().lstrip("/") or fallback_rel
    return rel or fallback_rel


def _ref_id(value: Any) -> str | None:
    """Extract '@id' from a JSON-LD reference dict if present."""
    if isinstance(value, dict):
        ref = value.get("@id")
        return str(ref) if ref is not None else None
    return None


def _ref_ids(value: Any) -> list[str]:
    """Extract a list of '@id' strings from a JSON-LD reference list."""
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        rid = _ref_id(item)
        if rid is not None:
            result.append(rid)
    return result


def _normalize_qname_key(qname: str) -> str:
    """Normalize a qualified name by stripping single quotes around individual segments."""
    segments = [seg.strip().strip("'") for seg in qname.split("::") if seg.strip()]
    return "::".join(segments)


def _positive_int(value: Any) -> int | None:
    """Return integer >= 1 or None for optional line/column fields."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return None


def _resolve_source_document(
    el: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    workspace_root: Path,
    fallback_rel: str,
) -> str:
    """Walk owner.@id upward to locate sysx:sourceDocument, falling back to single-file path."""
    current: dict[str, Any] | None = el
    visited: set[str] = set()
    while current is not None:
        doc = current.get("sysx:sourceDocument")
        if isinstance(doc, str) and doc.strip():
            return _to_repo_relative_posix(doc.strip(), workspace_root, fallback_rel)
        owner_id = _ref_id(current.get("owner")) or _ref_id(current.get("owningNamespace"))
        if not owner_id or owner_id in visited:
            break
        visited.add(owner_id)
        current = by_id.get(owner_id)
    return fallback_rel


def _extract_location(
    el: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    workspace_root: Path,
    fallback_rel: str,
) -> dict[str, Any]:
    """Build an IR Location dict from an api-json element."""
    line = _positive_int(el.get("sysx:sourceLine")) or 1
    return {
        "file": _resolve_source_document(el, by_id, workspace_root, fallback_rel),
        "line": line,
        "column": _positive_int(el.get("sysx:sourceColumn")),
        "end_line": _positive_int(el.get("sysx:sourceEndLine")),
        "end_column": _positive_int(el.get("sysx:sourceEndColumn")),
    }


def _extract_doc(el: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> str | None:
    """Extract normalized Documentation body text attached to an element."""
    bodies: list[str] = []
    for doc_id in _ref_ids(el.get("documentation")):
        doc_el = by_id.get(doc_id)
        if not doc_el:
            continue
        body = doc_el.get("body")
        if isinstance(body, str) and body.strip():
            bodies.append(body.strip())
    if not bodies:
        return None
    return "\n".join(bodies)


_INFERRED_PREFIX_RE = re.compile(r"^\s*\[INFERRED(?:\s*:\s*([^\]]+))?\]", re.IGNORECASE)
_ATTACH_DIRECTIVE_RE = re.compile(
    r'^\s*\*?\s*@attach\s+(?:"([^"]+)"|(\S+))(?:\s+(.*))?$',
    re.IGNORECASE,
)


def parse_attach_directives(
    raw_doc: str | None,
) -> tuple[list[tuple[str, str | None]], str | None]:
    """Extract @attach <path> [label] directives from a requirement doc block.

    Returns (directives, cleaned_description) with directive lines removed.
    """
    if not raw_doc:
        return [], raw_doc

    directives: list[tuple[str, str | None]] = []
    kept_lines: list[str] = []
    for line in raw_doc.splitlines():
        match = _ATTACH_DIRECTIVE_RE.match(line)
        if not match:
            kept_lines.append(line)
            continue
        raw_path = (match.group(1) or match.group(2) or "").strip()
        raw_label = match.group(3)
        label = raw_label.strip() if isinstance(raw_label, str) and raw_label.strip() else None
        if raw_path:
            directives.append((raw_path, label))

    cleaned = "\n".join(kept_lines).strip() or None
    return directives, cleaned


def parse_review_metadata(
    raw_doc: str | None,
) -> tuple[Literal["confirmed", "inferred"], str | None, str | None]:
    """Parse an optional leading [INFERRED] / [INFERRED: <source>] marker from a doc block.

    Returns (review_status, inferred_source, cleaned_description).
    """
    if not raw_doc:
        return "confirmed", None, raw_doc
    match = _INFERRED_PREFIX_RE.match(raw_doc)
    if not match:
        return "confirmed", None, raw_doc
    raw_source = match.group(1)
    inferred_source = (
        raw_source.strip() if isinstance(raw_source, str) and raw_source.strip() else None
    )
    cleaned_doc = raw_doc[match.end() :].strip() or None
    return "inferred", inferred_source, cleaned_doc


def _is_inside_verification_case(el: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> bool:
    """Return True if the element is owned inside a VerificationCaseDefinition or Usage.

    OpenSysML emits 'objective { ... }' blocks inside verification cases as
    RequirementUsage nodes without short-name IDs; they must not trigger MISSING_REQ_ID.
    """
    visited: set[str] = set()
    owner_id = _ref_id(el.get("owner")) or _ref_id(el.get("owningNamespace"))
    while owner_id and owner_id not in visited:
        visited.add(owner_id)
        owner_el = by_id.get(owner_id)
        if not owner_el:
            break
        if owner_el.get("@type") in (
            "VerificationCaseDefinition",
            "VerificationCaseUsage",
        ):
            return True
        owner_id = _ref_id(owner_el.get("owner")) or _ref_id(owner_el.get("owningNamespace"))
    return False


def _is_inside_use_case(el: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> bool:
    """Return True if an element is owned inside a UseCase (e.g. actor, subject, objective)."""
    owning_mem_id = _ref_id(el.get("owningMembership")) or _ref_id(el.get("owningRelationship"))
    if owning_mem_id:
        mem_el = by_id.get(owning_mem_id)
        if mem_el and mem_el.get("@type") in (
            "ObjectiveMembership",
            "ActorMembership",
            "SubjectMembership",
        ):
            return True

    visited: set[str] = set()
    owner_id = _ref_id(el.get("owner")) or _ref_id(el.get("owningNamespace"))
    while owner_id and owner_id not in visited:
        visited.add(owner_id)
        owner_el = by_id.get(owner_id)
        if not owner_el:
            break
        if owner_el.get("@type") in ("UseCaseDefinition", "UseCaseUsage"):
            return True
        owner_id = _ref_id(owner_el.get("owner")) or _ref_id(owner_el.get("owningNamespace"))
    return False


def _clean_constraint_text(raw_text: str) -> str:
    """Normalize whitespace and strip outer 'require constraint' syntax."""
    collapsed = " ".join(raw_text.split())
    # Anonymous inline constraint: 'require constraint { expr }' -> 'expr'
    match = re.match(r"^(?:require\s+)?constraint\s*\{\s*(.*?)\s*\}$", collapsed)
    if match:
        return match.group(1).strip()
    # Named or typed constraint: 'require constraint name : Def { ... }' -> 'name : Def { ... }'
    named_match = re.match(r"^(?:require\s+)?constraint\s+(.*)$", collapsed)
    if named_match:
        return named_match.group(1).strip()
    return collapsed


def _extract_source_text_span(
    el: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    source_cache: dict[str, list[str]],
    workspace_root: Path,
    fallback_rel: str,
) -> str | None:
    """Read the full source span of an element so multi-line blocks are not truncated."""
    rel_file = _resolve_source_document(el, by_id, workspace_root, fallback_rel)
    lines = source_cache.get(rel_file, [])
    start = _positive_int(el.get("sysx:sourceLine"))
    end = _positive_int(el.get("sysx:sourceEndLine")) or start
    raw_text = el.get("sysx:sourceText")

    # Prefer full line range when spanning multiple lines or when sysx:sourceText ends with '{'.
    if (
        start
        and end
        and start <= len(lines)
        and (
            end > start
            or not isinstance(raw_text, str)
            or not raw_text.strip()
            or raw_text.rstrip().endswith("{")
        )
    ):
        span_text = " ".join(lines[start - 1 : min(end, len(lines))])
        if span_text.strip():
            return span_text
    if isinstance(raw_text, str) and raw_text.strip():
        return raw_text
    return None


def _extract_constraint_def_body(raw_text: str) -> str | None:
    """Extract the inner constraint expression from a ConstraintDefinition source span."""
    collapsed = " ".join(raw_text.split())
    first_brace = collapsed.find("{")
    last_brace = collapsed.rfind("}")
    if first_brace == -1 or last_brace <= first_brace:
        return None
    inner = collapsed[first_brace + 1 : last_brace].strip()
    # Strip doc comments inside the definition so only params and expressions remain.
    inner = re.sub(r"\bdoc\s*/\*.*?\*/\s*", "", inner).strip()
    return inner or None


def _extract_constraints(
    req_el: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    source_cache: dict[str, list[str]],
    workspace_root: Path,
    fallback_rel: str,
) -> list[str]:
    """Collect normalized constraint texts from a RequirementUsage and its RequirementDefinition."""
    constraint_ids: list[str] = []
    seen_cids: set[str] = set()

    def _collect_from(container: dict[str, Any]) -> None:
        for key in ("ownedConstraint", "requiredConstraint", "ownedMember"):
            for cid in _ref_ids(container.get(key)):
                c_el = by_id.get(cid)
                if c_el and c_el.get("@type") == "ConstraintUsage" and cid not in seen_cids:
                    seen_cids.add(cid)
                    constraint_ids.append(cid)

    _collect_from(req_el)
    for type_key in ("type", "definition"):
        for tid in _ref_ids(req_el.get(type_key)):
            t_el = by_id.get(tid)
            if t_el and t_el.get("@type") == "RequirementDefinition":
                _collect_from(t_el)

    constraints: list[str] = []
    for cid in constraint_ids:
        c_el = by_id[cid]
        raw_text = _extract_source_text_span(
            c_el, by_id, source_cache, workspace_root, fallback_rel
        )
        if not raw_text:
            continue
        cleaned = _clean_constraint_text(raw_text)

        # If typed by a ConstraintDefinition, append its body expression as well.
        for key in ("constraintDefinition", "definition", "type"):
            def_body: str | None = None
            for tid in _ref_ids(c_el.get(key)):
                cd_el = by_id.get(tid)
                if cd_el and cd_el.get("@type") == "ConstraintDefinition":
                    cd_span = _extract_source_text_span(
                        cd_el, by_id, source_cache, workspace_root, fallback_rel
                    )
                    if cd_span:
                        def_body = _extract_constraint_def_body(cd_span)
                        break
            if def_body:
                cleaned = f"{cleaned} [{def_body}]"
                break

        constraints.append(cleaned)
    return constraints


def _resolve_chain_elements(
    start_id: str | None,
    by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Resolve a FeatureChaining or ReferenceSubsetting target into concrete element dicts."""
    if not start_id:
        return []
    visited: set[str] = set()
    current_id: str | None = start_id
    while current_id and current_id not in visited:
        visited.add(current_id)
        el = by_id.get(current_id)
        if not el:
            return []

        chaining = _ref_ids(el.get("chainingFeature"))
        if chaining:
            return [by_id[cid] for cid in chaining if cid in by_id]

        # Follow reference subsetting if this element is an endpoint ReferenceUsage.
        rs_id = _ref_id(el.get("ownedReferenceSubsetting"))
        if rs_id and rs_id in by_id:
            rs_el = by_id[rs_id]
            next_id = _ref_id(rs_el.get("referencedFeature")) or _ref_id(
                rs_el.get("subsettedFeature")
            )
            if next_id:
                current_id = next_id
                continue

        next_id = _ref_id(el.get("referencedFeature")) or _ref_id(el.get("subsettedFeature"))
        if next_id:
            current_id = next_id
            continue

        return [el]
    return []


def _infer_port_direction(
    port_el: dict[str, Any],
) -> Literal["in", "out", "inout"] | None:
    """Resolve PortNode.direction from explicit direction or directed input/output items."""
    raw_dir = port_el.get("direction")
    if raw_dir in ("in", "out", "inout"):
        return raw_dir
    has_in = bool(port_el.get("input"))
    has_out = bool(port_el.get("output"))
    if has_in and has_out:
        return "inout"
    if has_in:
        return "in"
    if has_out:
        return "out"
    return None


def _resolve_port_type_qname(
    port_el: dict[str, Any], by_id: dict[str, dict[str, Any]]
) -> str | None:
    """Extract readable port type qualifiedName (handling ConjugatedPortDefinition)."""
    for key in ("portDefinition", "definition", "type"):
        for tid in _ref_ids(port_el.get(key)):
            t_el = by_id.get(tid)
            if not t_el:
                continue
            qname = t_el.get("qualifiedName")
            if isinstance(qname, str) and qname:
                return qname
            # ConjugatedPortDefinition links to its base PortDefinition via conjugation or ~name.
            conj = t_el.get("originalPortDefinition")
            orig_id = _ref_id(conj)
            if orig_id and orig_id in by_id and by_id[orig_id].get("qualifiedName"):
                return f"~{by_id[orig_id]['qualifiedName']}"
            if tid.endswith("_conjugated"):
                base_el = by_id.get(tid[: -len("_conjugated")])
                if base_el and base_el.get("qualifiedName"):
                    return f"~{base_el['qualifiedName']}"
    return None


def _lint_ontology(
    *,
    elements: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    nodes: list[dict[str, Any]],
    functions: list[dict[str, Any]],
    requirements: list[dict[str, Any]],
    use_cases: list[dict[str, Any]],
    diagnostics: list[dict[str, Any]],
    workspace_root: Path,
    fallback_rel: str,
) -> int:
    """Run Open-World ontology checks (M1-M4) without rejecting unknown valid SysML v2 syntax."""
    added_errors = 0

    # M1: Reject REQ/FUNC/UC short-name IDs declared on Definitions (type declarations).
    for el in elements:
        el_type = str(el.get("@type") or "")
        if not el_type.endswith("Definition"):
            continue
        short_name = el.get("declaredShortName")
        if not isinstance(short_name, str):
            continue
        tag = short_name.strip()
        if REQ_ID_PATTERN.match(tag) or FUNC_ID_PATTERN.match(tag) or UC_ID_PATTERN.match(tag):
            added_errors += 1
            qname = str(el.get("qualifiedName") or el.get("declaredName") or el["@id"])
            diagnostics.append(
                {
                    "severity": "error",
                    "source": "ir_validator",
                    "code": "M1_ID_ON_DEFINITION",
                    "message": (
                        f"{el_type} '{qname}' must not declare short-name ID '{tag}'; "
                        "attach REQ/FUNC/UC IDs to usages only."
                    ),
                    "location": _extract_location(el, by_id, workspace_root, fallback_rel),
                }
            )

    # M2: Warn when requirement hierarchy nesting exceeds 3 levels (root=1 -> parent=2 -> leaf=3).
    req_by_id = {r["req_id"]: r for r in requirements}
    for req in requirements:
        depth = 1
        visited: set[str] = {req["req_id"]}
        parent_id = req.get("parent_req_id")
        while parent_id and parent_id in req_by_id and parent_id not in visited:
            visited.add(parent_id)
            depth += 1
            parent_id = req_by_id[parent_id].get("parent_req_id")
        if depth > MAX_REQUIREMENT_DEPTH:
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "ir_validator",
                    "code": "M2_REQ_DEPTH_EXCEEDED",
                    "message": (
                        f"Requirement '{req['req_id']}' is nested at depth {depth} "
                        f"(maximum recommended depth is {MAX_REQUIREMENT_DEPTH})."
                    ),
                    "location": req["location"],
                }
            )

    # M3: Warn when Components, Features, or Requirements omit doc /* ... */ blocks.
    seen_doc_qnames: set[str] = set()
    for node in nodes:
        qname = str(node.get("qname") or node["id"])
        seen_doc_qnames.add(qname)
        desc = node.get("description")
        if not isinstance(desc, str) or not desc.strip():
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "ir_validator",
                    "code": "M3_MISSING_DOC",
                    "message": f"Component '{node['name']}' is missing a doc /* ... */ comment.",
                    "location": node["location"],
                }
            )

    for func in functions:
        qname = str(func.get("qname") or func["func_id"])
        # Skip part usages already checked via nodes so root parts never double-warn.
        if qname in seen_doc_qnames:
            continue
        seen_doc_qnames.add(qname)
        desc = func.get("description")
        if not isinstance(desc, str) or not desc.strip():
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "ir_validator",
                    "code": "M3_MISSING_DOC",
                    "message": f"Feature '{func['func_id']}' is missing a doc /* ... */ comment.",
                    "location": func["location"],
                }
            )

    for req in requirements:
        qname = str(req.get("qname") or req["req_id"])
        if qname in seen_doc_qnames:
            continue
        seen_doc_qnames.add(qname)
        desc = req.get("description")
        if not isinstance(desc, str) or not desc.strip():
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "ir_validator",
                    "code": "M3_MISSING_DOC",
                    "message": f"Requirement '{req['req_id']}' is missing a doc /* ... */ comment.",
                    "location": req["location"],
                }
            )

    for uc in use_cases:
        qname = str(uc.get("qname") or uc["uc_id"])
        if qname in seen_doc_qnames:
            continue
        seen_doc_qnames.add(qname)
        desc = uc.get("description")
        if not isinstance(desc, str) or not desc.strip():
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "ir_validator",
                    "code": "M3_MISSING_DOC",
                    "message": f"UseCase '{uc['uc_id']}' is missing a doc /* ... */ comment.",
                    "location": uc["location"],
                }
            )

    # M4: Warn when an action-based Feature has no owning Component (root part usages excluded).
    for func in functions:
        if (
            func.get("kind") in ("perform action", "action")
            and func.get("owner_component_id") is None
        ):
            diagnostics.append(
                {
                    "severity": "warning",
                    "source": "ir_validator",
                    "code": "M4_UNOWNED_FEATURE",
                    "message": (
                        f"Feature '{func['func_id']}' ({func['kind']}) is not owned by any "
                        "Component; move it inside a part or part def."
                    ),
                    "location": func["location"],
                }
            )

    return added_errors


# Verification/signing exception names raised by opensysml binary downloads.
_VERIFICATION_ERROR_NAMES = frozenset(
    {
        "ChecksumMismatchError",
        "SigstoreUnavailableError",
        "UnsignedReleaseError",
        "ManifestSignatureError",
    }
)
_DOWNLOAD_ERROR_NAMES = frozenset({"ConnectionError", "UnpinnedReleaseError"})


class OpenSysMLRuntimeError(RuntimeError):
    """Actionable error raised when downloading or starting the OpenSysML engine fails."""

    def __init__(
        self,
        summary: str,
        *,
        category: Literal["binary_download", "verification", "permissions", "startup"],
        hint: str,
        cause: Exception | None = None,
    ) -> None:
        self.summary = summary
        self.category = category
        self.hint = hint
        self.cause = cause
        super().__init__(f"{summary}\nHint: {hint}")


def format_opensysml_runtime_error(
    exc: Exception,
    *,
    configured_binary: str | None = None,
) -> OpenSysMLRuntimeError:
    """Classify an opensysml SDK startup/download failure into a user-facing runtime error."""
    exc_name = type(exc).__name__
    raw_msg = str(exc).strip() or exc_name
    configured = configured_binary.strip() if configured_binary else None

    if exc_name in _VERIFICATION_ERROR_NAMES:
        return OpenSysMLRuntimeError(
            f"Failed to verify the OpenSysML engine binary (sysml-grpc): {raw_msg}",
            category="verification",
            hint=(
                "The download may have been interrupted or altered by a proxy. "
                "Retry on a stable connection, or download sysml-grpc manually and set "
                "OPENSYSML_BINARY=/path/to/sysml-grpc."
            ),
            cause=exc,
        )

    lower_msg = raw_msg.lower()
    is_permission_or_lock = isinstance(
        exc, (PermissionError, FileExistsError, IsADirectoryError)
    ) or (
        isinstance(exc, OSError)
        and any(
            token in lower_msg
            for token in ("permission denied", "read-only file system", "lock", "file exists")
        )
    )
    if is_permission_or_lock:
        if configured:
            hint = (
                f"Check that OPENSYSML_BINARY='{configured}' exists and is executable, "
                "or unset it to let opensysml manage ~/.opensysml/bin/."
            )
        else:
            hint = (
                "Ensure ~/.opensysml/bin/ is writable (check directory permissions or sandbox "
                "restrictions), or set OPENSYSML_BINARY=/path/to/sysml-grpc to use a "
                "pre-installed binary."
            )
        return OpenSysMLRuntimeError(
            f"Failed to access the OpenSysML engine cache (sysml-grpc): {raw_msg}",
            category="permissions",
            hint=hint,
            cause=exc,
        )

    if isinstance(exc, ConnectionError) or exc_name in _DOWNLOAD_ERROR_NAMES:
        if configured:
            hint = (
                f"Check that OPENSYSML_BINARY='{configured}' points to a valid executable "
                "sysml-grpc binary."
            )
        else:
            hint = (
                "On first run, opensysml downloads sysml-grpc (~59 MB) from GitHub Releases into "
                "~/.opensysml/bin/. Check your network/proxy settings, or set "
                "OPENSYSML_BINARY=/path/to/sysml-grpc for offline use."
            )
        return OpenSysMLRuntimeError(
            f"Failed to download or connect to the OpenSysML engine (sysml-grpc): {raw_msg}",
            category="binary_download",
            hint=hint,
            cause=exc,
        )

    if configured:
        hint = (
            f"Check that OPENSYSML_BINARY='{configured}' is executable and compatible with your "
            "OS/CPU, and check loopback-port restrictions."
        )
    else:
        hint = (
            "The local sysml-grpc engine failed to start or timed out. Check "
            "loopback-port restrictions, remove any corrupted binary under "
            "~/.opensysml/bin/ to re-download, or set OPENSYSML_BINARY=/path/to/sysml-grpc."
        )
    return OpenSysMLRuntimeError(
        f"Failed to start the OpenSysML engine (sysml-grpc): {raw_msg}",
        category="startup",
        hint=hint,
        cause=exc,
    )


def maybe_notify_first_run_download() -> bool:
    """Print a one-line stderr notice before opensysml performs its first-run binary download."""
    if (os.environ.get("OPENSYSML_BINARY") or "").strip():
        return False

    try:
        from opensysml import binary as opensysml_binary

        if Path(opensysml_binary.get_binary_path()).is_file():
            return False
        if opensysml_binary.binary_on_path():
            return False
    except Exception:
        # Never block analysis if SDK internal helper names change in a future release.
        return False

    print(
        "Notice: Downloading opensysml sysml-grpc binary (~59 MB) into ~/.opensysml/bin/ "
        "on first run...",
        file=sys.stderr,
    )
    return True


# @func FUNC-MOD-0001
class OpenSysMLAdapter:
    """Converts .sysml model files into normalized intermediate model structures."""

    def extract(
        self,
        model_paths: Sequence[Path | str],
        workspace_root: Path | str,
    ) -> ModelExtractResult:
        """Load SysML v2 files via opensysml SDK and return normalized model structures."""
        root = Path(workspace_root).resolve()
        files = resolve_model_files(model_paths, root)
        rel_files = [f.relative_to(root).as_posix() for f in files]
        fallback_rel = rel_files[0]

        source_cache = {
            rel: path.read_text(encoding="utf-8").splitlines()
            for rel, path in zip(rel_files, files, strict=True)
        }

        diagnostics: list[dict[str, Any]] = []
        structural_errors = 0

        maybe_notify_first_run_download()

        try:
            with opensysml.Connection(auto_start=True) as conn:
                info = conn.server_info()
                sdk_version = str(
                    getattr(info, "version", None)
                    or getattr(opensysml, "__version__", None)
                    or getattr(opensysml, "_declared_version", "0.14.0")
                )

                # Use parse_sources for multi-file projects and load for single-file clarity.
                if len(files) == 1:
                    model = conn.load(str(files[0]))
                else:
                    model = conn.parse_sources([str(p) for p in files])

                for diag in model.diagnostics:
                    sev = str(getattr(diag, "severity", "info")).lower()
                    if sev not in ("error", "warning", "info"):
                        sev = "info"
                    diag_file = _to_repo_relative_posix(
                        getattr(diag, "file", None), root, fallback_rel
                    )
                    diag_line = _positive_int(getattr(diag, "start_line", None)) or 1
                    diagnostics.append(
                        {
                            "severity": sev,
                            "source": "opensysml",
                            "code": str(getattr(diag, "code", "") or "opensysml_diagnostic"),
                            "message": str(getattr(diag, "message", "")),
                            "location": {
                                "file": diag_file,
                                "line": diag_line,
                                "column": _positive_int(getattr(diag, "start_column", None)),
                                "end_line": _positive_int(getattr(diag, "end_line", None)),
                                "end_column": _positive_int(getattr(diag, "end_column", None)),
                            },
                        }
                    )

                model_valid = bool(model.ok)
                if not model_valid:
                    structural_errors += max(1, len(model.errors))
                    return ModelExtractResult(
                        opensysml_version=sdk_version,
                        model_files=rel_files,
                        model_valid=False,
                        structural_errors=structural_errors,
                        diagnostics=diagnostics,
                    )

                # Intentionally capture ExperimentalFeatureWarning inside the adapter boundary.
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", ExperimentalFeatureWarning)
                    raw_json = str(model.to_api_json())

                # Note: raw api-json stays strictly internal to this method and is never returned.
                import json

                elements: list[dict[str, Any]] = json.loads(raw_json)
                verdicts = model.verify_satisfaction()
        except OpenSysMLRuntimeError:
            raise
        except (opensysml.OpenSysMLError, ConnectionError, OSError) as exc:
            configured_binary = (os.environ.get("OPENSYSML_BINARY") or "").strip() or None
            raise format_opensysml_runtime_error(exc, configured_binary=configured_binary) from exc

        return self._normalize_elements(
            elements=elements,
            verdicts=verdicts,
            sdk_version=sdk_version,
            rel_files=rel_files,
            fallback_rel=fallback_rel,
            workspace_root=root,
            source_cache=source_cache,
            diagnostics=diagnostics,
            structural_errors=structural_errors,
            model_valid=model_valid,
        )

    def _normalize_elements(
        self,
        *,
        elements: list[dict[str, Any]],
        verdicts: Sequence[Any],
        sdk_version: str,
        rel_files: list[str],
        fallback_rel: str,
        workspace_root: Path,
        source_cache: dict[str, list[str]],
        diagnostics: list[dict[str, Any]],
        structural_errors: int,
        model_valid: bool,
    ) -> ModelExtractResult:
        """Transform internal api-json element objects and verdicts into IR structures."""
        by_id: dict[str, dict[str, Any]] = {
            el["@id"]: el for el in elements if isinstance(el, dict) and "@id" in el
        }
        by_qname: dict[str, dict[str, Any]] = {
            el["qualifiedName"]: el
            for el in elements
            if isinstance(el, dict) and isinstance(el.get("qualifiedName"), str)
        }
        by_norm_qname: dict[str, dict[str, Any]] = {
            _normalize_qname_key(qname): el for qname, el in by_qname.items()
        }

        # 1. Extract RequirementUsage entries (skip verify refs and verification objectives).
        req_by_elem_id: dict[str, dict[str, Any]] = {}
        req_by_id: dict[str, dict[str, Any]] = {}
        req_by_qname: dict[str, dict[str, Any]] = {}
        seen_req_ids: set[str] = set()

        for el in elements:
            if el.get("@type") != "RequirementUsage":
                continue
            if (
                el.get("sysx:declaredKeyword") == "verify"
                or _is_inside_verification_case(el, by_id)
                or _is_inside_use_case(el, by_id)
            ):
                continue

            loc = _extract_location(el, by_id, workspace_root, fallback_rel)
            short_name = el.get("declaredShortName")
            qname = str(el.get("qualifiedName") or el.get("declaredName") or el["@id"])
            title = str(el.get("declaredName") or el.get("name") or short_name or qname)

            if not isinstance(short_name, str) or not short_name.strip():
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "MISSING_REQ_ID",
                        "message": (
                            f"RequirementUsage '{qname}' is missing a <'REQ-...'> short name."
                        ),
                        "location": loc,
                    }
                )
                continue

            req_id = short_name.strip()
            if not REQ_ID_PATTERN.match(req_id):
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "INVALID_REQ_ID",
                        "message": f"Invalid requirement ID '{req_id}' on '{qname}'.",
                        "location": loc,
                    }
                )
                continue

            if req_id in seen_req_ids:
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "DUPLICATE_REQ_ID",
                        "message": f"Duplicate requirement ID '{req_id}' on '{qname}'.",
                        "location": loc,
                    }
                )
                continue

            seen_req_ids.add(req_id)
            def_qname: str | None = None
            for type_key in ("type", "definition"):
                for tid in _ref_ids(el.get(type_key)):
                    t_el = by_id.get(tid)
                    if t_el and isinstance(t_el.get("qualifiedName"), str):
                        def_qname = t_el["qualifiedName"]
                        break
                if def_qname:
                    break

            req_review_status, req_inferred_source, req_doc_without_marker = parse_review_metadata(
                _extract_doc(el, by_id)
            )
            raw_attachments, req_description = parse_attach_directives(req_doc_without_marker)
            req_record: dict[str, Any] = {
                "_elem_id": el["@id"],
                "_raw_attachments": raw_attachments,
                "req_id": req_id,
                "parent_req_id": None,
                "children_req_ids": [],
                "is_leaf": True,
                "qname": qname,
                "def_qname": def_qname,
                "title": title,
                "description": req_description,
                "review_status": req_review_status,
                "inferred_source": req_inferred_source,
                "constraints": _extract_constraints(
                    el, by_id, source_cache, workspace_root, fallback_rel
                ),
                "location": loc,
                "satisfied_by": [],
                "allocated_functions": [],
                "model_verifications": [],
                "model_check_status": "not_applicable",
                "impl_links": [],
                "test_case_ids": [],
                "warning_reasons": [],
                "overall_status": "unlinked",
            }
            req_by_elem_id[el["@id"]] = req_record
            req_by_id[req_id] = req_record
            req_by_qname[qname] = req_record

        # Build parent/children hierarchy between RequirementUsage records.
        for elem_id, req_record in req_by_elem_id.items():
            el = by_id[elem_id]
            owner_id = _ref_id(el.get("owner"))
            if owner_id and owner_id in req_by_elem_id:
                parent_record = req_by_elem_id[owner_id]
                req_record["parent_req_id"] = parent_record["req_id"]
                parent_record["children_req_ids"].append(req_record["req_id"])
                parent_record["is_leaf"] = False

        # 2. Extract FunctionElement entries from usages carrying a <'FUNC-...'> short name.
        func_by_elem_id: dict[str, dict[str, Any]] = {}
        func_by_id: dict[str, dict[str, Any]] = {}
        seen_func_ids: set[str] = set()

        for el in elements:
            el_type = el.get("@type")
            if el_type not in FUNC_KIND_MAP:
                continue
            short_name = el.get("declaredShortName")
            if not isinstance(short_name, str) or not short_name.strip():
                # PartUsage or StateUsage without a FUNC tag is structural/behavioral only.
                continue

            loc = _extract_location(el, by_id, workspace_root, fallback_rel)
            qname = str(el.get("qualifiedName") or el.get("declaredName") or el["@id"])
            title = str(el.get("declaredName") or el.get("name") or short_name)
            func_id = short_name.strip()

            if not FUNC_ID_PATTERN.match(func_id):
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "INVALID_FUNC_ID",
                        "message": f"Invalid function ID '{func_id}' on '{qname}'.",
                        "location": loc,
                    }
                )
                continue

            if func_id in seen_func_ids:
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "DUPLICATE_FUNC_ID",
                        "message": f"Duplicate function ID '{func_id}' on '{qname}'.",
                        "location": loc,
                    }
                )
                continue

            seen_func_ids.add(func_id)
            func_review_status, func_inferred_source, func_description = parse_review_metadata(
                _extract_doc(el, by_id)
            )
            func_record: dict[str, Any] = {
                "_elem_id": el["@id"],
                "func_id": func_id,
                "qname": qname,
                "title": title,
                "description": func_description,
                "review_status": func_review_status,
                "inferred_source": func_inferred_source,
                "kind": FUNC_KIND_MAP[el_type],
                "owner_component_id": None,
                "allocated_req_ids": [],
                "impl_links": [],
                "overall_status": "none",
                "location": loc,
            }
            func_by_elem_id[el["@id"]] = func_record
            func_by_id[func_id] = func_record

        # 2b. Extract UseCaseUsage entries carrying a <'UC-...'> short name.
        uc_by_elem_id: dict[str, dict[str, Any]] = {}
        uc_by_id: dict[str, dict[str, Any]] = {}
        seen_uc_ids: set[str] = set()

        for el in elements:
            if el.get("@type") != "UseCaseUsage":
                continue

            loc = _extract_location(el, by_id, workspace_root, fallback_rel)
            short_name = el.get("declaredShortName")
            qname = str(el.get("qualifiedName") or el.get("declaredName") or el["@id"])
            title = str(el.get("declaredName") or el.get("name") or short_name or qname)

            if not isinstance(short_name, str) or not short_name.strip():
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "MISSING_UC_ID",
                        "message": f"UseCaseUsage '{qname}' is missing a <'UC-...'> short name.",
                        "location": loc,
                    }
                )
                continue

            uc_id = short_name.strip()
            if not UC_ID_PATTERN.match(uc_id):
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "INVALID_UC_ID",
                        "message": f"Invalid use case ID '{uc_id}' on '{qname}'.",
                        "location": loc,
                    }
                )
                continue

            if uc_id in seen_uc_ids:
                structural_errors += 1
                diagnostics.append(
                    {
                        "severity": "error",
                        "source": "ir_validator",
                        "code": "DUPLICATE_UC_ID",
                        "message": f"Duplicate use case ID '{uc_id}' on '{qname}'.",
                        "location": loc,
                    }
                )
                continue

            seen_uc_ids.add(uc_id)
            uc_review_status, uc_inferred_source, uc_description = parse_review_metadata(
                _extract_doc(el, by_id)
            )
            objective_text: str | None = None
            obj_ref_id = _ref_id(el.get("objectiveRequirement"))
            if not obj_ref_id:
                for rel_id in _ref_ids(el.get("ownedRelationship")):
                    rel_el = by_id.get(rel_id)
                    if rel_el and rel_el.get("@type") == "ObjectiveMembership":
                        targets = _ref_ids(rel_el.get("target"))
                        if targets:
                            obj_ref_id = targets[0]
                            break
            if obj_ref_id and obj_ref_id in by_id:
                objective_text = _extract_doc(by_id[obj_ref_id], by_id)

            uc_record: dict[str, Any] = {
                "_elem_id": el["@id"],
                "uc_id": uc_id,
                "qname": qname,
                "title": title,
                "description": uc_description,
                "objective": objective_text,
                "review_status": uc_review_status,
                "inferred_source": uc_inferred_source,
                "subject_id": None,
                "subject_name": None,
                "actor_ids": [],
                "included_uc_ids": [],
                "activity_ids": [],
                "allocated_req_ids": [],
                "decision_ids": [],
                "overall_status": "none",
                "location": loc,
            }
            uc_by_elem_id[el["@id"]] = uc_record
            uc_by_id[uc_id] = uc_record

        # 3. Expand architecture PartNodes and ConnectionEdges from root PartUsages.
        nodes: list[dict[str, Any]] = []
        nodes_by_id: dict[str, dict[str, Any]] = {}
        connections: list[dict[str, Any]] = []
        def_id_to_instance_ids: dict[str, list[str]] = {}
        usage_id_to_instance_id: dict[str, str] = {}

        root_part_usages: list[dict[str, Any]] = []
        for el in elements:
            if el.get("@type") != "PartUsage":
                continue
            if _is_inside_use_case(el, by_id):
                continue
            owner_id = _ref_id(el.get("owner"))
            owner_el = by_id.get(owner_id) if owner_id else None
            owner_type = owner_el.get("@type") if owner_el else None
            if owner_type not in ("PartDefinition", "PartUsage"):
                root_part_usages.append(el)

        def _get_part_def_el(part_el: dict[str, Any]) -> dict[str, Any] | None:
            for key in ("partDefinition", "definition", "type"):
                for tid in _ref_ids(part_el.get(key)):
                    t_el = by_id.get(tid)
                    if t_el and t_el.get("@type") == "PartDefinition":
                        return t_el
            return None

        def _owned_members_of_type(
            container: dict[str, Any], target_type: str
        ) -> list[dict[str, Any]]:
            found: list[dict[str, Any]] = []
            for mid in _ref_ids(container.get("ownedMember")):
                m_el = by_id.get(mid)
                if m_el and m_el.get("@type") == target_type:
                    found.append(m_el)
            return found

        def _expand_part(part_el: dict[str, Any], parent_instance_id: str | None) -> str:
            part_name = str(part_el.get("declaredName") or part_el.get("name") or part_el["@id"])
            part_qname = str(part_el.get("qualifiedName") or part_name)
            instance_id = (
                part_qname if parent_instance_id is None else f"{parent_instance_id}::{part_name}"
            )

            def_el = _get_part_def_el(part_el)
            def_qname = def_el.get("qualifiedName") if def_el else None
            if def_el:
                def_id_to_instance_ids.setdefault(def_el["@id"], []).append(instance_id)
            usage_id_to_instance_id[part_el["@id"]] = instance_id

            # Collect ports from the PartUsage and its PartDefinition (deduplicated by name).
            port_els: list[dict[str, Any]] = []
            seen_port_names: set[str] = set()
            for container in (part_el, def_el):
                if not container:
                    continue
                for p_el in _owned_members_of_type(container, "PortUsage"):
                    p_name = str(p_el.get("declaredName") or p_el.get("name") or p_el["@id"])
                    if p_name not in seen_port_names:
                        seen_port_names.add(p_name)
                        port_els.append(p_el)

            ports: list[dict[str, Any]] = []
            for p_el in port_els:
                p_name = str(p_el.get("declaredName") or p_el.get("name") or p_el["@id"])
                ports.append(
                    {
                        "id": f"{instance_id}.{p_name}",
                        "qname": str(p_el.get("qualifiedName") or f"{instance_id}.{p_name}"),
                        "name": p_name,
                        "direction": _infer_port_direction(p_el),
                        "type_qname": _resolve_port_type_qname(p_el, by_id),
                        "location": _extract_location(p_el, by_id, workspace_root, fallback_rel),
                    }
                )

            # Link owned FUNC elements from both the PartUsage and its PartDefinition.
            owned_func_ids: list[str] = []
            part_func_rec = func_by_elem_id.get(part_el["@id"])
            part_func_id: str | None = None
            if part_func_rec:
                resolved_part_func_id = str(part_func_rec["func_id"])
                part_func_id = resolved_part_func_id
                owned_func_ids.append(resolved_part_func_id)
                if parent_instance_id is not None:
                    part_func_rec["owner_component_id"] = parent_instance_id

            for container in (part_el, def_el):
                if not container:
                    continue
                for mid in _ref_ids(container.get("ownedMember")):
                    f_rec = func_by_elem_id.get(mid)
                    if f_rec and f_rec["func_id"] not in owned_func_ids:
                        owned_func_ids.append(f_rec["func_id"])
                        if f_rec["owner_component_id"] is None:
                            f_rec["owner_component_id"] = instance_id

            # Prefer PartUsage documentation, falling back to its PartDefinition documentation.
            raw_part_doc = _extract_doc(part_el, by_id)
            if raw_part_doc is None and def_el is not None:
                raw_part_doc = _extract_doc(def_el, by_id)
            node_review_status, node_inferred_source, description = parse_review_metadata(
                raw_part_doc
            )

            node_dict: dict[str, Any] = {
                "id": instance_id,
                "qname": part_qname,
                "name": part_name,
                "description": description,
                "review_status": node_review_status,
                "inferred_source": node_inferred_source,
                "kind": "part",
                "def_qname": def_qname,
                "func_id": part_func_id,
                "owned_func_ids": owned_func_ids,
                "parent_id": parent_instance_id,
                "children_ids": [],
                "ports": ports,
                "allocated_req_ids": [],
                "status": "none",
                "location": _extract_location(part_el, by_id, workspace_root, fallback_rel),
            }
            nodes.append(node_dict)
            nodes_by_id[instance_id] = node_dict

            # Recursively expand child PartUsages declared in PartUsage or its PartDefinition.
            child_usage_els: list[dict[str, Any]] = []
            child_scope_map: dict[str, str] = {}
            seen_child_names: set[str] = set()
            for container in (part_el, def_el):
                if not container:
                    continue
                for c_el in _owned_members_of_type(container, "PartUsage"):
                    c_name = str(c_el.get("declaredName") or c_el.get("name") or c_el["@id"])
                    if c_name not in seen_child_names:
                        seen_child_names.add(c_name)
                        child_usage_els.append(c_el)

            for c_el in child_usage_els:
                child_instance_id = _expand_part(c_el, instance_id)
                node_dict["children_ids"].append(child_instance_id)
                child_scope_map[c_el["@id"]] = child_instance_id

            # Resolve ConnectionUsages scoped inside this PartUsage or its PartDefinition.
            for container in (part_el, def_el):
                if not container:
                    continue
                for conn_el in _owned_members_of_type(container, "ConnectionUsage"):
                    src_ref = _ref_id(conn_el.get("sourceFeature"))
                    tgt_refs = _ref_ids(conn_el.get("targetFeature"))
                    if not src_ref or not tgt_refs:
                        end_refs = _ref_ids(conn_el.get("connectorEnd"))
                        if len(end_refs) >= 2:
                            src_ref, tgt_refs = end_refs[0], [end_refs[1]]
                    if not src_ref or not tgt_refs:
                        continue

                    src_chain = _resolve_chain_elements(src_ref, by_id)
                    tgt_chain = _resolve_chain_elements(tgt_refs[0], by_id)
                    from_node_id, from_port_id = _resolve_connection_endpoint(
                        src_chain, instance_id, child_scope_map
                    )
                    to_node_id, to_port_id = _resolve_connection_endpoint(
                        tgt_chain, instance_id, child_scope_map
                    )
                    if from_node_id in nodes_by_id and to_node_id in nodes_by_id:
                        connections.append(
                            {
                                "id": f"conn_{len(connections)}",
                                "from_node_id": from_node_id,
                                "from_port_id": from_port_id,
                                "to_node_id": to_node_id,
                                "to_port_id": to_port_id,
                                "label": conn_el.get("declaredName"),
                                "location": _extract_location(
                                    conn_el, by_id, workspace_root, fallback_rel
                                ),
                            }
                        )

            return instance_id

        def _resolve_connection_endpoint(
            chain: list[dict[str, Any]],
            current_instance_id: str,
            child_scope_map: dict[str, str],
        ) -> tuple[str, str | None]:
            """Resolve connector end chain (e.g. [webClient, apiOut]) to node & port IDs."""
            node_id = current_instance_id
            port_id: str | None = None
            for step in chain:
                step_type = step.get("@type")
                if step_type == "PartUsage":
                    node_id = child_scope_map.get(
                        step["@id"], usage_id_to_instance_id.get(step["@id"], node_id)
                    )
                elif step_type == "PortUsage":
                    port_name = str(step.get("declaredName") or step.get("name") or step["@id"])
                    port_id = f"{node_id}.{port_name}"
            return node_id, port_id

        for root_part in root_part_usages:
            _expand_part(root_part, None)

        # Build a quote-normalized node lookup so Japanese '...' names resolve cleanly.
        nodes_by_norm_id: dict[str, dict[str, Any]] = {
            _normalize_qname_key(node_id): node for node_id, node in nodes_by_id.items()
        }

        # 3b. Resolve UseCase subjects, actors, and included UseCases.
        actors_by_id: dict[str, dict[str, Any]] = {}
        uc_by_pkg_and_name: dict[tuple[str | None, str], dict[str, Any]] = {}
        for uc_elem_id, uc_rec in uc_by_elem_id.items():
            uc_el = by_id[uc_elem_id]
            pkg_id = _ref_id(uc_el.get("owner"))
            uc_name = str(uc_el.get("declaredName") or uc_el.get("name") or "")
            if uc_name:
                uc_by_pkg_and_name[(pkg_id, uc_name)] = uc_rec

        for uc_elem_id, uc_rec in uc_by_elem_id.items():
            uc_el = by_id[uc_elem_id]

            # Resolve subject instance ID and display name.
            subj_param_id = _ref_id(uc_el.get("subjectParameter"))
            if not subj_param_id:
                for rel_id in _ref_ids(uc_el.get("ownedRelationship")):
                    rel_el = by_id.get(rel_id)
                    if rel_el and rel_el.get("@type") == "SubjectMembership":
                        targets = _ref_ids(rel_el.get("target"))
                        if targets:
                            subj_param_id = targets[0]
                            break
            if subj_param_id and subj_param_id in by_id:
                subj_el = by_id[subj_param_id]
                resolved_inst_id: str | None = None
                # Follow FeatureValue -> FeatureReferenceExpression -> referent (`subject s = app`).
                for rel_id in _ref_ids(subj_el.get("ownedRelationship")):
                    rel_el = by_id.get(rel_id)
                    if not rel_el or rel_el.get("@type") != "FeatureValue":
                        continue
                    val_id = _ref_id(rel_el.get("value")) or (
                        _ref_ids(rel_el.get("target"))[0]
                        if _ref_ids(rel_el.get("target"))
                        else None
                    )
                    val_el = by_id.get(val_id) if val_id else None
                    if not val_el:
                        continue
                    ref_id = _ref_id(val_el.get("referent"))
                    if ref_id:
                        ref_chain = _resolve_chain_elements(ref_id, by_id)
                        if ref_chain:
                            leaf_ref = ref_chain[-1]
                            resolved_inst_id = usage_id_to_instance_id.get(
                                leaf_ref["@id"]
                            ) or leaf_ref.get("qualifiedName")
                            break
                if resolved_inst_id is None:
                    # Fallback for typed subject declarations (`subject sys : AppDef;`).
                    for type_key in ("partDefinition", "definition", "type"):
                        for tid in _ref_ids(subj_el.get(type_key)):
                            if tid in def_id_to_instance_ids:
                                resolved_inst_id = def_id_to_instance_ids[tid][0]
                                break
                        if resolved_inst_id:
                            break
                if resolved_inst_id and resolved_inst_id in nodes_by_id:
                    uc_rec["subject_id"] = resolved_inst_id
                    uc_rec["subject_name"] = nodes_by_id[resolved_inst_id]["name"]
                elif resolved_inst_id:
                    norm_inst = _normalize_qname_key(resolved_inst_id)
                    if norm_inst in nodes_by_norm_id:
                        matched_node = nodes_by_norm_id[norm_inst]
                        uc_rec["subject_id"] = matched_node["id"]
                        uc_rec["subject_name"] = matched_node["name"]
                    else:
                        uc_rec["subject_id"] = resolved_inst_id
                        uc_rec["subject_name"] = resolved_inst_id.split("::")[-1].strip("'")
                else:
                    fallback_subj_name = subj_el.get("declaredName") or subj_el.get("name")
                    if isinstance(fallback_subj_name, str) and fallback_subj_name.strip():
                        uc_rec["subject_name"] = fallback_subj_name.strip()

            # Resolve actors from actorParameter (or ActorMembership targets).
            actor_param_ids = _ref_ids(uc_el.get("actorParameter"))
            if not actor_param_ids:
                for rel_id in _ref_ids(uc_el.get("ownedRelationship")):
                    rel_el = by_id.get(rel_id)
                    if rel_el and rel_el.get("@type") == "ActorMembership":
                        actor_param_ids.extend(_ref_ids(rel_el.get("target")))
            for act_param_id in actor_param_ids:
                act_el = by_id.get(act_param_id)
                if not act_el:
                    continue
                actor_def_el = _get_part_def_el(act_el)
                source_el = actor_def_el or act_el
                actor_qname = str(
                    source_el.get("qualifiedName")
                    or source_el.get("declaredName")
                    or source_el["@id"]
                )
                actor_name = str(
                    source_el.get("declaredName")
                    or source_el.get("name")
                    or actor_qname.split("::")[-1].strip("'")
                )
                actor_desc = _extract_doc(source_el, by_id)
                if actor_desc is None and actor_def_el is not None:
                    actor_desc = _extract_doc(act_el, by_id)
                actor_loc = _extract_location(source_el, by_id, workspace_root, fallback_rel)
                actor_entry = actors_by_id.get(actor_qname)
                if actor_entry is None:
                    actor_entry = {
                        "id": actor_qname,
                        "qname": actor_qname,
                        "name": actor_name,
                        "description": actor_desc,
                        "use_case_ids": [],
                        "location": actor_loc,
                    }
                    actors_by_id[actor_qname] = actor_entry
                if uc_rec["uc_id"] not in actor_entry["use_case_ids"]:
                    actor_entry["use_case_ids"].append(uc_rec["uc_id"])
                if actor_qname not in uc_rec["actor_ids"]:
                    uc_rec["actor_ids"].append(actor_qname)

            # Resolve included UseCases (`include <otherUseCase>;`).
            pkg_id = _ref_id(uc_el.get("owner"))
            for mid in _ref_ids(uc_el.get("ownedMember")):
                inc_el = by_id.get(mid)
                if not inc_el or inc_el.get("@type") != "IncludeUseCaseUsage":
                    continue
                target_elem_id: str | None = None
                for rel_id in _ref_ids(inc_el.get("ownedRelationship")):
                    rel_el = by_id.get(rel_id)
                    if not rel_el:
                        continue
                    cand_id = _ref_id(rel_el.get("referencedFeature")) or _ref_id(
                        rel_el.get("subsettedFeature")
                    )
                    if cand_id:
                        target_elem_id = cand_id
                        break
                if not target_elem_id:
                    target_elem_id = _ref_id(inc_el.get("useCaseIncluded"))
                target_uc: dict[str, Any] | None = None
                if target_elem_id and target_elem_id in uc_by_elem_id:
                    target_uc = uc_by_elem_id[target_elem_id]
                else:
                    inc_name = str(inc_el.get("declaredName") or inc_el.get("name") or "")
                    if inc_name:
                        target_uc = uc_by_pkg_and_name.get((pkg_id, inc_name))
                if target_uc and target_uc["uc_id"] != uc_rec["uc_id"]:
                    if target_uc["uc_id"] not in uc_rec["included_uc_ids"]:
                        uc_rec["included_uc_ids"].append(target_uc["uc_id"])

        # 4. Resolve AllocationUsage (FUNC -> REQ, and UC -> REQ).
        for el in elements:
            if el.get("@type") != "AllocationUsage":
                continue
            src_chain = _resolve_chain_elements(_ref_id(el.get("sourceFeature")), by_id)
            tgt_refs = _ref_ids(el.get("targetFeature"))
            tgt_chain = _resolve_chain_elements(tgt_refs[0] if tgt_refs else None, by_id)
            if not src_chain or not tgt_chain:
                continue

            req_rec = next(
                (
                    req_by_elem_id[item["@id"]]
                    for item in reversed(tgt_chain)
                    if item["@id"] in req_by_elem_id
                ),
                None,
            )
            if not req_rec:
                continue

            uc_src = next(
                (
                    uc_by_elem_id[item["@id"]]
                    for item in reversed(src_chain)
                    if item["@id"] in uc_by_elem_id
                ),
                None,
            )
            if uc_src is not None:
                if req_rec["req_id"] not in uc_src["allocated_req_ids"]:
                    uc_src["allocated_req_ids"].append(req_rec["req_id"])
                continue

            func_rec = next(
                (
                    func_by_elem_id[item["@id"]]
                    for item in reversed(src_chain)
                    if item["@id"] in func_by_elem_id
                ),
                None,
            )
            if not func_rec:
                continue

            if func_rec["func_id"] not in req_rec["allocated_functions"]:
                req_rec["allocated_functions"].append(func_rec["func_id"])
            if req_rec["req_id"] not in func_rec["allocated_req_ids"]:
                func_rec["allocated_req_ids"].append(req_rec["req_id"])

            comp_id = func_rec.get("owner_component_id")
            if comp_id and comp_id in nodes_by_id:
                node = nodes_by_id[comp_id]
                if req_rec["req_id"] not in node["allocated_req_ids"]:
                    node["allocated_req_ids"].append(req_rec["req_id"])

        # 5. Map opensysml satisfaction verdicts by normalized requirement qualifiedName.
        verdicts_by_req_qname: dict[str, list[Any]] = {}
        for verdict in verdicts:
            req_qname = str(getattr(verdict, "requirement_id", "") or "").strip()
            if req_qname:
                verdicts_by_req_qname.setdefault(_normalize_qname_key(req_qname), []).append(
                    verdict
                )

        # Resolve SatisfyRequirementUsage elements and pair them with SDK verdicts.
        for el in elements:
            if el.get("@type") != "SatisfyRequirementUsage":
                continue
            ref_target_id = _ref_id(el.get("references"))
            if not ref_target_id:
                rs_id = _ref_id(el.get("ownedReferenceSubsetting"))
                if rs_id and rs_id in by_id:
                    ref_target_id = _ref_id(by_id[rs_id].get("referencedFeature"))
            req_chain = _resolve_chain_elements(ref_target_id, by_id)
            req_rec = next(
                (
                    req_by_elem_id[item["@id"]]
                    for item in reversed(req_chain)
                    if item["@id"] in req_by_elem_id
                ),
                None,
            )
            if not req_rec:
                continue

            subj_raw = el.get("subject")
            subj_qname = ""
            subj_func_id: str | None = None
            matched_node: dict[str, Any] | None = None

            if isinstance(subj_raw, dict):
                subj_ref_id = _ref_id(subj_raw)
                subj_el = by_id.get(subj_ref_id or "")
                if subj_el:
                    subj_qname = str(
                        subj_el.get("qualifiedName")
                        or subj_el.get("declaredName")
                        or subj_el["@id"]
                    )
                    matched_node = nodes_by_id.get(subj_qname) or nodes_by_norm_id.get(
                        _normalize_qname_key(subj_qname)
                    )
                    if matched_node:
                        subj_qname = matched_node["id"]
                        subj_func_id = matched_node.get("func_id")
                    elif subj_el["@id"] in func_by_elem_id:
                        subj_func_id = func_by_elem_id[subj_el["@id"]]["func_id"]
                else:
                    subj_qname = str(el.get("qualifiedName") or el["@id"])
            elif isinstance(subj_raw, str) and subj_raw.strip():
                owner_el = by_id.get(_ref_id(el.get("owner")) or "")
                owner_qname = owner_el.get("qualifiedName") if owner_el else None
                dotted = "::".join(part.strip() for part in subj_raw.split(".") if part.strip())
                candidates = [dotted]
                if isinstance(owner_qname, str) and owner_qname:
                    candidates.insert(0, f"{owner_qname}::{dotted}")
                for cand in candidates:
                    node = nodes_by_id.get(cand) or nodes_by_norm_id.get(_normalize_qname_key(cand))
                    if node:
                        matched_node = node
                        subj_qname = node["id"]
                        subj_func_id = node.get("func_id")
                        break
                    el_match = by_qname.get(cand) or by_norm_qname.get(_normalize_qname_key(cand))
                    if el_match and el_match["@id"] in func_by_elem_id:
                        subj_qname = cand
                        subj_func_id = func_by_elem_id[el_match["@id"]]["func_id"]
                        break
                if not subj_qname:
                    subj_qname = candidates[0] if owner_qname and "::" not in dotted else dotted
            else:
                subj_qname = str(el.get("qualifiedName") or el["@id"])

            matching_verdicts = verdicts_by_req_qname.get(
                _normalize_qname_key(req_rec["qname"]), []
            )
            sat_status: Literal["holds", "fails", "unresolved"] = (
                normalize_verdict_status(matching_verdicts[0])
                if matching_verdicts
                else "unresolved"
            )
            sat_loc = _extract_location(el, by_id, workspace_root, fallback_rel)
            req_rec["satisfied_by"].append(
                {
                    "qname": subj_qname,
                    "func_id": subj_func_id,
                    "status": sat_status,
                    "inherited_from_req_id": None,
                    "location": sat_loc,
                }
            )
            if subj_func_id:
                if subj_func_id not in req_rec["allocated_functions"]:
                    req_rec["allocated_functions"].append(subj_func_id)
                f_rec = func_by_id[subj_func_id]
                if req_rec["req_id"] not in f_rec["allocated_req_ids"]:
                    f_rec["allocated_req_ids"].append(req_rec["req_id"])
            if matched_node is None:
                matched_node = nodes_by_id.get(subj_qname) or nodes_by_norm_id.get(
                    _normalize_qname_key(subj_qname)
                )
            if matched_node is not None:
                if req_rec["req_id"] not in matched_node["allocated_req_ids"]:
                    matched_node["allocated_req_ids"].append(req_rec["req_id"])

        # Propagate parent satisfy assertions to descendants that do not override them.
        def _inherit_satisfactions(
            req_rec: dict[str, Any], inherited: list[dict[str, Any]]
        ) -> None:
            existing_qnames = {entry["qname"] for entry in req_rec["satisfied_by"]}
            for entry in inherited:
                if entry["qname"] not in existing_qnames:
                    req_rec["satisfied_by"].append(entry)
                    if entry["func_id"] and entry["func_id"] not in req_rec["allocated_functions"]:
                        req_rec["allocated_functions"].append(entry["func_id"])
            next_inherited = [
                {
                    **entry,
                    "inherited_from_req_id": entry["inherited_from_req_id"] or req_rec["req_id"],
                }
                for entry in req_rec["satisfied_by"]
            ]
            for child_id in req_rec["children_req_ids"]:
                _inherit_satisfactions(req_by_id[child_id], next_inherited)

        for req_rec in req_by_id.values():
            if req_rec["parent_req_id"] is None:
                _inherit_satisfactions(req_rec, [])

        # Collect deduplicated VerificationVerdicts and compute model_check_status per requirement.
        for req_rec in req_by_id.values():
            req_verdicts = verdicts_by_req_qname.get(_normalize_qname_key(req_rec["qname"]), [])
            seen_verifs: set[tuple[str, str, str, str]] = set()
            for v in req_verdicts:
                engine = str(getattr(v, "engine", "") or "")
                strength = str(getattr(v, "strength", "") or "")
                for verif in getattr(v, "verifications", ()) or ():
                    case_qname = str(getattr(verif, "case_id", "") or "unknown_case")
                    verif_kind = str(getattr(verif, "kind", "") or "inconclusive").lower()
                    norm_verdict = VERIFICATION_KIND_MAP.get(verif_kind, "inconclusive")
                    dedup_key = (case_qname, norm_verdict, engine, strength)
                    if dedup_key in seen_verifs:
                        continue
                    seen_verifs.add(dedup_key)
                    case_el = by_qname.get(case_qname) or by_norm_qname.get(
                        _normalize_qname_key(case_qname)
                    )
                    req_rec["model_verifications"].append(
                        {
                            "case_qname": case_qname,
                            "verdict": norm_verdict,
                            "engine": engine,
                            "strength": strength,
                            "location": (
                                _extract_location(case_el, by_id, workspace_root, fallback_rel)
                                if case_el
                                else None
                            ),
                        }
                    )
            req_rec["model_verifications"].sort(
                key=lambda item: (item["case_qname"], item["verdict"])
            )

            verdict_statuses: list[Literal["holds", "fails", "unresolved"]] = [
                normalize_verdict_status(v) for v in req_verdicts
            ]
            if not verdict_statuses and req_rec["satisfied_by"]:
                verdict_statuses = [entry["status"] for entry in req_rec["satisfied_by"]]
            req_rec["model_check_status"] = normalize_model_check_status(
                verdict_statuses=verdict_statuses,
                has_constraints=bool(req_rec["constraints"]),
            )

        # 6. Extract BehaviorMachines from StateDefinition / ExhibitStateUsage.
        behaviors = self._extract_behaviors(
            elements=elements,
            by_id=by_id,
            def_id_to_instance_ids=def_id_to_instance_ids,
            func_by_elem_id=func_by_elem_id,
            workspace_root=workspace_root,
            fallback_rel=fallback_rel,
        )

        # 7. Extract ActivityFlows from ActionDefinition control/data-flow graphs (Ext-A Level 2).
        activities = self._extract_activities(
            elements=elements,
            by_id=by_id,
            def_id_to_instance_ids=def_id_to_instance_ids,
            usage_id_to_instance_id=usage_id_to_instance_id,
            func_by_elem_id=func_by_elem_id,
            workspace_root=workspace_root,
            fallback_rel=fallback_rel,
        )

        # 7b. Resolve UseCase -> ActivityFlow links from PerformActionUsage members.
        valid_activity_ids = {str(act["id"]) for act in activities}
        for uc_elem_id, uc_rec in uc_by_elem_id.items():
            uc_el = by_id[uc_elem_id]
            for mid in _ref_ids(uc_el.get("ownedMember")):
                m_el = by_id.get(mid)
                if not m_el or m_el.get("@type") != "PerformActionUsage":
                    continue
                for type_key in ("actionDefinition", "definition", "type"):
                    for tid in _ref_ids(m_el.get(type_key)):
                        ad_el = by_id.get(tid)
                        if not ad_el:
                            continue
                        ad_qname = str(ad_el.get("qualifiedName") or "")
                        if ad_qname in valid_activity_ids:
                            if ad_qname not in uc_rec["activity_ids"]:
                                uc_rec["activity_ids"].append(ad_qname)

        # Capture raw @attach directives before stripping internal helper keys.
        raw_attachments_by_req = {
            req_id: list(rec.get("_raw_attachments", []))
            for req_id, rec in req_by_id.items()
            if rec.get("_raw_attachments")
        }

        # Strip internal helper keys before running Open-World ontology checks and returning.
        requirements = [
            {k: v for k, v in rec.items() if not k.startswith("_")} for rec in req_by_id.values()
        ]
        functions = [
            {k: v for k, v in rec.items() if not k.startswith("_")} for rec in func_by_id.values()
        ]
        use_cases = [
            {k: v for k, v in rec.items() if not k.startswith("_")} for rec in uc_by_id.values()
        ]
        actors = list(actors_by_id.values())

        structural_errors += _lint_ontology(
            elements=elements,
            by_id=by_id,
            nodes=nodes,
            functions=functions,
            requirements=requirements,
            use_cases=use_cases,
            diagnostics=diagnostics,
            workspace_root=workspace_root,
            fallback_rel=fallback_rel,
        )

        return ModelExtractResult(
            opensysml_version=sdk_version,
            model_files=rel_files,
            model_valid=model_valid,
            structural_errors=structural_errors,
            diagnostics=diagnostics,
            requirements=requirements,
            functions=functions,
            actors=actors,
            use_cases=use_cases,
            architecture={
                "nodes": nodes,
                "connections": connections,
                "mermaid": None,
            },
            behaviors=behaviors,
            activities=activities,
            raw_attachments_by_req=raw_attachments_by_req,
        )

    def _extract_behaviors(
        self,
        *,
        elements: list[dict[str, Any]],
        by_id: dict[str, dict[str, Any]],
        def_id_to_instance_ids: dict[str, list[str]],
        func_by_elem_id: dict[str, dict[str, Any]],
        workspace_root: Path,
        fallback_rel: str,
    ) -> list[dict[str, Any]]:
        """Extract StateDefinitions and their states/transitions into BehaviorMachine dicts."""
        # Map StateDefinition @id -> owning component instance ID via ExhibitStateUsage.
        state_def_owner_component: dict[str, str] = {}
        state_def_func_id: dict[str, str | None] = {}
        for el in elements:
            if el.get("@type") != "ExhibitStateUsage":
                continue
            owner_id = _ref_id(el.get("owner"))
            owner_inst_id: str | None = None
            if owner_id and owner_id in def_id_to_instance_ids:
                owner_inst_id = def_id_to_instance_ids[owner_id][0]
            func_rec = func_by_elem_id.get(el["@id"])
            for key in ("stateDefinition", "definition", "type"):
                for sd_id in _ref_ids(el.get(key)):
                    if owner_inst_id and sd_id not in state_def_owner_component:
                        state_def_owner_component[sd_id] = owner_inst_id
                    if func_rec and sd_id not in state_def_func_id:
                        state_def_func_id[sd_id] = func_rec["func_id"]

        behaviors: list[dict[str, Any]] = []
        for el in elements:
            if el.get("@type") != "StateDefinition":
                continue
            sd_id = el["@id"]
            sd_qname = str(el.get("qualifiedName") or el.get("declaredName") or sd_id)

            # Determine initial state(s) by checking SuccessionAsUsage from entryAction.
            initial_state_elem_ids: set[str] = set()
            entry_id = _ref_id(el.get("entryAction"))
            for conn_id in _ref_ids(el.get("ownedConnection")):
                conn_el = by_id.get(conn_id)
                if not conn_el:
                    continue
                src_ids = _ref_ids(conn_el.get("source"))
                if entry_id and entry_id in src_ids:
                    for tgt_id in _ref_ids(conn_el.get("target")):
                        initial_state_elem_ids.add(tgt_id)

            states: list[dict[str, Any]] = []
            state_id_to_qname: dict[str, str] = {}
            for st_id in _ref_ids(el.get("ownedState")):
                st_el = by_id.get(st_id)
                if not st_el:
                    continue
                st_qname = str(st_el.get("qualifiedName") or st_el.get("declaredName") or st_id)
                st_name = str(st_el.get("declaredName") or st_el.get("name") or st_qname)
                st_func = func_by_elem_id.get(st_id)
                state_id_to_qname[st_id] = st_qname
                states.append(
                    {
                        "id": st_qname,
                        "qname": st_qname,
                        "name": st_name,
                        "func_id": st_func["func_id"] if st_func else None,
                        "is_initial": st_id in initial_state_elem_ids,
                        "parent_id": None,
                        "allocated_req_ids": (
                            list(st_func["allocated_req_ids"]) if st_func else []
                        ),
                        "status": "none",
                        "location": _extract_location(st_el, by_id, workspace_root, fallback_rel),
                    }
                )

            transitions: list[dict[str, Any]] = []
            for mem_id in _ref_ids(el.get("ownedMember")):
                tr_el = by_id.get(mem_id)
                if not tr_el or tr_el.get("@type") != "TransitionUsage":
                    continue
                src_id = _ref_id(tr_el.get("source"))
                tgt_id = _ref_id(tr_el.get("target"))
                if not src_id or not tgt_id:
                    continue
                from_state_id = state_id_to_qname.get(src_id)
                to_state_id = state_id_to_qname.get(tgt_id)
                if not from_state_id or not to_state_id:
                    continue

                trigger_name: str | None = None
                for trig_id in _ref_ids(tr_el.get("triggerAction")):
                    trig_el = by_id.get(trig_id)
                    if not trig_el:
                        continue
                    payload_id = _ref_id(trig_el.get("payloadParameter"))
                    payload_el = by_id.get(payload_id) if payload_id else None
                    if payload_el:
                        for type_key in ("definition", "type"):
                            tids = _ref_ids(payload_el.get(type_key))
                            if tids and tids[0] in by_id:
                                t_el = by_id[tids[0]]
                                trigger_name = (
                                    str(t_el.get("declaredName") or t_el.get("name") or "") or None
                                )
                                break
                    if trigger_name:
                        break

                transitions.append(
                    {
                        "id": f"tr_{len(transitions)}",
                        "name": tr_el.get("declaredName"),
                        "from_state_id": from_state_id,
                        "to_state_id": to_state_id,
                        "trigger": trigger_name,
                        "location": _extract_location(tr_el, by_id, workspace_root, fallback_rel),
                    }
                )

            behaviors.append(
                {
                    "id": sd_qname,
                    "qname": sd_qname,
                    "kind": "state def",
                    "func_id": state_def_func_id.get(sd_id),
                    "owner_component_id": state_def_owner_component.get(sd_id),
                    "states": states,
                    "transitions": transitions,
                    "mermaid": None,
                }
            )
        return behaviors

    def _extract_activities(
        self,
        *,
        elements: list[dict[str, Any]],
        by_id: dict[str, dict[str, Any]],
        def_id_to_instance_ids: dict[str, list[str]],
        usage_id_to_instance_id: dict[str, str],
        func_by_elem_id: dict[str, dict[str, Any]],
        workspace_root: Path,
        fallback_rel: str,
    ) -> list[dict[str, Any]]:
        """Extract ActionDefinitions containing control/data flows into ActivityFlow dicts.

        Pure action-type definitions without any control nodes or flow edges are skipped
        so the Activity Flow diagram stays focused on actual pipelines and scenarios.
        """
        # Map ActionDefinition @id -> owning component instance ID if performed by a part.
        action_def_owner_component: dict[str, str] = {}
        for el in elements:
            if el.get("@type") != "PerformActionUsage":
                continue
            owner_id = _ref_id(el.get("owner"))
            if not owner_id or owner_id not in def_id_to_instance_ids:
                continue
            owner_inst_id = def_id_to_instance_ids[owner_id][0]
            for key in ("actionDefinition", "definition", "type"):
                for ad_id in _ref_ids(el.get(key)):
                    if ad_id not in action_def_owner_component:
                        action_def_owner_component[ad_id] = owner_inst_id

        def _extract_guard_label(tr_el: dict[str, Any]) -> str | None:
            """Extract a readable guard condition label from a decision TransitionUsage."""
            for guard_id in _ref_ids(tr_el.get("guardExpression")):
                guard_el = by_id.get(guard_id)
                if not guard_el:
                    continue
                # Prefer the referenced attribute/expression declared name when available.
                referent_id = _ref_id(guard_el.get("referent"))
                if referent_id and referent_id in by_id:
                    ref_el = by_id[referent_id]
                    ref_name = ref_el.get("declaredName") or ref_el.get("name")
                    if isinstance(ref_name, str) and ref_name.strip():
                        return ref_name.strip()
                raw_guard = guard_el.get("sysx:sourceText")
                if isinstance(raw_guard, str) and raw_guard.strip():
                    cleaned = raw_guard.strip().strip("'").strip()
                    if cleaned:
                        return cleaned
            src_text = str(tr_el.get("sysx:sourceText") or "").lstrip()
            if src_text.startswith("else"):
                return "else"
            return None

        def _extract_payload_label(flow_el: dict[str, Any]) -> str | None:
            """Extract the conceptual ItemDef label from a FlowUsage (without requiring params)."""
            for ptype_id in _ref_ids(flow_el.get("payloadType")):
                pt_el = by_id.get(ptype_id)
                if pt_el:
                    name = pt_el.get("declaredName") or pt_el.get("name")
                    if isinstance(name, str) and name.strip():
                        return name.strip()

            # Fallback: inspect payloadFeature or sourceOutputFeature type definitions.
            for ref_key in ("payloadFeature", "sourceOutputFeature"):
                cand_id = _ref_id(flow_el.get(ref_key))
                cand_el = by_id.get(cand_id) if cand_id else None
                if not cand_el:
                    continue
                for type_key in ("definition", "type"):
                    for tid in _ref_ids(cand_el.get(type_key)):
                        t_el = by_id.get(tid)
                        if t_el:
                            name = t_el.get("declaredName") or t_el.get("name")
                            if isinstance(name, str) and name.strip():
                                return name.strip()
            return None

        activities: list[dict[str, Any]] = []
        for ad_el in elements:
            if ad_el.get("@type") != "ActionDefinition":
                continue
            if _is_inside_verification_case(ad_el, by_id):
                continue

            member_els = [by_id[mid] for mid in _ref_ids(ad_el.get("ownedMember")) if mid in by_id]
            has_flow_structure = any(
                m.get("@type")
                in (
                    "SuccessionAsUsage",
                    "TransitionUsage",
                    "FlowUsage",
                    "DecisionNode",
                    "MergeNode",
                    "ForkNode",
                    "JoinNode",
                )
                for m in member_els
            )
            if not has_flow_structure:
                continue

            ad_id = ad_el["@id"]
            ad_qname = str(ad_el.get("qualifiedName") or ad_el.get("declaredName") or ad_id)
            ad_name = str(
                ad_el.get("declaredName")
                or ad_el.get("name")
                or ad_qname.split("::")[-1].strip("'")
            )
            raw_doc = _extract_doc(ad_el, by_id)
            review_status, inferred_source, description = parse_review_metadata(raw_doc)

            # Ordered dict keeps node insertion order deterministic for readability.
            nodes_by_id: dict[str, dict[str, Any]] = {}
            control_elem_to_node_id: dict[str, str] = {}

            # Pre-register control nodes owned directly by this ActionDefinition.
            for m in member_els:
                ctrl_kind = _ACTIVITY_CONTROL_NODE_MAP.get(str(m.get("@type") or ""))
                if not ctrl_kind:
                    continue
                m_id = m["@id"]
                m_qname = str(m.get("qualifiedName") or f"{ad_qname}::{m_id}")
                m_name = str(m.get("declaredName") or m.get("name") or ctrl_kind)
                node_id = f"{ad_qname}::ctrl::{m_id}"
                control_elem_to_node_id[m_id] = node_id
                nodes_by_id[node_id] = {
                    "id": node_id,
                    "qname": m_qname,
                    "name": m_name,
                    "node_kind": ctrl_kind,
                    "func_id": None,
                    "owner_component_id": None,
                    "allocated_req_ids": [],
                    "status": "none",
                    "location": _extract_location(m, by_id, workspace_root, fallback_rel),
                }

            def _ensure_node(
                ref_id: str | None,
                *,
                side: Literal["source", "target"],
                source_text: str,
                fallback_loc: dict[str, Any] | None,
                _ad_qname: str = ad_qname,
                _nodes_by_id: dict[str, dict[str, Any]] = nodes_by_id,
                _control_map: dict[str, str] = control_elem_to_node_id,
            ) -> str | None:
                """Resolve succession/transition/flow endpoint to a canonical ActivityNode ID."""
                if not ref_id:
                    return None

                # 1. Handle standard-library start / done pseudo-nodes.
                if ref_id == _ACTION_START_UUID or (
                    ref_id not in by_id
                    and side == "source"
                    and re.search(r"\bstart\b", source_text)
                ):
                    start_id = f"{_ad_qname}::__start__"
                    if start_id not in _nodes_by_id:
                        _nodes_by_id[start_id] = {
                            "id": start_id,
                            "qname": start_id,
                            "name": "start",
                            "node_kind": "start",
                            "func_id": None,
                            "owner_component_id": None,
                            "allocated_req_ids": [],
                            "status": "none",
                            "location": fallback_loc,
                        }
                    return start_id

                if ref_id == _ACTION_DONE_UUID or (
                    ref_id not in by_id and side == "target" and re.search(r"\bdone\b", source_text)
                ):
                    end_id = f"{_ad_qname}::__end__"
                    if end_id not in _nodes_by_id:
                        _nodes_by_id[end_id] = {
                            "id": end_id,
                            "qname": end_id,
                            "name": "done",
                            "node_kind": "end",
                            "func_id": None,
                            "owner_component_id": None,
                            "allocated_req_ids": [],
                            "status": "none",
                            "location": fallback_loc,
                        }
                    return end_id

                # 2. Direct reference to a registered Decision/Merge/Fork/Join control node.
                if ref_id in _control_map:
                    return _control_map[ref_id]

                chain = _resolve_chain_elements(ref_id, by_id)
                if not chain:
                    return None

                # Check whether the chain ends on a control node.
                for step in reversed(chain):
                    step_id = step.get("@id")
                    if step_id in _control_map:
                        return _control_map[step_id]

                # 3. Resolve referenced FUNC or local action usage, keeping deepest owning part ID.
                action_el: dict[str, Any] | None = None
                func_rec: dict[str, Any] | None = None
                resolved_comp_id: str | None = None
                for step in chain:
                    if step.get("@type") == "PartUsage":
                        part_inst = usage_id_to_instance_id.get(step["@id"])
                        if part_inst:
                            resolved_comp_id = part_inst

                for step in reversed(chain):
                    step_type = step.get("@type")
                    if step_type in ("PerformActionUsage", "ActionUsage"):
                        if action_el is None:
                            action_el = step
                        if step["@id"] in func_by_elem_id:
                            func_rec = func_by_elem_id[step["@id"]]
                            action_el = step
                            break

                if action_el is None:
                    return None

                # Key FUNC-backed nodes by func_id so TransitionUsage (no PartUsage chain) and
                # SuccessionAsUsage/FlowUsage (with PartUsage chain) merge into a single node.
                if func_rec is not None:
                    node_id = f"{_ad_qname}::func::{func_rec['func_id']}"
                    owner_comp = resolved_comp_id or func_rec.get("owner_component_id")
                    if node_id not in _nodes_by_id:
                        _nodes_by_id[node_id] = {
                            "id": node_id,
                            "qname": func_rec["qname"],
                            "name": func_rec["title"],
                            "node_kind": "action",
                            "func_id": func_rec["func_id"],
                            "owner_component_id": owner_comp,
                            "allocated_req_ids": list(func_rec["allocated_req_ids"]),
                            "status": "none",
                            "location": func_rec["location"],
                        }
                    elif owner_comp and not _nodes_by_id[node_id].get("owner_component_id"):
                        _nodes_by_id[node_id]["owner_component_id"] = owner_comp
                    return node_id

                # Local or untagged ActionUsage / PerformActionUsage node.
                act_elem_id = action_el["@id"]
                node_id = f"{_ad_qname}::act::{act_elem_id}"
                if node_id not in _nodes_by_id:
                    act_qname = str(
                        action_el.get("qualifiedName")
                        or action_el.get("declaredName")
                        or act_elem_id
                    )
                    act_name = str(
                        action_el.get("declaredName")
                        or action_el.get("name")
                        or act_qname.split("::")[-1].strip("'")
                    )
                    _nodes_by_id[node_id] = {
                        "id": node_id,
                        "qname": act_qname,
                        "name": act_name,
                        "node_kind": "action",
                        "func_id": None,
                        "owner_component_id": resolved_comp_id,
                        "allocated_req_ids": [],
                        "status": "none",
                        "location": _extract_location(
                            action_el, by_id, workspace_root, fallback_rel
                        ),
                    }
                return node_id

            def _resolve_flow_end_node(
                end_id: str | None,
                fallback_ref: str | None,
                *,
                side: Literal["source", "target"],
                source_text: str,
                fallback_loc: dict[str, Any] | None,
                _nodes_by_id: dict[str, dict[str, Any]] = nodes_by_id,
            ) -> str | None:
                """Resolve a FlowUsage FlowEnd to its target PerformActionUsage/FUNC node.

                OpenSysML 0.14.0 splits `flow of <Item> from <part>.<action> to <part>.<action>`:
                - The FlowEnd's reference subsetting holds the owning PartUsage chain.
                - Its ownedMember ReferenceUsage holds a Redefinition pointing to the action itself.
                """
                end_el = by_id.get(end_id) if end_id else None
                if not end_el:
                    return _ensure_node(
                        fallback_ref,
                        side=side,
                        source_text=source_text,
                        fallback_loc=fallback_loc,
                    )

                # Collect owning part ID from the FlowEnd's reference subsetting chain (if any).
                owner_part_inst: str | None = None
                rs_id = _ref_id(end_el.get("ownedReferenceSubsetting"))
                rs_el = by_id.get(rs_id) if rs_id else None
                part_ref = _ref_id(rs_el.get("referencedFeature")) if rs_el else fallback_ref
                part_chain = _resolve_chain_elements(part_ref, by_id)
                for step in part_chain:
                    if step.get("@type") == "PartUsage":
                        part_inst = usage_id_to_instance_id.get(step["@id"])
                        if part_inst:
                            owner_part_inst = part_inst

                # Follow ownedMember -> ownedRedefinition -> redefinedFeature to find the action.
                for om_id in _ref_ids(end_el.get("ownedMember")):
                    om_el = by_id.get(om_id)
                    if not om_el:
                        continue
                    redef_targets: list[str] = []
                    for r_id in _ref_ids(om_el.get("ownedRedefinition")):
                        r_el = by_id.get(r_id)
                        if r_el:
                            target_id = _ref_id(r_el.get("redefinedFeature")) or _ref_id(
                                r_el.get("subsettedFeature")
                            )
                            if target_id:
                                redef_targets.append(target_id)
                    if not redef_targets:
                        for rel_id in _ref_ids(om_el.get("ownedRelationship")):
                            rel_el = by_id.get(rel_id)
                            if rel_el and rel_el.get("@type") == "Redefinition":
                                target_id = _ref_id(rel_el.get("redefinedFeature")) or _ref_id(
                                    rel_el.get("subsettedFeature")
                                )
                                if target_id:
                                    redef_targets.append(target_id)

                    for target_id in redef_targets:
                        resolved_id = _ensure_node(
                            target_id,
                            side=side,
                            source_text=source_text,
                            fallback_loc=fallback_loc,
                        )
                        if resolved_id:
                            if owner_part_inst and not _nodes_by_id[resolved_id].get(
                                "owner_component_id"
                            ):
                                _nodes_by_id[resolved_id]["owner_component_id"] = owner_part_inst
                            return resolved_id

                # Fallback when the FlowUsage points directly to an action without splitting.
                return _ensure_node(
                    fallback_ref or part_ref,
                    side=side,
                    source_text=source_text,
                    fallback_loc=fallback_loc,
                )

            edges: list[dict[str, Any]] = []
            for m in member_els:
                m_type = m.get("@type")
                src_text = str(m.get("sysx:sourceText") or "")
                edge_loc = _extract_location(m, by_id, workspace_root, fallback_rel)

                if m_type == "SuccessionAsUsage":
                    src_ref = _ref_id(m.get("sourceFeature"))
                    if not src_ref:
                        src_list = _ref_ids(m.get("source"))
                        src_ref = src_list[0] if src_list else None
                    tgt_refs = _ref_ids(m.get("targetFeature")) or _ref_ids(m.get("target"))
                    from_id = _ensure_node(
                        src_ref,
                        side="source",
                        source_text=src_text,
                        fallback_loc=edge_loc,
                    )
                    for tgt_ref in tgt_refs:
                        to_id = _ensure_node(
                            tgt_ref,
                            side="target",
                            source_text=src_text,
                            fallback_loc=edge_loc,
                        )
                        if from_id and to_id:
                            edges.append(
                                {
                                    "id": f"edge_{len(edges)}",
                                    "from_node_id": from_id,
                                    "to_node_id": to_id,
                                    "edge_kind": "control",
                                    "guard": None,
                                    "item_label": None,
                                    "location": edge_loc,
                                }
                            )

                elif m_type == "TransitionUsage":
                    src_ref = _ref_id(m.get("source"))
                    tgt_ref = _ref_id(m.get("target"))
                    from_id = _ensure_node(
                        src_ref,
                        side="source",
                        source_text=src_text,
                        fallback_loc=edge_loc,
                    )
                    to_id = _ensure_node(
                        tgt_ref,
                        side="target",
                        source_text=src_text,
                        fallback_loc=edge_loc,
                    )
                    if from_id and to_id:
                        edges.append(
                            {
                                "id": f"edge_{len(edges)}",
                                "from_node_id": from_id,
                                "to_node_id": to_id,
                                "edge_kind": "control",
                                "guard": _extract_guard_label(m),
                                "item_label": None,
                                "location": edge_loc,
                            }
                        )

                elif m_type == "FlowUsage":
                    end_ids = _ref_ids(m.get("connectorEnd"))
                    src_ref = _ref_id(m.get("sourceFeature"))
                    if not src_ref:
                        src_list = _ref_ids(m.get("source"))
                        src_ref = src_list[0] if src_list else None
                    tgt_refs = _ref_ids(m.get("targetFeature")) or _ref_ids(m.get("target"))
                    item_label = _extract_payload_label(m)
                    from_id = _resolve_flow_end_node(
                        end_ids[0] if len(end_ids) >= 1 else None,
                        src_ref,
                        side="source",
                        source_text=src_text,
                        fallback_loc=edge_loc,
                    )
                    if len(end_ids) >= 2:
                        to_id = _resolve_flow_end_node(
                            end_ids[1],
                            tgt_refs[0] if tgt_refs else None,
                            side="target",
                            source_text=src_text,
                            fallback_loc=edge_loc,
                        )
                        if from_id and to_id:
                            edges.append(
                                {
                                    "id": f"edge_{len(edges)}",
                                    "from_node_id": from_id,
                                    "to_node_id": to_id,
                                    "edge_kind": "flow",
                                    "guard": None,
                                    "item_label": item_label,
                                    "location": edge_loc,
                                }
                            )
                    else:
                        for tgt_ref in tgt_refs:
                            to_id = _ensure_node(
                                tgt_ref,
                                side="target",
                                source_text=src_text,
                                fallback_loc=edge_loc,
                            )
                            if from_id and to_id:
                                edges.append(
                                    {
                                        "id": f"edge_{len(edges)}",
                                        "from_node_id": from_id,
                                        "to_node_id": to_id,
                                        "edge_kind": "flow",
                                        "guard": None,
                                        "item_label": item_label,
                                        "location": edge_loc,
                                    }
                                )

            activities.append(
                {
                    "id": ad_qname,
                    "qname": ad_qname,
                    "name": ad_name,
                    "description": description,
                    "review_status": review_status,
                    "inferred_source": inferred_source,
                    "owner_component_id": action_def_owner_component.get(ad_id),
                    "nodes": list(nodes_by_id.values()),
                    "edges": edges,
                    "mermaid": None,
                    "location": _extract_location(ad_el, by_id, workspace_root, fallback_rel),
                }
            )

        return activities
