"""Common IR v0.2.0 assembly, V&V traffic-light rollup, and CI gate evaluation."""

from __future__ import annotations

import copy
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

from spurolabe import ADAPTER_VERSION
from spurolabe.model.opensysml_adapter import ModelExtractResult

Status = Literal["pass", "warn", "fail", "unlinked"]
NodeStatus = Literal["pass", "warn", "fail", "unlinked", "none"]

# Worst-status-wins priority order (higher rank = worse status).
STATUS_PRIORITY: dict[str, int] = {
    "none": 0,
    "pass": 1,
    "warn": 2,
    "unlinked": 3,
    "fail": 4,
}

_ID_SPLIT_RE = re.compile(r"^((?:REQ|FUNC|UC)-[A-Z][A-Z0-9]{1,7}|ADR)-(\d+)$")


def natural_id_key(identifier: str) -> tuple[str, int, str]:
    """Sort REQ/FUNC/ADR identifiers naturally by (prefix, int(number))."""
    match = _ID_SPLIT_RE.match(identifier)
    if match:
        return (match.group(1), int(match.group(2)), identifier)
    return (identifier, 0, identifier)


def _worst_status(statuses: list[str], default: str = "pass") -> str:
    """Return the worst status according to fail > unlinked > warn > pass > none."""
    if not statuses:
        return default
    return max(statuses, key=lambda s: STATUS_PRIORITY.get(s, 0))


def count_inferred_elements(ir: dict[str, Any]) -> dict[str, int]:
    """Count requirements, functions, and components marked as AI-inferred in an IR dict."""
    part_nodes = ir.get("architecture", {}).get("nodes", [])
    # Root PartUsages carrying a FUNC ID appear in both nodes and functions; exclude duplicates.
    part_func_ids = {
        node.get("func_id")
        for node in part_nodes
        if isinstance(node.get("func_id"), str) and node.get("func_id")
    }
    req_count = sum(
        1 for req in ir.get("requirements", []) if req.get("review_status") == "inferred"
    )
    func_count = sum(
        1
        for fn in ir.get("functions", [])
        if fn.get("review_status") == "inferred" and fn.get("func_id") not in part_func_ids
    )
    comp_count = sum(1 for node in part_nodes if node.get("review_status") == "inferred")
    uc_count = sum(1 for uc in ir.get("use_cases", []) if uc.get("review_status") == "inferred")
    return {
        "requirements": req_count,
        "functions": func_count,
        "components": comp_count,
        "use_cases": uc_count,
        "total": req_count + func_count + comp_count + uc_count,
    }


# @func FUNC-MOD-0006
def collect_git_changed_files(
    workspace_root: Path | str,
    git_base: str | None = None,
) -> list[str]:
    """Collect repo-relative changed files from the working tree and optional git_base."""
    ws_root = Path(workspace_root).resolve()
    normalized_base = git_base.strip() if git_base is not None else None
    if normalized_base == "":
        raise ValueError("--git-base must not be empty.")

    try:
        top_proc = subprocess.run(
            ["git", "-C", str(ws_root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except OSError as exc:
        if normalized_base is not None:
            raise ValueError(f"--git-base requires git CLI access: {exc}") from exc
        return []

    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        if normalized_base is not None:
            raise ValueError(f"--git-base requires a Git repository: {ws_root}")
        return []

    git_root = Path(top_proc.stdout.strip()).resolve()
    raw_paths: list[str] = []

    # Collect staged, unstaged, and untracked files using NUL-delimited UTF-8 porcelain output.
    status_proc = subprocess.run(
        ["git", "-C", str(ws_root), "status", "--porcelain", "-uall", "-z"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    if status_proc.returncode == 0 and status_proc.stdout:
        tokens = status_proc.stdout.split("\0")
        idx = 0
        while idx < len(tokens):
            entry = tokens[idx]
            if len(entry) >= 4:
                xy = entry[:2]
                raw_paths.append(entry[3:])
                # Renames/copies emit an extra NUL-separated original path immediately after.
                if "R" in xy or "C" in xy:
                    idx += 1
            idx += 1

    # Include committed changes since git_base when comparing against a branch/tag/commit ref.
    if normalized_base is not None:
        diff_proc = subprocess.run(
            ["git", "-C", str(ws_root), "diff", "--name-only", "-z", f"{normalized_base}...HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if diff_proc.returncode != 0:
            err = diff_proc.stderr.strip() or "git diff failed"
            raise ValueError(f"Invalid --git-base ref '{normalized_base}': {err}")
        for rel_entry in diff_proc.stdout.split("\0"):
            if rel_entry:
                raw_paths.append(rel_entry)

    ws_relative: set[str] = set()
    for rel_to_git in raw_paths:
        if not rel_to_git:
            continue
        candidate = (git_root / rel_to_git).resolve()
        if not candidate.is_relative_to(ws_root):
            continue
        rel_posix = candidate.relative_to(ws_root).as_posix()
        if rel_posix and rel_posix != ".":
            ws_relative.add(rel_posix)

    return sorted(ws_relative)


def collect_provenance(
    workspace_root: Path,
    *,
    test_report_path: str | None = None,
    test_report_timestamp: str | None = None,
    git_base: str | None = None,
) -> dict[str, Any]:
    """Collect Git and test report provenance metadata including changed file paths."""
    git_commit: str | None = None
    git_dirty: bool | None = None
    normalized_base = git_base.strip() if git_base is not None and git_base.strip() else None

    try:
        head_proc = subprocess.run(
            ["git", "-C", str(workspace_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if head_proc.returncode == 0 and head_proc.stdout.strip():
            git_commit = head_proc.stdout.strip()
            status_proc = subprocess.run(
                ["git", "-C", str(workspace_root), "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if status_proc.returncode == 0:
                git_dirty = bool(status_proc.stdout.strip())
    except OSError:
        # Git binary not installed or inaccessible; leave commit metadata null.
        pass

    git_changed_files = collect_git_changed_files(workspace_root, git_base=git_base)

    return {
        "git_commit": git_commit,
        "git_dirty": git_dirty,
        "git_base_ref": normalized_base,
        "git_changed_files": git_changed_files,
        "test_report_path": test_report_path,
        "test_report_timestamp": test_report_timestamp,
    }


def _evaluate_leaf_requirement(
    req: dict[str, Any],
    func_by_id: dict[str, dict[str, Any]],
    test_by_id: dict[str, dict[str, Any]],
) -> tuple[Status, list[str]]:
    """Evaluate a leaf requirement's 4-value status and warning reasons (Spec §4.1)."""
    reasons: list[str] = []

    # Collect linked impl_links from allocated functions.
    impl_links: list[dict[str, Any]] = []
    seen_impl_keys: set[tuple[str, str, int]] = set()
    for func_id in req.get("allocated_functions", []):
        func = func_by_id.get(func_id)
        if not func:
            continue
        for link in func.get("impl_links", []):
            key = (link["func_id"], link["file"], link["line"])
            if key not in seen_impl_keys:
                seen_impl_keys.add(key)
                impl_links.append(link)
    req["impl_links"] = impl_links

    # Inspect linked test cases and execution results.
    linked_tests = [test_by_id[tid] for tid in req.get("test_case_ids", []) if tid in test_by_id]
    all_results: list[dict[str, Any]] = []
    for tc in linked_tests:
        if tc.get("execution_status") == "executed":
            all_results.extend(tc.get("results", []))

    has_test_fail = any(r.get("status") in ("fail", "error") for r in all_results)
    has_model_verif_fail = any(
        mv.get("verdict") in ("fail", "error") for mv in req.get("model_verifications", [])
    )
    model_failed = req.get("model_check_status") in ("fails", "unresolved")

    if model_failed or has_model_verif_fail or has_test_fail:
        return "fail", reasons

    pass_count = sum(1 for r in all_results if r.get("status") == "pass")
    skip_count = sum(1 for r in all_results if r.get("status") == "skip")

    if pass_count == 0:
        return "unlinked", reasons

    if not req.get("allocated_functions"):
        reasons.append("W2_NO_MODEL_ALLOCATION")
    elif not impl_links:
        reasons.append("W1_NO_IMPL_LINK")

    if skip_count > 0:
        reasons.append("W3_PARTIAL_SKIP")

    if reasons:
        return "warn", reasons
    return "pass", reasons


def _evaluate_requirements_tree(
    requirements: list[dict[str, Any]],
    func_by_id: dict[str, dict[str, Any]],
    test_by_id: dict[str, dict[str, Any]],
) -> None:
    """Compute statuses for leaf requirements first, then roll up parent requirements."""
    req_by_id = {r["req_id"]: r for r in requirements}
    computed: set[str] = set()

    def _compute(req_id: str) -> Status:
        req = req_by_id[req_id]
        if req_id in computed:
            return req["overall_status"]

        if req["is_leaf"]:
            status, reasons = _evaluate_leaf_requirement(req, func_by_id, test_by_id)
            req["overall_status"] = status
            req["warning_reasons"] = reasons
            computed.add(req_id)
            return status

        child_statuses = [_compute(cid) for cid in req["children_req_ids"] if cid in req_by_id]
        reasons: list[str] = []

        # Non-leaf requirements should not carry direct @req test tags.
        if req.get("test_case_ids"):
            reasons.append("W4_NON_LEAF_CODE_TAG")

        # Check parent's own model verdict or direct tests before child rollup.
        direct_tests = [
            test_by_id[tid] for tid in req.get("test_case_ids", []) if tid in test_by_id
        ]
        direct_results = [
            res
            for tc in direct_tests
            if tc.get("execution_status") == "executed"
            for res in tc.get("results", [])
        ]
        own_model_fail = req.get("model_check_status") in ("fails", "unresolved") or any(
            mv.get("verdict") in ("fail", "error") for mv in req.get("model_verifications", [])
        )
        own_test_fail = any(r.get("status") in ("fail", "error") for r in direct_results)

        rolled: Status
        if own_model_fail or own_test_fail:
            rolled = "fail"
        else:
            rolled = cast(Status, _worst_status(child_statuses, default="unlinked"))
            if rolled == "warn" and "W4_NON_LEAF_CODE_TAG" not in reasons:
                reasons.append("W5_CHILD_WARN_ROLLUP")
            elif rolled == "pass" and reasons:
                rolled = "warn"

        req["overall_status"] = rolled
        req["warning_reasons"] = reasons
        computed.add(req_id)
        return rolled

    for req in requirements:
        _compute(req["req_id"])


# @func FUNC-MOD-0004
def build_ir(
    extract_result: ModelExtractResult,
    workspace_root: Path | str,
    *,
    allow_unlinked: bool = True,
    impl_links: list[dict[str, Any]] | None = None,
    test_cases: list[dict[str, Any]] | None = None,
    decisions: list[dict[str, Any]] | None = None,
    attachments_by_req: dict[str, list[dict[str, Any]]] | None = None,
    orphan_code_links: list[dict[str, Any]] | None = None,
    extra_diagnostics: list[dict[str, Any]] | None = None,
    extra_structural_errors: int = 0,
    provenance: dict[str, Any] | None = None,
    diff: dict[str, Any] | None = None,
    localization: dict[str, Any] | None = None,
    code_attribution: dict[str, Any] | None = None,
    workspace_files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a complete Common IR v0.2.0 dictionary from normalized model structures."""
    root = Path(workspace_root).resolve()
    requirements = copy.deepcopy(extract_result.requirements)
    functions = copy.deepcopy(extract_result.functions)
    test_case_list = copy.deepcopy(test_cases or [])
    decision_list = copy.deepcopy(decisions or [])
    orphans = copy.deepcopy(orphan_code_links or [])

    # Sort collections deterministically using natural REQ/FUNC order.
    for req in requirements:
        req.pop("_raw_attachments", None)
        req["children_req_ids"] = sorted(req.get("children_req_ids", []), key=natural_id_key)
        req["allocated_functions"] = sorted(req.get("allocated_functions", []), key=natural_id_key)
        req["attachments"] = copy.deepcopy((attachments_by_req or {}).get(req["req_id"], []))
    requirements.sort(key=lambda r: natural_id_key(r["req_id"]))

    for func in functions:
        func["allocated_req_ids"] = sorted(func.get("allocated_req_ids", []), key=natural_id_key)
    functions.sort(key=lambda f: natural_id_key(f["func_id"]))

    for dec in decision_list:
        dec["linked_req_ids"] = sorted(dec.get("linked_req_ids", []), key=natural_id_key)
        dec["linked_func_ids"] = sorted(dec.get("linked_func_ids", []), key=natural_id_key)
        dec["linked_uc_ids"] = sorted(dec.get("linked_uc_ids", []), key=natural_id_key)
    decision_list.sort(key=lambda d: natural_id_key(d["adr_id"]))

    func_by_id = {f["func_id"]: f for f in functions}
    test_by_id = {tc["test_id"]: tc for tc in test_case_list}
    req_by_id = {r["req_id"]: r for r in requirements}

    # Attach scanned @func implementation links onto matching FunctionElements.
    for link in impl_links or []:
        func = func_by_id.get(link.get("func_id", ""))
        if not func:
            continue
        existing = func.setdefault("impl_links", [])
        key = (link["func_id"], link["file"], link["line"])
        if not any((item["func_id"], item["file"], item["line"]) == key for item in existing):
            existing.append(copy.deepcopy(link))

    # Populate Requirement.test_case_ids[] from normalized TestCase.req_ids[].
    for tc in test_case_list:
        tid = tc["test_id"]
        for req_id in tc.get("req_ids", []):
            req = req_by_id.get(req_id)
            if req and tid not in req["test_case_ids"]:
                req["test_case_ids"].append(tid)
    for req in requirements:
        req["test_case_ids"] = sorted(req.get("test_case_ids", []))

    # Evaluate V&V traffic-light statuses across the requirement tree.
    _evaluate_requirements_tree(requirements, func_by_id, test_by_id)

    # Propagate requirement statuses onto functions.
    for func in functions:
        linked_req_statuses = [
            req_by_id[rid]["overall_status"]
            for rid in func["allocated_req_ids"]
            if rid in req_by_id
        ]
        func["overall_status"] = _worst_status(linked_req_statuses, default="none")

    # Propagate function/requirement statuses onto architecture PartNodes.
    nodes = copy.deepcopy(extract_result.architecture.get("nodes", []))
    for node in nodes:
        node["allocated_req_ids"] = sorted(node.get("allocated_req_ids", []), key=natural_id_key)
        node["owned_func_ids"] = sorted(node.get("owned_func_ids", []), key=natural_id_key)
        statuses: list[str] = [
            req_by_id[rid]["overall_status"]
            for rid in node["allocated_req_ids"]
            if rid in req_by_id
        ]
        for fid in node["owned_func_ids"]:
            if fid in func_by_id and func_by_id[fid]["overall_status"] != "none":
                statuses.append(func_by_id[fid]["overall_status"])
        node["status"] = _worst_status(statuses, default="none")

    # Propagate requirement statuses onto behavior StateNodes.
    behaviors = copy.deepcopy(extract_result.behaviors)
    for beh in behaviors:
        for st in beh.get("states", []):
            st_statuses = [
                req_by_id[rid]["overall_status"]
                for rid in st.get("allocated_req_ids", [])
                if rid in req_by_id
            ]
            if st.get("func_id") and st["func_id"] in func_by_id:
                f_status = func_by_id[st["func_id"]]["overall_status"]
                if f_status != "none":
                    st_statuses.append(f_status)
            st["status"] = _worst_status(st_statuses, default="none")

    # Propagate requirement/function statuses and component ownership onto activity flow nodes.
    activities = copy.deepcopy(extract_result.activities)
    for act in activities:
        for act_node in act.get("nodes", []):
            func_id = act_node.get("func_id")
            linked_func = func_by_id.get(func_id) if func_id else None
            if linked_func:
                # Merge any allocated requirements from the canonical FunctionElement.
                merged_reqs = set(act_node.get("allocated_req_ids", [])) | set(
                    linked_func.get("allocated_req_ids", [])
                )
                act_node["allocated_req_ids"] = sorted(merged_reqs, key=natural_id_key)
                if not act_node.get("owner_component_id"):
                    act_node["owner_component_id"] = linked_func.get("owner_component_id")
            else:
                act_node["allocated_req_ids"] = sorted(
                    act_node.get("allocated_req_ids", []), key=natural_id_key
                )

            act_statuses = [
                req_by_id[rid]["overall_status"]
                for rid in act_node.get("allocated_req_ids", [])
                if rid in req_by_id
            ]
            if linked_func and linked_func["overall_status"] != "none":
                act_statuses.append(linked_func["overall_status"])
            act_node["status"] = _worst_status(act_statuses, default="none")
    activities.sort(key=lambda a: (a["name"], a["id"]))

    # Sort actors and use cases, reverse-index ADR links, and roll up UseCase statuses.
    actors = copy.deepcopy(extract_result.actors)
    for actor in actors:
        actor["use_case_ids"] = sorted(set(actor.get("use_case_ids", [])), key=natural_id_key)
    actors.sort(key=lambda a: (str(a["name"]).casefold(), str(a["id"])))

    use_cases = copy.deepcopy(extract_result.use_cases)
    uc_decisions: dict[str, set[str]] = {}
    for dec in decision_list:
        for uc_id in dec.get("linked_uc_ids", []):
            uc_decisions.setdefault(uc_id, set()).add(dec["adr_id"])

    for uc in use_cases:
        uc["actor_ids"] = sorted(set(uc.get("actor_ids", [])))
        uc["included_uc_ids"] = sorted(set(uc.get("included_uc_ids", [])), key=natural_id_key)
        uc["activity_ids"] = sorted(set(uc.get("activity_ids", [])))
        uc["allocated_req_ids"] = sorted(set(uc.get("allocated_req_ids", [])), key=natural_id_key)
        uc["decision_ids"] = sorted(
            set(uc.get("decision_ids", [])) | uc_decisions.get(uc["uc_id"], set()),
            key=natural_id_key,
        )

    uc_by_id = {uc["uc_id"]: uc for uc in use_cases}

    def _compute_uc_status(uc_id: str, visiting: set[str]) -> str:
        uc = uc_by_id[uc_id]
        statuses = [
            req_by_id[rid]["overall_status"]
            for rid in uc["allocated_req_ids"]
            if rid in req_by_id and req_by_id[rid]["overall_status"] != "none"
        ]
        next_visiting = visiting | {uc_id}
        for inc_id in uc["included_uc_ids"]:
            if inc_id in uc_by_id and inc_id not in next_visiting:
                inc_status = _compute_uc_status(inc_id, next_visiting)
                if inc_status != "none":
                    statuses.append(inc_status)
        return _worst_status(statuses, default="none")

    for uc in use_cases:
        uc["overall_status"] = _compute_uc_status(uc["uc_id"], set())
    use_cases.sort(key=lambda u: natural_id_key(u["uc_id"]))

    all_diagnostics = copy.deepcopy(extract_result.diagnostics) + copy.deepcopy(
        extra_diagnostics or []
    )
    total_structural_errors = extract_result.structural_errors + extra_structural_errors

    # Aggregate leaf-only counts for CI gate (Spec §4.3).
    leaf_reqs = [r for r in requirements if r["is_leaf"]]
    counts = {
        "all_requirements_total": len(requirements),
        "leaf_requirements_total": len(leaf_reqs),
        "pass": sum(1 for r in leaf_reqs if r["overall_status"] == "pass"),
        "warn": sum(1 for r in leaf_reqs if r["overall_status"] == "warn"),
        "fail": sum(1 for r in leaf_reqs if r["overall_status"] == "fail"),
        "unlinked": sum(1 for r in leaf_reqs if r["overall_status"] == "unlinked"),
        "functions_total": len(functions),
        "use_cases_total": len(use_cases),
        "test_cases_total": len(test_case_list),
        "orphan_code_links": len(orphans),
        "structural_errors": total_structural_errors,
    }

    if not extract_result.model_valid or counts["structural_errors"] > 0:
        overall_status = "fail"
    elif leaf_reqs:
        overall_status = _worst_status([r["overall_status"] for r in leaf_reqs], default="unlinked")
    else:
        overall_status = "unlinked"

    blocking_reasons: list[str] = []
    if not extract_result.model_valid or counts["structural_errors"] > 0:
        blocking_reasons.append(
            f"Model validation/structural errors detected ({counts['structural_errors']})."
        )
    if counts["orphan_code_links"] > 0:
        blocking_reasons.append(f"Orphan code links detected ({counts['orphan_code_links']}).")
    if counts["fail"] > 0:
        blocking_reasons.append(f"Failing leaf requirements detected ({counts['fail']}).")
    if counts["unlinked"] > 0 and not allow_unlinked:
        blocking_reasons.append(
            f"Unlinked leaf requirements detected ({counts['unlinked']}) in --strict mode."
        )
    if isinstance(code_attribution, dict):
        attr_policy = code_attribution.get("policy", {})
        attr_findings = code_attribution.get("findings", [])
        unmodeled_findings = [f for f in attr_findings if f.get("code") != "U4_UNCOVERED_BEHAVIOR"]
        uncovered_findings = [f for f in attr_findings if f.get("code") == "U4_UNCOVERED_BEHAVIOR"]
        if attr_policy.get("enforcement") == "fail" and unmodeled_findings:
            blocking_reasons.append(
                f"Unmodeled code detected ({len(unmodeled_findings)}) "
                "with enforcement=fail (--fail-on-unmodeled)."
            )
        if attr_policy.get("coverage_enforcement") == "fail" and uncovered_findings:
            blocking_reasons.append(
                f"Uncovered attributed behaviors detected ({len(uncovered_findings)}) "
                "with coverage_enforcement=fail (--fail-on-uncovered)."
            )

    ci_passed = len(blocking_reasons) == 0
    ci_gate = {
        "passed": ci_passed,
        "exit_code": 0 if ci_passed else 1,
        "allow_unlinked": allow_unlinked,
        "blocking_reasons": blocking_reasons,
    }

    resolved_provenance = provenance if provenance is not None else collect_provenance(root)

    ir: dict[str, Any] = {
        "schema_version": "0.2.0",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "workspace_root": str(root),
        "toolchain": {
            "opensysml_version": extract_result.opensysml_version,
            "model_files": list(extract_result.model_files),
            "adapter_version": ADAPTER_VERSION,
        },
        "provenance": resolved_provenance,
        "summary": {
            "model_valid": extract_result.model_valid,
            "overall_status": overall_status,
            "counts": counts,
            "ci_gate": ci_gate,
        },
        "diagnostics": all_diagnostics,
        "requirements": requirements,
        "functions": functions,
        "actors": actors,
        "use_cases": use_cases,
        "test_cases": test_case_list,
        "architecture": {
            "nodes": nodes,
            "connections": copy.deepcopy(extract_result.architecture.get("connections", [])),
            "mermaid": extract_result.architecture.get("mermaid"),
        },
        "behaviors": behaviors,
        "activities": activities,
        "decisions": decision_list,
        "orphan_code_links": orphans,
        "diff": diff,
        "localization": copy.deepcopy(localization),
        "code_attribution": copy.deepcopy(code_attribution),
    }

    if workspace_files is not None:
        valid_ignore_reasons = frozenset({"config", "inline", "no_executable_symbols"})
        normalized_files: dict[str, dict[str, Any]] = {}
        for item in workspace_files:
            raw_path = str(item.get("path", "")).replace("\\", "/").lstrip("/")
            while raw_path.startswith("./"):
                raw_path = raw_path[2:]
            if not raw_path:
                continue
            role = str(item["role"])
            raw_reason = item.get("ignore_reason")
            ignore_reason = (
                raw_reason
                if role in ("impl", "test")
                and isinstance(raw_reason, str)
                and raw_reason in valid_ignore_reasons
                else None
            )
            normalized_files[raw_path] = {
                "path": raw_path,
                "role": role,
                "ignore_reason": ignore_reason,
            }
        ir["workspace_files"] = [normalized_files[key] for key in sorted(normalized_files.keys())]

    return ir


# @func FUNC-MOD-0004
def get_leaf_regressions(ir: dict[str, Any]) -> list[dict[str, str]]:
    """Return baseline V&V regressions scoped strictly to current leaf requirements."""
    diff = ir.get("diff")
    if not isinstance(diff, dict):
        return []
    vv_transitions = diff.get("vv_transitions")
    if not isinstance(vv_transitions, dict):
        return []
    regressions = vv_transitions.get("regressions")
    if not isinstance(regressions, list):
        return []

    # Ignore parent roll-up regressions so adding a planned unlinked child never breaks CI.
    leaf_req_ids = {r["req_id"] for r in ir.get("requirements", []) if r.get("is_leaf")}
    return [item for item in regressions if item.get("req_id") in leaf_req_ids]


# @func FUNC-MOD-0004
def apply_baseline_regression_gate(
    ir: dict[str, Any],
    *,
    allow_regression: bool = False,
) -> list[dict[str, str]]:
    """Block CI gate on leaf-requirement V&V regressions unless allow_regression is True."""
    leaf_regressions = get_leaf_regressions(ir)
    ci_gate = ir["summary"]["ci_gate"]
    if leaf_regressions and not allow_regression:
        preview = ", ".join(
            f"{item['req_id']} ({item['from_status']} -> {item['to_status']})"
            for item in leaf_regressions[:5]
        )
        suffix = f" (+{len(leaf_regressions) - 5} more)" if len(leaf_regressions) > 5 else ""
        ci_gate["blocking_reasons"].append(
            f"Leaf requirement V&V regressions detected ({len(leaf_regressions)}): "
            f"{preview}{suffix}. Pass --allow-regression to override."
        )
        ci_gate["passed"] = False
        ci_gate["exit_code"] = 1

    attr = ir.get("code_attribution")
    diff = ir.get("diff")
    if isinstance(attr, dict) and isinstance(diff, dict) and not allow_regression:
        attr_policy = attr.get("policy", {})
        attr_diff = diff.get("code_attribution")
        if attr_policy.get("enforcement") == "fail_on_new":
            added_unmodeled = (
                attr_diff.get("added_unmodeled", []) if isinstance(attr_diff, dict) else []
            )
            if added_unmodeled:
                preview = ", ".join(str(x) for x in added_unmodeled[:5])
                suffix = f" (+{len(added_unmodeled) - 5} more)" if len(added_unmodeled) > 5 else ""
                ci_gate["blocking_reasons"].append(
                    f"New unmodeled code detected against baseline ({len(added_unmodeled)}): "
                    f"{preview}{suffix}. Pass --allow-regression to override."
                )
                ci_gate["passed"] = False
                ci_gate["exit_code"] = 1
        if attr_policy.get("coverage_enforcement") == "fail_on_new":
            added_uncovered = (
                attr_diff.get("added_uncovered", []) if isinstance(attr_diff, dict) else []
            )
            if added_uncovered:
                preview = ", ".join(str(x) for x in added_uncovered[:5])
                suffix = f" (+{len(added_uncovered) - 5} more)" if len(added_uncovered) > 5 else ""
                ci_gate["blocking_reasons"].append(
                    "New uncovered attributed behaviors detected against baseline "
                    f"({len(added_uncovered)}): {preview}{suffix}. "
                    "Pass --allow-regression to override."
                )
                ci_gate["passed"] = False
                ci_gate["exit_code"] = 1

    return leaf_regressions
