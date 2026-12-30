"""Change impact and What-If simulation engine operating on Common IR v0.2.0."""

from __future__ import annotations

import json
import re
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from spurolabe.model.ir_builder import STATUS_PRIORITY, natural_id_key
from spurolabe.model.schema_validator import validate_ir

IMPACT_SCHEMA_VERSION = "impact-0.1"

ImpactMode = Literal["git", "whatif"]
ChangedFileStatus = Literal["model", "impl", "test", "decision", "attachment", "unmapped"]
TargetKind = Literal["component", "feature", "requirement", "use_case"]

_REQ_ID_RE = re.compile(r"^REQ-[A-Z][A-Z0-9]{1,7}-\d{4,}$")
_FUNC_ID_RE = re.compile(r"^FUNC-[A-Z][A-Z0-9]{1,7}-\d{4,}$")
_UC_ID_RE = re.compile(r"^UC-[A-Z][A-Z0-9]{1,7}-\d{4,}$")
_CONTROL_NODE_KINDS = frozenset({"decision", "merge", "fork", "join"})
_EXPLICIT_PREFIXES: dict[str, TargetKind] = {
    "requirement": "requirement",
    "feature": "feature",
    "component": "component",
    "use_case": "use_case",
    "usecase": "use_case",
    "uc": "use_case",
}


class ImpactAnalysisError(ValueError):
    """Raised for invalid IR files, unknown/ambiguous targets, or invalid simulated paths."""


@dataclass(frozen=True, slots=True)
class ImpactTarget:
    """A resolved What-If target pointing to a Component, Feature, or Requirement."""

    kind: TargetKind
    id: str
    label: str
    raw: str


@dataclass(slots=True)
class _ImpactSeed:
    """Internal seed structure consumed by the unified impact report builder."""

    mode: ImpactMode
    ir_source: Literal["live", "file"]
    changed_files: list[str] = field(default_factory=list)
    file_statuses: dict[str, ChangedFileStatus] = field(default_factory=dict)
    matched_model_files: list[str] = field(default_factory=list)
    unmapped_files: list[str] = field(default_factory=list)
    seed_component_ids: set[str] = field(default_factory=set)
    seed_func_ids: set[str] = field(default_factory=set)
    seed_req_ids: set[str] = field(default_factory=set)
    seed_uc_ids: set[str] = field(default_factory=set)
    seed_test_ids: set[str] = field(default_factory=set)
    seed_decision_ids: set[str] = field(default_factory=set)
    changed_func_ids: set[str] = field(default_factory=set)
    changed_req_ids: set[str] = field(default_factory=set)
    changed_test_ids: set[str] = field(default_factory=set)
    matched_files_by_func: dict[str, list[str]] = field(default_factory=dict)
    matched_files_by_req: dict[str, list[str]] = field(default_factory=dict)
    model_diff_seeds: dict[str, list[str]] = field(
        default_factory=lambda: {
            "added_req_ids": [],
            "modified_req_ids": [],
            "removed_req_ids": [],
            "added_func_ids": [],
            "removed_func_ids": [],
            "added_node_ids": [],
            "removed_node_ids": [],
        }
    )
    resolved_targets: list[ImpactTarget] = field(default_factory=list)
    simulated_files: list[str] = field(default_factory=list)


def load_ir_file(path: Path | str) -> dict[str, Any]:
    """Load and strictly validate a Common IR v0.2.0 JSON file."""
    ir_path = Path(path)
    if not ir_path.is_file():
        raise ImpactAnalysisError(f"IR file does not exist: '{ir_path}'.")

    try:
        raw_text = ir_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ImpactAnalysisError(f"Failed to read IR JSON '{ir_path}': {exc}") from exc

    if not isinstance(data, dict):
        raise ImpactAnalysisError(f"IR file '{ir_path}' must contain a JSON object.")

    errors = validate_ir(data)
    if errors:
        preview = "; ".join(errors[:5])
        suffix = f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""
        raise ImpactAnalysisError(
            f"IR file '{ir_path}' failed ir.schema.json validation: {preview}{suffix}"
        )

    return data


def _normalize_ir_path(file_path: str) -> str:
    """Normalize a repo-relative path stored inside Common IR to forward-slash form."""
    return file_path.replace("\\", "/").lstrip("/").removeprefix("./").lstrip("/")


def normalize_workspace_file(raw_path: str, workspace_root: Path | None = None) -> str:
    """Normalize a user-supplied file path and verify it stays inside workspace_root."""
    stripped = raw_path.strip()
    if not stripped:
        raise ImpactAnalysisError("Simulated --file path must not be empty.")

    slash_path = stripped.replace("\\", "/")
    if workspace_root is None:
        normalized = _normalize_ir_path(slash_path)
        if not normalized or normalized == ".":
            raise ImpactAnalysisError(f"Invalid --file path: '{raw_path}'.")
        return normalized

    ws_root = workspace_root.resolve()
    candidate_raw = Path(slash_path)
    candidate = candidate_raw.resolve() if candidate_raw.is_absolute() else (ws_root / slash_path)
    candidate = candidate.resolve()

    if not candidate.is_relative_to(ws_root):
        raise ImpactAnalysisError(
            f"Simulated --file path escapes workspace '{ws_root}': '{raw_path}'."
        )

    rel_posix = candidate.relative_to(ws_root).as_posix()
    if not rel_posix or rel_posix == ".":
        raise ImpactAnalysisError(f"Simulated --file path must reference a file: '{raw_path}'.")
    return rel_posix


def build_fallback_architecture(ir: dict[str, Any]) -> dict[str, Any]:
    """Return IR architecture or synthesize virtual Component nodes grouped by file.

    Matches `buildFallbackArchitecture` in `frontend/src/utils/irFormat.ts`.
    """
    architecture = ir.get("architecture", {})
    nodes = architecture.get("nodes", [])
    if nodes:
        return architecture

    groups: dict[str, dict[str, Any]] = {}
    for fn in ir.get("functions", []):
        impl_links = fn.get("impl_links", [])
        file_key = str(impl_links[0]["file"]) if impl_links else "Unassigned"
        node = groups.get(file_key)
        if node is None:
            label = file_key.split("/")[-1] or file_key
            node = {
                "id": f"virtual::{file_key}",
                "qname": file_key,
                "name": label,
                "description": None,
                "review_status": "confirmed",
                "inferred_source": None,
                "kind": "part",
                "def_qname": None,
                "func_id": None,
                "owned_func_ids": [],
                "parent_id": None,
                "children_ids": [],
                "ports": [],
                "allocated_req_ids": [],
                "status": "none",
                "location": fn.get("location"),
            }
            groups[file_key] = node

        node["owned_func_ids"].append(fn["func_id"])
        for req_id in fn.get("allocated_req_ids", []):
            if req_id not in node["allocated_req_ids"]:
                node["allocated_req_ids"].append(req_id)

    func_by_id = {fn["func_id"]: fn for fn in ir.get("functions", [])}
    for node in groups.values():
        worst = "none"
        for fid in node["owned_func_ids"]:
            status = str(func_by_id.get(fid, {}).get("overall_status", "none"))
            if STATUS_PRIORITY.get(status, 0) > STATUS_PRIORITY.get(worst, 0):
                worst = status
        node["status"] = worst

    return {
        "nodes": list(groups.values()),
        "connections": [],
        "mermaid": None,
    }


def _resolve_component_node(
    nodes: Sequence[dict[str, Any]], query: str, raw: str
) -> dict[str, Any]:
    """Resolve a Component node by id, qname, exact name, or case-insensitive name."""
    for node in nodes:
        if node["id"] == query:
            return node

    for node in nodes:
        if node["qname"] == query:
            return node

    exact_name_matches = [node for node in nodes if node["name"] == query]
    if len(exact_name_matches) == 1:
        return exact_name_matches[0]
    if len(exact_name_matches) > 1:
        candidates = ", ".join(sorted(n["id"] for n in exact_name_matches))
        raise ImpactAnalysisError(
            f"Ambiguous component target '{raw}': matches multiple nodes ({candidates})."
        )

    folded = query.casefold()
    ci_name_matches = [node for node in nodes if str(node["name"]).casefold() == folded]
    if len(ci_name_matches) == 1:
        return ci_name_matches[0]
    if len(ci_name_matches) > 1:
        candidates = ", ".join(sorted(n["id"] for n in ci_name_matches))
        raise ImpactAnalysisError(
            f"Ambiguous component target '{raw}': matches multiple nodes ({candidates})."
        )

    raise ImpactAnalysisError(
        f"Target '{raw}' was not found in requirements, functions, or components."
    )


def resolve_whatif_targets(ir: dict[str, Any], raw_targets: Sequence[str]) -> list[ImpactTarget]:
    """Resolve CLI --target strings into deduplicated typed ImpactTarget entries."""
    architecture = build_fallback_architecture(ir)
    nodes: list[dict[str, Any]] = list(architecture.get("nodes", []))
    req_by_id = {req["req_id"]: req for req in ir.get("requirements", [])}
    func_by_id = {fn["func_id"]: fn for fn in ir.get("functions", [])}
    use_cases: list[dict[str, Any]] = list(ir.get("use_cases", []))
    uc_by_id = {uc["uc_id"]: uc for uc in use_cases}

    resolved: list[ImpactTarget] = []
    seen_keys: set[tuple[TargetKind, str]] = set()

    for raw in raw_targets:
        cleaned = raw.strip()
        if not cleaned:
            raise ImpactAnalysisError("Target value must not be empty.")

        explicit_kind: TargetKind | None = None
        query = cleaned
        if ":" in cleaned:
            prefix, rest = cleaned.split(":", 1)
            mapped_kind = _EXPLICIT_PREFIXES.get(prefix.strip().lower())
            if mapped_kind is not None:
                explicit_kind = mapped_kind
                query = rest.strip()
                if not query:
                    raise ImpactAnalysisError(f"Target '{raw}' is missing an identifier after ':'.")

        if explicit_kind == "requirement" or (explicit_kind is None and _REQ_ID_RE.match(query)):
            req = req_by_id.get(query)
            if req is None:
                raise ImpactAnalysisError(f"Requirement target '{raw}' not found in IR.")
            target = ImpactTarget(
                kind="requirement",
                id=str(req["req_id"]),
                label=str(req["title"]),
                raw=cleaned,
            )
        elif explicit_kind == "feature" or (explicit_kind is None and _FUNC_ID_RE.match(query)):
            fn = func_by_id.get(query)
            if fn is None:
                raise ImpactAnalysisError(f"Feature target '{raw}' not found in IR.")
            target = ImpactTarget(
                kind="feature",
                id=str(fn["func_id"]),
                label=str(fn["title"]),
                raw=cleaned,
            )
        elif explicit_kind == "use_case" or (explicit_kind is None and _UC_ID_RE.match(query)):
            uc = uc_by_id.get(query)
            if uc is None:
                folded = query.casefold()
                matches = [
                    u
                    for u in use_cases
                    if u["qname"] == query
                    or u["title"] == query
                    or str(u["title"]).casefold() == folded
                ]
                if len(matches) == 1:
                    uc = matches[0]
                elif len(matches) > 1:
                    candidates = ", ".join(sorted(u["uc_id"] for u in matches))
                    raise ImpactAnalysisError(
                        f"Ambiguous use case target '{raw}': matches ({candidates})."
                    )
            if uc is None:
                raise ImpactAnalysisError(f"Use case target '{raw}' not found in IR.")
            target = ImpactTarget(
                kind="use_case",
                id=str(uc["uc_id"]),
                label=str(uc["title"]),
                raw=cleaned,
            )
        else:
            node = _resolve_component_node(nodes, query, cleaned)
            target = ImpactTarget(
                kind="component",
                id=str(node["id"]),
                label=str(node["name"]),
                raw=cleaned,
            )

        dedupe_key = (target.kind, target.id)
        if dedupe_key not in seen_keys:
            seen_keys.add(dedupe_key)
            resolved.append(target)

    return resolved


def _append_unique(mapping: dict[str, list[str]], key: str, value: str) -> None:
    """Append value to mapping[key] if not already present."""
    bucket = mapping.setdefault(key, [])
    if value not in bucket:
        bucket.append(value)


def _expand_requirement_leaves(
    req_id: str,
    req_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Expand a requirement or parent group down to its leaf requirements."""
    leaves: list[dict[str, Any]] = []
    stack = [req_id]
    visited: set[str] = set()

    while stack:
        curr_id = stack.pop()
        if curr_id in visited:
            continue
        visited.add(curr_id)

        req = req_by_id.get(curr_id)
        if req is None:
            continue

        children = req.get("children_req_ids", [])
        if req.get("is_leaf") or not children:
            leaves.append(req)
        else:
            for child_id in children:
                stack.append(child_id)

    return leaves


def _seed_from_files(ir: dict[str, Any], files: Sequence[str], seed: _ImpactSeed) -> None:
    """Match changed/simulated files against model, impl, test, ADR, and attachment links."""
    model_files = {
        _normalize_ir_path(str(p)) for p in ir.get("toolchain", {}).get("model_files", [])
    }

    funcs_by_file: dict[str, list[dict[str, Any]]] = {}
    func_by_id_all = {str(fn["func_id"]): fn for fn in ir.get("functions", [])}
    for fn in ir.get("functions", []):
        for link in fn.get("impl_links", []):
            norm = _normalize_ir_path(str(link["file"]))
            bucket = funcs_by_file.setdefault(norm, [])
            if not any(item["func_id"] == fn["func_id"] for item in bucket):
                bucket.append(fn)

    # Include transitively attributed helper files computed by code_attribution.
    attr = ir.get("code_attribution")
    if isinstance(attr, dict):
        file_func_map = attr.get("file_func_map")
        if isinstance(file_func_map, dict):
            for raw_file, func_ids in file_func_map.items():
                if not isinstance(func_ids, list):
                    continue
                norm = _normalize_ir_path(str(raw_file))
                bucket = funcs_by_file.setdefault(norm, [])
                for fid in func_ids:
                    fn = func_by_id_all.get(str(fid))
                    if fn is not None and not any(
                        item["func_id"] == fn["func_id"] for item in bucket
                    ):
                        bucket.append(fn)

    tests_by_file: dict[str, list[dict[str, Any]]] = {}
    for tc in ir.get("test_cases", []):
        norm = _normalize_ir_path(str(tc["file"]))
        tests_by_file.setdefault(norm, []).append(tc)

    decisions_by_file: dict[str, list[dict[str, Any]]] = {}
    for dec in ir.get("decisions", []):
        norm = _normalize_ir_path(str(dec["file"]))
        decisions_by_file.setdefault(norm, []).append(dec)

    req_ids_by_attachment_file: dict[str, list[str]] = {}
    for req in ir.get("requirements", []):
        for att in req.get("attachments") or []:
            norm = _normalize_ir_path(str(att["path"]))
            _append_unique(req_ids_by_attachment_file, norm, str(req["req_id"]))

    unique_files = list(dict.fromkeys(files))
    seed.changed_files = unique_files

    for changed in unique_files:
        matched = False

        is_model = changed in model_files
        if is_model:
            seed.matched_model_files.append(changed)
            matched = True

        matching_funcs = funcs_by_file.get(changed, [])
        is_impl = bool(matching_funcs)
        if is_impl:
            matched = True
            for fn in matching_funcs:
                fid = str(fn["func_id"])
                seed.seed_func_ids.add(fid)
                seed.changed_func_ids.add(fid)
                _append_unique(seed.matched_files_by_func, fid, changed)

        matching_tests = tests_by_file.get(changed, [])
        is_test = bool(matching_tests)
        if is_test:
            matched = True
            for tc in matching_tests:
                tid = str(tc["test_id"])
                seed.seed_test_ids.add(tid)
                seed.changed_test_ids.add(tid)
                for req_id in tc.get("req_ids", []):
                    seed.seed_req_ids.add(str(req_id))

        matching_decisions = decisions_by_file.get(changed, [])
        is_decision = bool(matching_decisions)
        if is_decision:
            matched = True
            for dec in matching_decisions:
                seed.seed_decision_ids.add(str(dec["adr_id"]))
                for rid in dec.get("linked_req_ids", []):
                    rid_s = str(rid)
                    seed.seed_req_ids.add(rid_s)
                    seed.changed_req_ids.add(rid_s)
                    _append_unique(seed.matched_files_by_req, rid_s, changed)
                for fid in dec.get("linked_func_ids", []):
                    fid_s = str(fid)
                    seed.seed_func_ids.add(fid_s)
                    seed.changed_func_ids.add(fid_s)
                    _append_unique(seed.matched_files_by_func, fid_s, changed)
                for ucid in dec.get("linked_uc_ids", []):
                    seed.seed_uc_ids.add(str(ucid))

        matching_attachments = req_ids_by_attachment_file.get(changed, [])
        is_attachment = bool(matching_attachments)
        if is_attachment:
            matched = True
            for rid in matching_attachments:
                seed.seed_req_ids.add(rid)
                seed.changed_req_ids.add(rid)
                _append_unique(seed.matched_files_by_req, rid, changed)

        # Priority matches frontend/src/utils/impactAnalysis.ts identically.
        if is_model:
            seed.file_statuses[changed] = "model"
        elif is_decision:
            seed.file_statuses[changed] = "decision"
        elif is_attachment:
            seed.file_statuses[changed] = "attachment"
        elif is_impl:
            seed.file_statuses[changed] = "impl"
        elif is_test:
            seed.file_statuses[changed] = "test"
        else:
            seed.file_statuses[changed] = "unmapped"

        if not matched:
            seed.unmapped_files.append(changed)


def _seed_from_model_diff(
    ir: dict[str, Any],
    architecture: dict[str, Any],
    seed: _ImpactSeed,
) -> None:
    """Fold semantic diff changes from ir['diff'] into Git-mode impact seeds."""
    diff = ir.get("diff")
    if not isinstance(diff, dict):
        return

    req_diff = diff.get("requirements", {})
    func_diff = diff.get("functions", {})
    arch_diff = diff.get("architecture", {})

    added_reqs = [str(r) for r in req_diff.get("added", [])]
    modified_reqs = [str(item["req_id"]) for item in req_diff.get("modified", [])]
    removed_reqs = [str(r) for r in req_diff.get("removed", [])]
    added_funcs = [str(f) for f in func_diff.get("added", [])]
    removed_funcs = [str(f) for f in func_diff.get("removed", [])]
    added_nodes = [str(n) for n in arch_diff.get("added_nodes", [])]
    removed_nodes = [str(n) for n in arch_diff.get("removed_nodes", [])]

    seed.model_diff_seeds = {
        "added_req_ids": sorted(added_reqs, key=natural_id_key),
        "modified_req_ids": sorted(modified_reqs, key=natural_id_key),
        "removed_req_ids": sorted(removed_reqs, key=natural_id_key),
        "added_func_ids": sorted(added_funcs, key=natural_id_key),
        "removed_func_ids": sorted(removed_funcs, key=natural_id_key),
        "added_node_ids": sorted(added_nodes),
        "removed_node_ids": sorted(removed_nodes),
    }

    part_by_id = {str(n["id"]): n for n in architecture.get("nodes", [])}
    func_by_id = {str(f["func_id"]): f for f in ir.get("functions", [])}
    req_by_id = {str(r["req_id"]): r for r in ir.get("requirements", [])}

    for rid in added_reqs + modified_reqs:
        if rid not in req_by_id:
            continue
        for leaf in _expand_requirement_leaves(rid, req_by_id):
            leaf_id = str(leaf["req_id"])
            seed.seed_req_ids.add(leaf_id)
            seed.changed_req_ids.add(leaf_id)
            for fid in leaf.get("allocated_functions", []):
                if fid in func_by_id:
                    seed.seed_func_ids.add(str(fid))

    for fid in added_funcs:
        if fid in func_by_id:
            seed.seed_func_ids.add(fid)
            seed.changed_func_ids.add(fid)

    for nid in added_nodes:
        part = part_by_id.get(nid)
        if part is None:
            continue
        seed.seed_component_ids.add(nid)
        for fid in part.get("owned_func_ids", []):
            if fid in func_by_id:
                seed.seed_func_ids.add(str(fid))
        for rid in part.get("allocated_req_ids", []):
            if rid in req_by_id:
                seed.seed_req_ids.add(str(rid))

    uc_diff = diff.get("use_cases", {})
    if isinstance(uc_diff, dict):
        for ucid in [str(u) for u in uc_diff.get("added", [])] + [
            str(item["uc_id"]) for item in uc_diff.get("modified", [])
        ]:
            seed.seed_uc_ids.add(ucid)


def _collect_ancestors(req: dict[str, Any], req_by_id: dict[str, dict[str, Any]]) -> list[str]:
    """Collect ancestor requirement IDs from immediate parent up to root."""
    ancestors: list[str] = []
    visited = {str(req["req_id"])}
    parent_id = req.get("parent_req_id")
    while parent_id and parent_id not in visited:
        visited.add(str(parent_id))
        parent = req_by_id.get(str(parent_id))
        if parent is None:
            break
        ancestors.append(str(parent["req_id"]))
        parent_id = parent.get("parent_req_id")
    return ancestors


def _traverse_activity_direction(
    activity: dict[str, Any],
    node_by_id: dict[str, dict[str, Any]],
    adjacency: dict[str, list[tuple[str, dict[str, Any]]]],
    start_node: dict[str, Any],
    via_func: dict[str, Any],
    direction: Literal["upstream", "downstream"],
    direct_func_ids: set[str],
    func_by_id: dict[str, dict[str, Any]],
    seen_indirect_funcs: set[tuple[str, str, str, str, str, str]],
    out_indirect_funcs: list[dict[str, Any]],
) -> None:
    """BFS an activity flow in one direction across control nodes, stopping at 1-hop FUNCs."""
    start_id = str(start_node["id"])
    queue: deque[tuple[str, Literal["control", "flow"], str | None, str | None]] = deque()
    for next_id, edge in adjacency.get(start_id, []):
        edge_kind: Literal["control", "flow"] = (
            "flow" if edge.get("edge_kind") == "flow" else "control"
        )
        queue.append((next_id, edge_kind, edge.get("item_label"), edge.get("guard")))

    visited = {start_id}
    activity_id = str(activity["id"])
    activity_name = str(activity["name"])
    via_func_id = str(via_func["func_id"])
    via_func_title = str(via_func["title"])

    while queue:
        curr_id, curr_kind, curr_item, curr_guard = queue.popleft()
        if curr_id in visited:
            continue
        visited.add(curr_id)

        next_node = node_by_id.get(curr_id)
        if next_node is None:
            continue

        next_func_id = next_node.get("func_id")
        if next_func_id:
            if next_func_id not in direct_func_ids:
                neighbor_func = func_by_id.get(str(next_func_id))
                if neighbor_func is not None:
                    dedupe_key = (
                        str(neighbor_func["func_id"]),
                        direction,
                        via_func_id,
                        activity_id,
                        str(curr_item or ""),
                        str(curr_guard or ""),
                    )
                    if dedupe_key not in seen_indirect_funcs:
                        seen_indirect_funcs.add(dedupe_key)
                        out_indirect_funcs.append(
                            {
                                "func_id": str(neighbor_func["func_id"]),
                                "title": str(neighbor_func["title"]),
                                "status": str(neighbor_func["overall_status"]),
                                "direction": direction,
                                "via_func_id": via_func_id,
                                "via_func_title": via_func_title,
                                "activity_id": activity_id,
                                "activity_name": activity_name,
                                "edge_kind": curr_kind,
                                "item_label": curr_item,
                                "guard": curr_guard,
                            }
                        )
            # Stop at the first FUNC node to enforce strict 1-hop propagation.
            continue

        if next_node.get("node_kind") in _CONTROL_NODE_KINDS:
            for neighbor_id, step_edge in adjacency.get(curr_id, []):
                if neighbor_id in visited:
                    continue
                next_kind: Literal["control", "flow"] = (
                    "flow"
                    if curr_kind == "flow" or step_edge.get("edge_kind") == "flow"
                    else "control"
                )
                next_item = curr_item if curr_item is not None else step_edge.get("item_label")
                next_guard = curr_guard if curr_guard is not None else step_edge.get("guard")
                queue.append((neighbor_id, next_kind, next_item, next_guard))


def _build_function_summary(
    fn: dict[str, Any],
    *,
    direct_req_ids: set[str],
    changed_func_ids: set[str],
    matched_files_by_func: dict[str, list[str]],
) -> dict[str, Any]:
    """Serialize a directly impacted function without code snippet bodies."""
    fid = str(fn["func_id"])
    impl_locations = [
        {
            "file": str(link["file"]),
            "line": int(link["line"]),
            "symbol": link.get("symbol"),
        }
        for link in fn.get("impl_links", [])
    ]
    req_ids = sorted(
        (str(rid) for rid in fn.get("allocated_req_ids", []) if str(rid) in direct_req_ids),
        key=natural_id_key,
    )
    return {
        "func_id": fid,
        "title": str(fn["title"]),
        "status": str(fn["overall_status"]),
        "changed": fid in changed_func_ids,
        "matched_files": list(matched_files_by_func.get(fid, [])),
        "impl_locations": impl_locations,
        "requirement_ids": req_ids,
    }


def _build_impact_report(
    ir: dict[str, Any],
    architecture: dict[str, Any],
    seed: _ImpactSeed,
) -> dict[str, Any]:
    """Assemble a schema-stable impact-0.1 payload from resolved seeds."""
    part_by_id = {str(n["id"]): n for n in architecture.get("nodes", [])}
    func_by_id = {str(f["func_id"]): f for f in ir.get("functions", [])}
    req_by_id = {str(r["req_id"]): r for r in ir.get("requirements", [])}
    test_by_id = {str(tc["test_id"]): tc for tc in ir.get("test_cases", [])}

    direct_component_ids = set(seed.seed_component_ids)
    direct_func_ids = set(seed.seed_func_ids)
    direct_req_ids = set(seed.seed_req_ids)
    all_test_ids = set(seed.seed_test_ids)

    # Connect impacted functions to their owning components and allocated requirements.
    for fid in direct_func_ids:
        fn = func_by_id.get(fid)
        if fn is None:
            continue
        owner_id = fn.get("owner_component_id")
        if owner_id and str(owner_id) in part_by_id:
            direct_component_ids.add(str(owner_id))
        for rid in fn.get("allocated_req_ids", []):
            rid_s = str(rid)
            if rid_s in req_by_id:
                direct_req_ids.add(rid_s)

    # Collect all test cases linked to impacted requirements.
    for rid in direct_req_ids:
        req = req_by_id.get(rid)
        if req is None:
            continue
        for tid in req.get("test_case_ids", []):
            tid_s = str(tid)
            if tid_s in test_by_id:
                all_test_ids.add(tid_s)

    func_entries_by_component: dict[str, list[dict[str, Any]]] = {}
    unassigned_functions: list[dict[str, Any]] = []
    covered_req_ids: set[str] = set()

    for fid in sorted(direct_func_ids, key=natural_id_key):
        fn = func_by_id.get(fid)
        if fn is None:
            continue
        entry = _build_function_summary(
            fn,
            direct_req_ids=direct_req_ids,
            changed_func_ids=seed.changed_func_ids,
            matched_files_by_func=seed.matched_files_by_func,
        )
        covered_req_ids.update(entry["requirement_ids"])

        owner_id = fn.get("owner_component_id")
        if owner_id and str(owner_id) in direct_component_ids:
            func_entries_by_component.setdefault(str(owner_id), []).append(entry)
        else:
            unassigned_functions.append(entry)

    sorted_component_ids = sorted(
        direct_component_ids,
        key=lambda cid: (
            str(part_by_id[cid]["name"]).casefold() if cid in part_by_id else cid.casefold(),
            str(part_by_id[cid]["name"]) if cid in part_by_id else cid,
            cid,
        ),
    )

    component_entries: list[dict[str, Any]] = []
    for cid in sorted_component_ids:
        comp = part_by_id.get(cid)
        if comp is None:
            continue
        direct_satisfied_ids: list[str] = []
        for rid in comp.get("allocated_req_ids", []):
            rid_s = str(rid)
            if rid_s in direct_req_ids and rid_s not in covered_req_ids and rid_s in req_by_id:
                covered_req_ids.add(rid_s)
                direct_satisfied_ids.append(rid_s)
        direct_satisfied_ids.sort(key=natural_id_key)

        component_entries.append(
            {
                "id": cid,
                "name": str(comp["name"]),
                "status": str(comp["status"]),
                "functions": func_entries_by_component.get(cid, []),
                "direct_satisfied_requirement_ids": direct_satisfied_ids,
            }
        )

    requirement_entries: list[dict[str, Any]] = []
    for rid in sorted(direct_req_ids, key=natural_id_key):
        req = req_by_id.get(rid)
        if req is None:
            continue
        requirement_entries.append(
            {
                "req_id": rid,
                "title": str(req["title"]),
                "status": str(req["overall_status"]),
                "is_leaf": bool(req["is_leaf"]),
                "changed": rid in seed.changed_req_ids,
                "ancestor_ids": _collect_ancestors(req, req_by_id),
                "allocated_functions": sorted(
                    (str(f) for f in req.get("allocated_functions", [])),
                    key=natural_id_key,
                ),
                "test_case_ids": sorted(str(t) for t in req.get("test_case_ids", [])),
                "matched_files": list(seed.matched_files_by_req.get(rid, [])),
                "orphan": rid not in covered_req_ids,
            }
        )

    # 1-hop architecture neighbor traversal.
    indirect_components: list[dict[str, Any]] = []
    seen_indirect_comps: set[tuple[str, str, str]] = set()
    for conn in architecture.get("connections", []):
        from_id = str(conn["from_node_id"])
        to_id = str(conn["to_node_id"])
        from_direct = from_id in direct_component_ids
        to_direct = to_id in direct_component_ids

        if from_direct and not to_direct:
            neighbor = part_by_id.get(to_id)
            via = part_by_id.get(from_id)
            dedupe = (to_id, "downstream", from_id)
            if neighbor is not None and via is not None and dedupe not in seen_indirect_comps:
                seen_indirect_comps.add(dedupe)
                indirect_components.append(
                    {
                        "id": str(neighbor["id"]),
                        "name": str(neighbor["name"]),
                        "status": str(neighbor["status"]),
                        "direction": "downstream",
                        "via_component_id": str(via["id"]),
                        "via_component_name": str(via["name"]),
                        "connection_label": conn.get("label"),
                    }
                )
        elif to_direct and not from_direct:
            neighbor = part_by_id.get(from_id)
            via = part_by_id.get(to_id)
            dedupe = (from_id, "upstream", to_id)
            if neighbor is not None and via is not None and dedupe not in seen_indirect_comps:
                seen_indirect_comps.add(dedupe)
                indirect_components.append(
                    {
                        "id": str(neighbor["id"]),
                        "name": str(neighbor["name"]),
                        "status": str(neighbor["status"]),
                        "direction": "upstream",
                        "via_component_id": str(via["id"]),
                        "via_component_name": str(via["name"]),
                        "connection_label": conn.get("label"),
                    }
                )

    indirect_components.sort(
        key=lambda item: (
            str(item["direction"]),
            str(item["name"]).casefold(),
            str(item["id"]),
            str(item["via_component_id"]),
        )
    )

    affected_behaviors = [
        {
            "id": str(beh["id"]),
            "qname": str(beh["qname"]),
            "owner_component_id": beh.get("owner_component_id"),
        }
        for beh in ir.get("behaviors", [])
        if beh.get("owner_component_id") is not None
        and str(beh["owner_component_id"]) in direct_component_ids
    ]

    # 1-hop Activity Flow neighbor traversal across control nodes.
    affected_activities: list[dict[str, str]] = []
    indirect_functions: list[dict[str, Any]] = []
    seen_indirect_funcs: set[tuple[str, str, str, str, str, str]] = set()

    for activity in ir.get("activities", []):
        matching_start_nodes = [
            node
            for node in activity.get("nodes", [])
            if node.get("func_id") is not None and str(node["func_id"]) in direct_func_ids
        ]
        if not matching_start_nodes:
            continue

        affected_activities.append(
            {
                "id": str(activity["id"]),
                "name": str(activity["name"]),
            }
        )

        node_by_id = {str(n["id"]): n for n in activity.get("nodes", [])}
        outgoing: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        incoming: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for edge in activity.get("edges", []):
            src_id = str(edge["from_node_id"])
            dst_id = str(edge["to_node_id"])
            outgoing.setdefault(src_id, []).append((dst_id, edge))
            incoming.setdefault(dst_id, []).append((src_id, edge))

        for start_node in matching_start_nodes:
            via_func = func_by_id.get(str(start_node["func_id"]))
            if via_func is None:
                continue
            _traverse_activity_direction(
                activity,
                node_by_id,
                outgoing,
                start_node,
                via_func,
                "downstream",
                direct_func_ids,
                func_by_id,
                seen_indirect_funcs,
                indirect_functions,
            )
            _traverse_activity_direction(
                activity,
                node_by_id,
                incoming,
                start_node,
                via_func,
                "upstream",
                direct_func_ids,
                func_by_id,
                seen_indirect_funcs,
                indirect_functions,
            )

    indirect_functions.sort(
        key=lambda item: (
            str(item["direction"]),
            natural_id_key(str(item["func_id"])),
            str(item["activity_name"]),
        )
    )

    affected_decisions = [
        {
            "adr_id": str(dec["adr_id"]),
            "title": str(dec["title"]),
            "status": str(dec["status"]),
            "file": str(dec["file"]),
            "linked_req_ids": sorted(
                (str(r) for r in dec.get("linked_req_ids", [])),
                key=natural_id_key,
            ),
            "linked_func_ids": sorted(
                (str(f) for f in dec.get("linked_func_ids", [])),
                key=natural_id_key,
            ),
            "linked_uc_ids": sorted(
                (str(u) for u in dec.get("linked_uc_ids", [])),
                key=natural_id_key,
            ),
        }
        for dec in ir.get("decisions", [])
        if str(dec["adr_id"]) in seed.seed_decision_ids
        or (
            dec.get("status") == "accepted"
            and (
                any(str(rid) in direct_req_ids for rid in dec.get("linked_req_ids", []))
                or any(str(fid) in direct_func_ids for fid in dec.get("linked_func_ids", []))
                or any(str(ucid) in seed.seed_uc_ids for ucid in dec.get("linked_uc_ids", []))
            )
        )
    ]
    affected_decisions.sort(key=lambda item: natural_id_key(str(item["adr_id"])))

    # Reverse-lookup affected UseCases and Actors (including parent reqs and transitive includes).
    all_use_cases = list(ir.get("use_cases", []))
    all_actors_by_id = {str(a["id"]): a for a in ir.get("actors", [])}
    direct_req_and_ancestors = set(direct_req_ids)
    for rid in direct_req_ids:
        req_obj = req_by_id.get(rid)
        if req_obj is not None:
            direct_req_and_ancestors.update(_collect_ancestors(req_obj, req_by_id))
    affected_activity_ids = {str(act["id"]) for act in affected_activities}

    affected_uc_ids: set[str] = set(seed.seed_uc_ids)
    for uc in all_use_cases:
        uc_id = str(uc["uc_id"])
        if any(
            str(rid) in direct_req_and_ancestors for rid in uc.get("allocated_req_ids", [])
        ) or any(str(aid) in affected_activity_ids for aid in uc.get("activity_ids", [])):
            affected_uc_ids.add(uc_id)

    # Propagate upstream to any UseCase that includes an affected UseCase.
    changed_uc_set = True
    while changed_uc_set:
        changed_uc_set = False
        for uc in all_use_cases:
            uc_id = str(uc["uc_id"])
            if uc_id in affected_uc_ids:
                continue
            if any(str(inc_id) in affected_uc_ids for inc_id in uc.get("included_uc_ids", [])):
                affected_uc_ids.add(uc_id)
                changed_uc_set = True

    affected_use_cases = [
        {
            "uc_id": str(uc["uc_id"]),
            "title": str(uc["title"]),
            "status": str(uc["overall_status"]),
            "actor_ids": sorted(str(a) for a in uc.get("actor_ids", [])),
            "allocated_req_ids": sorted(
                (str(r) for r in uc.get("allocated_req_ids", [])), key=natural_id_key
            ),
        }
        for uc in all_use_cases
        if str(uc["uc_id"]) in affected_uc_ids
    ]
    affected_use_cases.sort(key=lambda item: natural_id_key(str(item["uc_id"])))

    affected_actor_ids: set[str] = set()
    for uc in affected_use_cases:
        affected_actor_ids.update(uc["actor_ids"])
    affected_actors = [
        {
            "id": str(all_actors_by_id[aid]["id"]),
            "name": str(all_actors_by_id[aid]["name"]),
        }
        for aid in sorted(affected_actor_ids)
        if aid in all_actors_by_id
    ]
    affected_actors.sort(key=lambda item: (str(item["name"]).casefold(), str(item["id"])))

    affected_test_cases = [
        {
            "test_id": str(tc["test_id"]),
            "file": str(tc["file"]),
            "line": int(tc["line"]),
            "symbol": str(tc["symbol"]),
            "req_ids": sorted((str(r) for r in tc.get("req_ids", [])), key=natural_id_key),
            "execution_status": str(tc["execution_status"]),
            "changed": str(tc["test_id"]) in seed.changed_test_ids,
        }
        for tid in all_test_ids
        if (tc := test_by_id.get(tid)) is not None
    ]
    affected_test_cases.sort(
        key=lambda item: (str(item["file"]), int(item["line"]), str(item["test_id"]))
    )

    affected_test_files = sorted({str(tc["file"]) for tc in affected_test_cases})
    provenance = ir.get("provenance", {})

    unique_indirect_comp_ids = {str(item["id"]) for item in indirect_components}
    unique_indirect_func_ids = {str(item["func_id"]) for item in indirect_functions}

    return {
        "schema_version": IMPACT_SCHEMA_VERSION,
        "mode": seed.mode,
        "workspace_root": str(ir.get("workspace_root", "")),
        "source": {
            "ir_source": seed.ir_source,
            "git_commit": provenance.get("git_commit"),
            "git_dirty": provenance.get("git_dirty"),
            "git_base_ref": provenance.get("git_base_ref"),
            "baseline_used": ir.get("diff") is not None,
            "targets": [
                {"kind": t.kind, "id": t.id, "label": t.label} for t in seed.resolved_targets
            ],
            "simulated_files": list(seed.simulated_files),
        },
        "counts": {
            "changed_files": len(seed.changed_files),
            "unmapped_files": len(seed.unmapped_files),
            "components": len(component_entries),
            "functions": len(direct_func_ids),
            "requirements": len(direct_req_ids),
            "test_cases": len(affected_test_cases),
            "test_files": len(affected_test_files),
            "indirect_components": len(unique_indirect_comp_ids),
            "indirect_functions": len(unique_indirect_func_ids),
            "behaviors": len(affected_behaviors),
            "activities": len(affected_activities),
            "use_cases": len(affected_use_cases),
            "actors": len(affected_actors),
            "decisions": len(affected_decisions),
        },
        "changed_files": [
            {"path": path, "status": seed.file_statuses[path]} for path in seed.changed_files
        ],
        "unmapped_files": list(seed.unmapped_files),
        "model_diff_seeds": seed.model_diff_seeds,
        "direct_impact": {
            "components": component_entries,
            "unassigned_functions": unassigned_functions,
            "requirements": requirement_entries,
        },
        "indirect_impact": {
            "components": indirect_components,
            "functions": indirect_functions,
        },
        "affected_behaviors": affected_behaviors,
        "affected_activities": affected_activities,
        "affected_use_cases": affected_use_cases,
        "affected_actors": affected_actors,
        "affected_decisions": affected_decisions,
        "affected_test_files": affected_test_files,
        "affected_test_cases": affected_test_cases,
    }


# @func FUNC-MOD-0010
def analyze_git_impact(
    ir: dict[str, Any],
    *,
    ir_source: Literal["live", "file"] = "live",
) -> dict[str, Any]:
    """Analyze change impact starting from provenance.git_changed_files and optional ir['diff']."""
    architecture = build_fallback_architecture(ir)
    seed = _ImpactSeed(mode="git", ir_source=ir_source)

    raw_changed = ir.get("provenance", {}).get("git_changed_files", [])
    normalized_files = [_normalize_ir_path(str(p)) for p in raw_changed]
    _seed_from_files(ir, normalized_files, seed)
    _seed_from_model_diff(ir, architecture, seed)

    return _build_impact_report(ir, architecture, seed)


# @func FUNC-MOD-0010
def analyze_whatif_impact(
    ir: dict[str, Any],
    *,
    targets: Sequence[str] = (),
    simulated_files: Sequence[str] = (),
    workspace_root: Path | None = None,
    ir_source: Literal["live", "file"] = "live",
) -> dict[str, Any]:
    """Simulate change impact from explicit targets and/or hypothetical changed files."""
    if not targets and not simulated_files:
        raise ImpactAnalysisError("What-If mode requires at least one --target or --file.")

    architecture = build_fallback_architecture(ir)
    part_by_id = {str(n["id"]): n for n in architecture.get("nodes", [])}
    func_by_id = {str(f["func_id"]): f for f in ir.get("functions", [])}
    req_by_id = {str(r["req_id"]): r for r in ir.get("requirements", [])}

    resolved_targets = resolve_whatif_targets(ir, targets) if targets else []
    normalized_sim_files = (
        [normalize_workspace_file(p, workspace_root) for p in simulated_files]
        if simulated_files
        else []
    )

    seed = _ImpactSeed(
        mode="whatif",
        ir_source=ir_source,
        resolved_targets=resolved_targets,
        simulated_files=list(dict.fromkeys(normalized_sim_files)),
    )

    if seed.simulated_files:
        _seed_from_files(ir, seed.simulated_files, seed)

    for target in resolved_targets:
        if target.kind == "component":
            part = part_by_id.get(target.id)
            if part is None:
                continue
            seed.seed_component_ids.add(target.id)
            for fid in part.get("owned_func_ids", []):
                if fid in func_by_id:
                    seed.seed_func_ids.add(str(fid))
            for rid in part.get("allocated_req_ids", []):
                if rid in req_by_id:
                    seed.seed_req_ids.add(str(rid))
        elif target.kind == "feature":
            if target.id in func_by_id:
                seed.seed_func_ids.add(target.id)
        elif target.kind == "requirement":
            for leaf in _expand_requirement_leaves(target.id, req_by_id):
                leaf_id = str(leaf["req_id"])
                seed.seed_req_ids.add(leaf_id)
                for fid in leaf.get("allocated_functions", []):
                    if fid in func_by_id:
                        seed.seed_func_ids.add(str(fid))
                for tid in leaf.get("test_case_ids", []):
                    seed.seed_test_ids.add(str(tid))
        elif target.kind == "use_case":
            uc_by_id = {str(u["uc_id"]): u for u in ir.get("use_cases", [])}
            activity_by_id = {str(a["id"]): a for a in ir.get("activities", [])}
            stack = [target.id]
            visited_uc: set[str] = set()
            while stack:
                curr_uc_id = stack.pop()
                if curr_uc_id in visited_uc or curr_uc_id not in uc_by_id:
                    continue
                visited_uc.add(curr_uc_id)
                seed.seed_uc_ids.add(curr_uc_id)
                uc = uc_by_id[curr_uc_id]
                for rid in uc.get("allocated_req_ids", []):
                    for leaf in _expand_requirement_leaves(str(rid), req_by_id):
                        leaf_id = str(leaf["req_id"])
                        seed.seed_req_ids.add(leaf_id)
                        for fid in leaf.get("allocated_functions", []):
                            if fid in func_by_id:
                                seed.seed_func_ids.add(str(fid))
                        for tid in leaf.get("test_case_ids", []):
                            seed.seed_test_ids.add(str(tid))
                for act_id in uc.get("activity_ids", []):
                    act = activity_by_id.get(str(act_id))
                    if act is not None:
                        for node in act.get("nodes", []):
                            nfid = node.get("func_id")
                            if nfid and nfid in func_by_id:
                                seed.seed_func_ids.add(str(nfid))
                for adr_id in uc.get("decision_ids", []):
                    seed.seed_decision_ids.add(str(adr_id))
                for inc_id in uc.get("included_uc_ids", []):
                    stack.append(str(inc_id))

    return _build_impact_report(ir, architecture, seed)


def _format_function_lines(
    fn: dict[str, Any],
    req_by_id: dict[str, dict[str, Any]],
    *,
    indent: str,
) -> list[str]:
    """Render concise summary lines for a directly impacted function."""
    changed_note = ""
    if fn["changed"] and fn["matched_files"]:
        changed_note = f" (changed: {', '.join(fn['matched_files'])})"
    elif fn["changed"]:
        changed_note = " (changed)"

    lines = [f"{indent}- {fn['func_id']} {fn['title']} [{fn['status']}]{changed_note}"]
    if fn["impl_locations"]:
        locs = ", ".join(
            f"{loc['file']}:{loc['line']} ({loc['symbol']})"
            if loc.get("symbol")
            else f"{loc['file']}:{loc['line']}"
            for loc in fn["impl_locations"]
        )
        lines.append(f"{indent}  impl: {locs}")
    if fn["requirement_ids"]:
        reqs = ", ".join(
            f"{rid} [{req_by_id[rid]['status']}]" if rid in req_by_id else rid
            for rid in fn["requirement_ids"]
        )
        lines.append(f"{indent}  reqs: {reqs}")
    return lines


def format_impact_tests_only(report: dict[str, Any]) -> str:
    """Format affected test files as one path per line for piping to test runners."""
    files: list[str] = report.get("affected_test_files", [])
    if not files:
        return ""
    return "\n".join(files) + "\n"


def format_impact_summary(report: dict[str, Any]) -> str:
    """Format an impact-0.1 payload as a concise terminal summary."""
    source = report["source"]
    counts = report["counts"]
    mode = str(report["mode"])

    header_parts = [f"mode={mode}"]
    if mode == "git" and source.get("git_base_ref"):
        header_parts.append(f"base={source['git_base_ref']}")
    if source.get("baseline_used"):
        header_parts.append("baseline=yes")
    if source.get("targets"):
        target_str = ",".join(str(t["id"]) for t in source["targets"])
        header_parts.append(f"targets={target_str}")
    if source.get("simulated_files"):
        header_parts.append(f"files={len(source['simulated_files'])}")
    header_parts.append(f"source={source['ir_source']}")

    lines = [
        f"Impact Analysis ({', '.join(header_parts)})",
        (
            f"Summary: components={counts['components']}, functions={counts['functions']}, "
            f"requirements={counts['requirements']}, tests={counts['test_cases']} "
            f"({counts['test_files']} file(s)) | "
            f"indirect: components={counts['indirect_components']}, "
            f"functions={counts['indirect_functions']} | "
            f"decisions={counts['decisions']} | unmapped={counts['unmapped_files']}"
        ),
    ]

    model_diff_seeds = report.get("model_diff_seeds", {})
    has_diff_seeds = any(bool(vals) for vals in model_diff_seeds.values())

    if mode == "git" and not report["changed_files"] and not has_diff_seeds:
        lines.append("")
        lines.append(
            "No changed files detected. Try --git-base <ref> for committed changes, "
            "or --target <ID> / --file <path> for What-If simulation."
        )
        return "\n".join(lines)

    if report["changed_files"]:
        section_title = "Simulated Files" if mode == "whatif" else "Changed Files"
        lines.append("")
        lines.append(f"{section_title} ({len(report['changed_files'])}):")
        for entry in report["changed_files"]:
            tag = f"[{entry['status']}]"
            lines.append(f"  {tag:<12} {entry['path']}")

    if has_diff_seeds:
        lines.append("")
        lines.append("Model Diff Seeds:")
        for key, label in (
            ("added_req_ids", "Added requirements"),
            ("modified_req_ids", "Modified requirements"),
            ("removed_req_ids", "Removed requirements"),
            ("added_func_ids", "Added functions"),
            ("removed_func_ids", "Removed functions"),
            ("added_node_ids", "Added components"),
            ("removed_node_ids", "Removed components"),
        ):
            items = model_diff_seeds.get(key, [])
            if items:
                lines.append(f"  {label}: {', '.join(items)}")

    direct = report["direct_impact"]
    req_by_id = {str(r["req_id"]): r for r in direct["requirements"]}
    orphan_reqs = [r for r in direct["requirements"] if r.get("orphan")]

    if direct["components"] or direct["unassigned_functions"] or orphan_reqs:
        lines.append("")
        lines.append("Direct Impact:")
        for comp in direct["components"]:
            lines.append(f"  Component: {comp['name']} [{comp['status']}]")
            for fn in comp["functions"]:
                lines.extend(_format_function_lines(fn, req_by_id, indent="    "))
            if comp["direct_satisfied_requirement_ids"]:
                sat_list = ", ".join(
                    f"{rid} [{req_by_id[rid]['status']}]" if rid in req_by_id else rid
                    for rid in comp["direct_satisfied_requirement_ids"]
                )
                lines.append(f"    satisfied reqs: {sat_list}")
        if direct["unassigned_functions"]:
            lines.append("  Unassigned Functions:")
            for fn in direct["unassigned_functions"]:
                lines.extend(_format_function_lines(fn, req_by_id, indent="    "))
        if orphan_reqs:
            lines.append("  Other Impacted Requirements:")
            for req in orphan_reqs:
                note = (
                    f" (changed: {', '.join(req['matched_files'])})" if req["matched_files"] else ""
                )
                lines.append(f"    - {req['req_id']} {req['title']} [{req['status']}]{note}")

    indirect = report["indirect_impact"]
    if indirect["components"] or indirect["functions"]:
        lines.append("")
        lines.append("Indirect Impact (1-hop):")
        if indirect["components"]:
            lines.append("  Components:")
            for item in indirect["components"]:
                conn = f" [{item['connection_label']}]" if item.get("connection_label") else ""
                lines.append(
                    f"    - [{item['direction']}] {item['name']} [{item['status']}] "
                    f"(via {item['via_component_name']}{conn})"
                )
        if indirect["functions"]:
            lines.append("  Functions (Activity Flows):")
            for item in indirect["functions"]:
                details: list[str] = [f"via {item['via_func_id']} in {item['activity_name']}"]
                if item.get("edge_kind") == "flow" and item.get("item_label"):
                    details.append(f"flow: {item['item_label']}")
                elif item.get("item_label"):
                    details.append(f"item: {item['item_label']}")
                if item.get("guard"):
                    details.append(f"guard: {item['guard']}")
                lines.append(
                    f"    - [{item['direction']}] {item['func_id']} {item['title']} "
                    f"[{item['status']}] ({', '.join(details)})"
                )

    if report["affected_behaviors"]:
        lines.append("")
        lines.append(f"Affected Behaviors ({len(report['affected_behaviors'])}):")
        for beh in report["affected_behaviors"]:
            lines.append(f"  - {beh['qname']}")

    if report.get("affected_use_cases"):
        lines.append("")
        lines.append(f"Affected Use Cases ({len(report['affected_use_cases'])}):")
        for uc in report["affected_use_cases"]:
            lines.append(f"  - {uc['uc_id']} {uc['title']} [{uc['status']}]")

    if report["affected_decisions"]:
        lines.append("")
        lines.append(f"Affected Decisions (ADRs) ({len(report['affected_decisions'])}):")
        for dec in report["affected_decisions"]:
            lines.append(f"  - {dec['adr_id']} [{dec['status']}] {dec['title']} ({dec['file']})")

    if report["affected_test_files"]:
        counts_by_file: dict[str, int] = {}
        for tc in report["affected_test_cases"]:
            file_path = str(tc["file"])
            counts_by_file[file_path] = counts_by_file.get(file_path, 0) + 1
        lines.append("")
        lines.append(f"Affected Test Files to Re-run ({len(report['affected_test_files'])}):")
        for file_path in report["affected_test_files"]:
            n_tests = counts_by_file.get(file_path, 0)
            suffix = "test" if n_tests == 1 else "tests"
            lines.append(f"  - {file_path} ({n_tests} {suffix})")

    if report["unmapped_files"]:
        lines.append("")
        lines.append(f"Unmapped Changed Files ({len(report['unmapped_files'])}):")
        for path in report["unmapped_files"]:
            lines.append(f"  - {path} (no @func/@req/model/ADR/attachment link)")

    return "\n".join(lines)
