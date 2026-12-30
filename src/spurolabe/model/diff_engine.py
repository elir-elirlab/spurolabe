"""Semantic diff engine comparing a baseline Common IR v0.2.0 against current IR."""

from __future__ import annotations

import copy
import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from spurolabe.model.ir_builder import natural_id_key
from spurolabe.model.schema_validator import validate_ir

# Rank statuses from worst (0) to best (3) so V&V changes classify as regressions or improvements.
STATUS_QUALITY_RANK: dict[str, int] = {
    "fail": 0,
    "unlinked": 1,
    "warn": 2,
    "pass": 3,
}

# Only compare semantically meaningful requirement fields so line-number shifts are ignored.
SEMANTIC_REQ_FIELDS: tuple[str, ...] = (
    "parent_req_id",
    "is_leaf",
    "title",
    "description",
    "review_status",
    "inferred_source",
    "constraints",
    "allocated_functions",
    "test_case_ids",
    "model_check_status",
    "warning_reasons",
    "overall_status",
)

# List fields whose element ordering should not produce noisy diffs on its own.
_SORTED_LIST_FIELDS: frozenset[str] = frozenset(
    (
        "constraints",
        "allocated_functions",
        "test_case_ids",
        "warning_reasons",
        "actor_ids",
        "included_uc_ids",
        "activity_ids",
        "allocated_req_ids",
    )
)

SEMANTIC_UC_FIELDS: tuple[str, ...] = (
    "title",
    "description",
    "objective",
    "review_status",
    "inferred_source",
    "subject_id",
    "actor_ids",
    "included_uc_ids",
    "activity_ids",
    "allocated_req_ids",
    "overall_status",
)


class BaselineLoadError(ValueError):
    """Raised when a --baseline IR JSON file cannot be loaded or fails schema validation."""


def load_baseline_ir(path: Path | str) -> dict[str, Any]:
    """Load and validate a baseline Common IR v0.2.0 JSON file."""
    baseline_path = Path(path)
    if not baseline_path.is_file():
        raise BaselineLoadError(f"Baseline IR file does not exist: '{baseline_path}'.")

    try:
        raw_text = baseline_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BaselineLoadError(
            f"Failed to read baseline IR JSON '{baseline_path}': {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise BaselineLoadError(
            f"Baseline IR '{baseline_path}' must contain a JSON object at the top level."
        )

    errors = validate_ir(data)
    if errors:
        # Keep error output concise while still naming the first few schema failures.
        preview = "; ".join(errors[:5])
        suffix = f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""
        raise BaselineLoadError(
            f"Baseline IR '{baseline_path}' failed ir.schema.json validation: {preview}{suffix}"
        )

    return data


def format_connection_semantic_key(conn: dict[str, Any]) -> str:
    """Build a human-readable, index-independent key for an architecture connection."""
    src = str(conn.get("from_port_id") or conn.get("from_node_id") or "")
    tgt = str(conn.get("to_port_id") or conn.get("to_node_id") or "")
    base = f"{src} -> {tgt}"
    label = conn.get("label")
    if isinstance(label, str) and label.strip():
        return f"{base} [{label.strip()}]"
    return base


def format_transition_semantic_key(machine_id: str, tr: dict[str, Any]) -> str:
    """Build a human-readable, index-independent key for a behavior transition."""
    src = str(tr.get("from_state_id") or "")
    tgt = str(tr.get("to_state_id") or "")
    key = f"{machine_id}: {src} -> {tgt}"
    trigger = tr.get("trigger")
    if isinstance(trigger, str) and trigger.strip():
        key += f" ({trigger.strip()})"
    name = tr.get("name")
    if isinstance(name, str) and name.strip():
        key += f" [{name.strip()}]"
    return key


def _diff_multiset(
    base_keys: Iterable[str], curr_keys: Iterable[str]
) -> tuple[list[str], list[str]]:
    """Compare two key collections with multiplicity to preserve duplicate edges safely."""
    base_counts = Counter(base_keys)
    curr_counts = Counter(curr_keys)
    added: list[str] = []
    removed: list[str] = []

    for key in sorted(set(base_counts) | set(curr_counts)):
        delta = curr_counts[key] - base_counts[key]
        if delta > 0:
            added.extend([key] * delta)
        elif delta < 0:
            removed.extend([key] * (-delta))

    return added, removed


def _normalize_req_field_value(field: str, value: Any) -> Any:
    """Normalize unordered list fields so positional reorders do not look like changes."""
    if field in _SORTED_LIST_FIELDS and isinstance(value, list):
        if field in ("allocated_functions", "included_uc_ids", "allocated_req_ids"):
            return sorted(value, key=natural_id_key)
        return sorted(value)
    return copy.deepcopy(value)


# @func FUNC-MOD-0005
def compute_semantic_diff(
    baseline_ir: dict[str, Any],
    current_ir: dict[str, Any],
) -> dict[str, Any]:
    """Compute a schema-compliant DiffSection comparing baseline_ir and current_ir."""
    base_counts = baseline_ir["summary"]["counts"]
    curr_counts = current_ir["summary"]["counts"]
    summary_delta = {
        key: int(curr_counts[key]) - int(base_counts[key])
        for key in ("leaf_requirements_total", "pass", "warn", "fail", "unlinked")
    }

    # Index requirements by req_id for semantic field comparison and V&V tracking.
    base_reqs = {r["req_id"]: r for r in baseline_ir.get("requirements", [])}
    curr_reqs = {r["req_id"]: r for r in current_ir.get("requirements", [])}
    base_req_ids = set(base_reqs)
    curr_req_ids = set(curr_reqs)

    added_reqs = sorted(curr_req_ids - base_req_ids, key=natural_id_key)
    removed_reqs = sorted(base_req_ids - curr_req_ids, key=natural_id_key)

    modified_reqs: list[dict[str, Any]] = []
    regressions: list[dict[str, str]] = []
    improvements: list[dict[str, str]] = []

    for rid in sorted(base_req_ids & curr_req_ids, key=natural_id_key):
        base_req = base_reqs[rid]
        curr_req = curr_reqs[rid]

        changed_fields: list[str] = []
        before_map: dict[str, Any] = {}
        after_map: dict[str, Any] = {}

        for field in SEMANTIC_REQ_FIELDS:
            base_val = _normalize_req_field_value(field, base_req.get(field))
            curr_val = _normalize_req_field_value(field, curr_req.get(field))
            if base_val != curr_val:
                changed_fields.append(field)
                before_map[field] = base_val
                after_map[field] = curr_val

        if changed_fields:
            modified_reqs.append(
                {
                    "req_id": rid,
                    "changed_fields": changed_fields,
                    "before": before_map,
                    "after": after_map,
                }
            )

        from_status = str(base_req["overall_status"])
        to_status = str(curr_req["overall_status"])
        if from_status != to_status:
            transition = {
                "req_id": rid,
                "from_status": from_status,
                "to_status": to_status,
            }
            if STATUS_QUALITY_RANK[to_status] < STATUS_QUALITY_RANK[from_status]:
                regressions.append(transition)
            else:
                improvements.append(transition)

    # Functions and test cases diff cleanly by their deterministic IDs.
    base_func_ids = {f["func_id"] for f in baseline_ir.get("functions", [])}
    curr_func_ids = {f["func_id"] for f in current_ir.get("functions", [])}

    # UseCases diff semantically by uc_id without noisy line-number shifts.
    base_ucs = {u["uc_id"]: u for u in baseline_ir.get("use_cases", [])}
    curr_ucs = {u["uc_id"]: u for u in current_ir.get("use_cases", [])}
    added_ucs = sorted(set(curr_ucs) - set(base_ucs), key=natural_id_key)
    removed_ucs = sorted(set(base_ucs) - set(curr_ucs), key=natural_id_key)
    modified_ucs: list[dict[str, Any]] = []
    for ucid in sorted(set(base_ucs) & set(curr_ucs), key=natural_id_key):
        base_uc = base_ucs[ucid]
        curr_uc = curr_ucs[ucid]
        changed_fields: list[str] = []
        before_map: dict[str, Any] = {}
        after_map: dict[str, Any] = {}
        for field in SEMANTIC_UC_FIELDS:
            b_val = _normalize_req_field_value(field, base_uc.get(field))
            c_val = _normalize_req_field_value(field, curr_uc.get(field))
            if b_val != c_val:
                changed_fields.append(field)
                before_map[field] = b_val
                after_map[field] = c_val
        if changed_fields:
            modified_ucs.append(
                {
                    "uc_id": ucid,
                    "changed_fields": changed_fields,
                    "before": before_map,
                    "after": after_map,
                }
            )

    base_test_ids = {tc["test_id"] for tc in baseline_ir.get("test_cases", [])}
    curr_test_ids = {tc["test_id"] for tc in current_ir.get("test_cases", [])}

    # Architecture nodes have stable qualified IDs, while connections use semantic endpoint keys.
    base_arch = baseline_ir.get("architecture", {})
    curr_arch = current_ir.get("architecture", {})
    base_node_ids = {n["id"] for n in base_arch.get("nodes", [])}
    curr_node_ids = {n["id"] for n in curr_arch.get("nodes", [])}

    added_connections, removed_connections = _diff_multiset(
        (format_connection_semantic_key(c) for c in base_arch.get("connections", [])),
        (format_connection_semantic_key(c) for c in curr_arch.get("connections", [])),
    )

    # Behavior states have stable qualified IDs, while transitions use semantic machine/state keys.
    base_behaviors = baseline_ir.get("behaviors", [])
    curr_behaviors = current_ir.get("behaviors", [])
    base_state_ids = {st["id"] for machine in base_behaviors for st in machine.get("states", [])}
    curr_state_ids = {st["id"] for machine in curr_behaviors for st in machine.get("states", [])}

    added_transitions, removed_transitions = _diff_multiset(
        (
            format_transition_semantic_key(machine["id"], tr)
            for machine in base_behaviors
            for tr in machine.get("transitions", [])
        ),
        (
            format_transition_semantic_key(machine["id"], tr)
            for machine in curr_behaviors
            for tr in machine.get("transitions", [])
        ),
    )

    diff_payload: dict[str, Any] = {
        "baseline_generated_at": str(baseline_ir["generated_at"]),
        "summary_delta": summary_delta,
        "requirements": {
            "added": added_reqs,
            "removed": removed_reqs,
            "modified": modified_reqs,
        },
        "vv_transitions": {
            "regressions": regressions,
            "improvements": improvements,
        },
        "functions": {
            "added": sorted(curr_func_ids - base_func_ids, key=natural_id_key),
            "removed": sorted(base_func_ids - curr_func_ids, key=natural_id_key),
        },
        "use_cases": {
            "added": added_ucs,
            "removed": removed_ucs,
            "modified": modified_ucs,
        },
        "test_cases": {
            "added": sorted(curr_test_ids - base_test_ids),
            "removed": sorted(base_test_ids - curr_test_ids),
        },
        "architecture": {
            "added_nodes": sorted(curr_node_ids - base_node_ids),
            "removed_nodes": sorted(base_node_ids - curr_node_ids),
            "added_connections": added_connections,
            "removed_connections": removed_connections,
        },
        "behaviors": {
            "added_states": sorted(curr_state_ids - base_state_ids),
            "removed_states": sorted(base_state_ids - curr_state_ids),
            "added_transitions": added_transitions,
            "removed_transitions": removed_transitions,
        },
    }

    base_attr = baseline_ir.get("code_attribution")
    curr_attr = current_ir.get("code_attribution")
    if isinstance(base_attr, dict) or isinstance(curr_attr, dict):
        base_all = base_attr.get("findings", []) if isinstance(base_attr, dict) else []
        curr_all = curr_attr.get("findings", []) if isinstance(curr_attr, dict) else []
        base_unmodeled = {
            str(item["finding_id"])
            for item in base_all
            if item.get("code") != "U4_UNCOVERED_BEHAVIOR"
        }
        curr_unmodeled = {
            str(item["finding_id"])
            for item in curr_all
            if item.get("code") != "U4_UNCOVERED_BEHAVIOR"
        }
        base_uncovered = {
            str(item["finding_id"])
            for item in base_all
            if item.get("code") == "U4_UNCOVERED_BEHAVIOR"
        }
        curr_uncovered = {
            str(item["finding_id"])
            for item in curr_all
            if item.get("code") == "U4_UNCOVERED_BEHAVIOR"
        }
        base_ignored = {
            f"{item['file']}::{item['symbol'] or '<file>'}"
            for item in (base_attr.get("ignored", []) if isinstance(base_attr, dict) else [])
        }
        curr_ignored = {
            f"{item['file']}::{item['symbol'] or '<file>'}"
            for item in (curr_attr.get("ignored", []) if isinstance(curr_attr, dict) else [])
        }
        ratio_delta: float | None = None
        line_rate_delta: float | None = None
        if isinstance(base_attr, dict) and isinstance(curr_attr, dict):
            base_ratio = base_attr.get("metrics", {}).get("attribution_ratio")
            curr_ratio = curr_attr.get("metrics", {}).get("attribution_ratio")
            if isinstance(base_ratio, (int, float)) and isinstance(curr_ratio, (int, float)):
                ratio_delta = round(float(curr_ratio) - float(base_ratio), 4)
            base_cov_sum = (base_attr.get("dynamic_coverage") or {}).get("summary")
            curr_cov_sum = (curr_attr.get("dynamic_coverage") or {}).get("summary")
            base_rate = base_cov_sum.get("line_rate") if isinstance(base_cov_sum, dict) else None
            curr_rate = curr_cov_sum.get("line_rate") if isinstance(curr_cov_sum, dict) else None
            if isinstance(base_rate, (int, float)) and isinstance(curr_rate, (int, float)):
                line_rate_delta = round(float(curr_rate) - float(base_rate), 4)
        diff_payload["code_attribution"] = {
            "added_unmodeled": sorted(curr_unmodeled - base_unmodeled),
            "resolved_unmodeled": sorted(base_unmodeled - curr_unmodeled),
            "added_uncovered": sorted(curr_uncovered - base_uncovered),
            "resolved_uncovered": sorted(base_uncovered - curr_uncovered),
            "added_ignored": sorted(curr_ignored - base_ignored),
            "removed_ignored": sorted(base_ignored - curr_ignored),
            "attribution_ratio_delta": ratio_delta,
            "line_rate_delta": line_rate_delta,
        }

    return diff_payload
