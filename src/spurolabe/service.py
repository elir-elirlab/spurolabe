"""Shared analysis pipeline and thread-safe IR cache for CLI and FastAPI."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from spurolabe.config import CodeAttributionConfig, SpurolabeConfig
from spurolabe.model import (
    CodeScanner,
    CommentCodeScanner,
    OpenSysMLAdapter,
    analyze_code_attribution,
    apply_baseline_regression_gate,
    build_ir,
    collect_provenance,
    compute_semantic_diff,
    load_baseline_ir,
    match_test_results,
    parse_junit_reports,
    scan_decisions,
    scan_model_locales,
    scan_requirement_attachments,
    validate_ir,
)
from spurolabe.model.code_graph import matches_ignore_pattern
from spurolabe.model.code_graph.base import extract_file_ignore_directive
from spurolabe.model.code_scanner import (
    BINARY_CACHE_EXTENSIONS,
    NON_CODE_EXTENSIONS,
    python_comment_lines,
    resolve_root_files,
    walk_workspace_files,
)

_WORKSPACE_ROLE_PRIORITY: dict[str, int] = {
    "asset": 0,
    "impl": 1,
    "test": 2,
    "attachment": 3,
    "decision": 4,
    "model": 5,
}


def _normalize_workspace_rel(raw_path: str) -> str:
    """Normalize a repo-relative path to forward slashes without leading './' or '/'."""
    cleaned = raw_path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _collect_dir_files(
    root: Path,
    configured_paths: Sequence[str],
    exclude: Sequence[str],
    *,
    suffix_filter: str | None = None,
) -> list[str]:
    """Walk configured workspace roots and return sorted, non-excluded repo-relative files."""
    collected: set[str] = set()
    for raw_path in configured_paths:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        candidate = candidate.resolve()
        for file_path in walk_workspace_files(root, candidate, exclude):
            if suffix_filter is not None and file_path.suffix.lower() != suffix_filter:
                continue
            collected.add(file_path.relative_to(root).as_posix())
    return sorted(collected)


def _has_test_file_ignore_directive(file_path: Path, rel_posix: str) -> bool:
    """Check whether a test file begins with a valid @spurolabe-ignore-file directive."""
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    is_python = file_path.suffix.lower() == ".py"
    py_comments = python_comment_lines(raw_text) if is_python else None
    reason, _ = extract_file_ignore_directive(
        raw_text.splitlines(),
        rel_posix=rel_posix,
        is_python=is_python,
        py_comments=py_comments,
        diagnostics=[],
    )
    return reason is not None


def collect_workspace_files(
    root: Path,
    *,
    model_files: Sequence[str],
    decision_paths: Sequence[str],
    attachment_paths: Sequence[str],
    exclude: Sequence[str],
    scanned_files: Sequence[dict[str, str]],
    impl_links: Sequence[dict[str, Any]],
    test_cases: Sequence[dict[str, Any]],
    decisions: Sequence[dict[str, Any]],
    attachments_by_req: dict[str, list[dict[str, Any]]],
    orphan_code_links: Sequence[dict[str, Any]],
    code_attribution: dict[str, Any] | None,
    ignore_patterns: Sequence[str],
    src_paths: Sequence[str] = (),
    non_executable_files: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """Build the deduplicated, role-classified workspace file inventory for Common IR."""
    role_by_path: dict[str, str] = {}

    def register(raw_path: str, role: str) -> None:
        rel = _normalize_workspace_rel(raw_path)
        if not rel:
            return
        existing = role_by_path.get(rel)
        if existing is None or _WORKSPACE_ROLE_PRIORITY.get(role, 0) > _WORKSPACE_ROLE_PRIORITY.get(
            existing, 0
        ):
            role_by_path[rel] = role

    # 0. Non-code source assets under src_paths (registered by path only, never read).
    if src_paths:
        for file_path in resolve_root_files(root, src_paths, exclude):
            suffix = file_path.suffix.lower()
            if suffix in BINARY_CACHE_EXTENSIONS or suffix == ".sysml":
                continue
            if suffix in NON_CODE_EXTENSIONS:
                register(file_path.relative_to(root).as_posix(), "asset")

    # 1. Source and test files scanned by CodeScanner (no extra filesystem walk).
    for item in scanned_files:
        register(str(item.get("path", "")), str(item.get("role", "impl")))

    # Also ensure any path referenced by code links / tests / orphans / attribution is present.
    for link in impl_links:
        register(str(link.get("file", "")), "impl")
    for tc in test_cases:
        register(str(tc.get("file", "")), "test")
    for orphan in orphan_code_links:
        orphan_role = "test" if orphan.get("role") == "test" else "impl"
        register(str(orphan.get("file", "")), orphan_role)

    file_ignored_set: set[str] = set()
    if isinstance(code_attribution, dict):
        file_func_map = code_attribution.get("file_func_map")
        if isinstance(file_func_map, dict):
            for raw_file in file_func_map:
                register(str(raw_file), "impl")
        for finding in code_attribution.get("findings", []):
            if isinstance(finding, dict) and finding.get("file"):
                register(str(finding["file"]), "impl")
        for ignored_entry in code_attribution.get("ignored", []):
            if isinstance(ignored_entry, dict) and ignored_entry.get("file"):
                norm_ignored = _normalize_workspace_rel(str(ignored_entry["file"]))
                register(norm_ignored, "impl")
                if ignored_entry.get("scope") == "file" and norm_ignored:
                    file_ignored_set.add(norm_ignored)

    non_executable_set: set[str] = set()
    for raw_non_exec in non_executable_files:
        norm_non_exec = _normalize_workspace_rel(str(raw_non_exec))
        if norm_non_exec:
            non_executable_set.add(norm_non_exec)
            register(norm_non_exec, "impl")

    # 2. Attachments (all files under attachment_paths plus resolved existing attachments).
    for rel_path in _collect_dir_files(root, attachment_paths, exclude):
        register(rel_path, "attachment")
    for att_list in attachments_by_req.values():
        for att in att_list:
            if att.get("exists") and att.get("path"):
                register(str(att["path"]), "attachment")

    # 3. Decisions (all Markdown files under decision_paths plus parsed ADR records).
    for rel_path in _collect_dir_files(root, decision_paths, exclude, suffix_filter=".md"):
        register(rel_path, "decision")
    for dec in decisions:
        if dec.get("file"):
            register(str(dec["file"]), "decision")

    # 4. Model files (highest precedence).
    for model_file in model_files:
        register(str(model_file), "model")

    entries: list[dict[str, Any]] = []
    for path in sorted(role_by_path.keys()):
        role = role_by_path[path]
        ignore_reason: str | None = None
        if role == "impl":
            if path in file_ignored_set:
                ignore_reason = "inline"
            elif matches_ignore_pattern(path, ignore_patterns):
                ignore_reason = "config"
            elif path in non_executable_set:
                ignore_reason = "no_executable_symbols"
        elif role == "test":
            test_file = root / path
            if test_file.is_file() and _has_test_file_ignore_directive(test_file, path):
                ignore_reason = "inline"
            elif matches_ignore_pattern(path, ignore_patterns):
                ignore_reason = "config"
        entries.append({"path": path, "role": role, "ignore_reason": ignore_reason})
    return entries


@dataclass(slots=True)
class AnalysisOptions:
    """Per-invocation CLI/API overrides for running Spurolabe analysis."""

    strict: bool | None = None
    allow_regression: bool = False
    unmodeled_mode: str | None = None
    unmodeled_scope: str | None = None
    fail_on_unmodeled: bool = False
    fail_on_uncovered: bool = False
    coverage_patterns: tuple[str, ...] = ()
    junit_patterns: tuple[str, ...] = ()
    baseline_path: Path | None = None
    git_base: str | None = None
    link_root: str | None = None
    src_paths: tuple[str, ...] = ()
    test_paths: tuple[str, ...] = ()


@dataclass(slots=True)
class AnalysisResult:
    """Result returned by run_analysis containing the IR payload and user notices."""

    ir: dict[str, Any]
    notices: list[str] = field(default_factory=list)


def resolve_effective_workspace_root(
    workspace_root: Path | str,
    config: SpurolabeConfig,
    options: AnalysisOptions | None = None,
) -> str:
    """Choose the workspace_root string written into IR (used for vscode:// links).

    CLI --link-root takes precedence over config.toml link_root, falling back to
    the resolved local workspace path when both are empty.
    """
    if options and options.link_root and options.link_root.strip():
        return options.link_root.strip()
    if config.link_root.strip():
        return config.link_root.strip()
    return str(Path(workspace_root).resolve())


def resolve_baseline_path(workspace_root: Path, baseline_path: Path) -> Path:
    """Resolve a --baseline path relative to workspace_root, falling back to CWD."""
    if baseline_path.is_absolute():
        return baseline_path
    workspace_candidate = workspace_root / baseline_path
    if workspace_candidate.is_file():
        return workspace_candidate
    cwd_candidate = baseline_path.resolve()
    if cwd_candidate.is_file():
        return cwd_candidate
    return workspace_candidate


# @func FUNC-MOD-0004
def run_analysis(
    workspace_root: Path | str,
    config: SpurolabeConfig,
    options: AnalysisOptions | None = None,
    *,
    scanner: CodeScanner | None = None,
) -> AnalysisResult:
    """Run model extraction, code scanning, JUnit matching, IR assembly, and validation."""
    root = Path(workspace_root).resolve()
    opts = options or AnalysisOptions()
    notices: list[str] = []

    # Load and schema-validate baseline IR early so invalid paths fail before launching OpenSysML.
    baseline_ir: dict[str, Any] | None = None
    if opts.baseline_path is not None:
        resolved_baseline = resolve_baseline_path(root, opts.baseline_path)
        baseline_ir = load_baseline_ir(resolved_baseline)

    # Default gate permits unlinked requirements during incremental work unless strict is enabled.
    effective_strict = opts.strict if opts.strict is not None else config.strict
    effective_allow_unlinked = not effective_strict
    effective_src_paths = opts.src_paths if opts.src_paths else tuple(config.src_paths)
    effective_test_paths = opts.test_paths if opts.test_paths else tuple(config.test_paths)
    effective_junit_patterns = (
        opts.junit_patterns if opts.junit_patterns else tuple(config.junit_xml)
    )

    # 1. Parse SysML v2 model via OpenSysML SDK.
    adapter = OpenSysMLAdapter()
    extracted = adapter.extract(config.model_paths, root)

    valid_func_ids = {f["func_id"] for f in extracted.functions}
    valid_req_ids = {r["req_id"] for r in extracted.requirements}
    valid_uc_ids = {uc["uc_id"] for uc in extracted.use_cases}

    # 2. Scan source and test files for @func and @req tags.
    active_scanner: CodeScanner = scanner or CommentCodeScanner()
    scan_result = active_scanner.scan(
        root,
        src_paths=effective_src_paths,
        test_paths=effective_test_paths,
        exclude=config.exclude,
        valid_func_ids=valid_func_ids,
        valid_req_ids=valid_req_ids,
        max_snippet_lines=config.max_snippet_lines,
    )

    # 3. Parse JUnit XML reports and match execution outcomes to scanned @req tests.
    junit_result = parse_junit_reports(
        root,
        effective_junit_patterns,
        explicit_patterns=bool(opts.junit_patterns),
    )
    match_result = match_test_results(scan_result.scanned_tests, junit_result.cases)

    # 3b. Scan DesignDecision (ADR) Markdown files under configured decision_paths.
    decision_result = scan_decisions(
        root,
        decision_paths=config.decision_paths,
        exclude=config.exclude,
        valid_req_ids=valid_req_ids,
        valid_func_ids=valid_func_ids,
        valid_uc_ids=valid_uc_ids,
    )

    # 3c. Resolve @attach requirement attachments under configured attachment_paths.
    attachment_result = scan_requirement_attachments(
        root,
        extracted.requirements,
        attachment_paths=config.attachment_paths,
        raw_attachments_by_req=extracted.raw_attachments_by_req,
    )

    # 3d. Scan sidecar model translation files when model_locales is configured.
    locale_result = scan_model_locales(
        root,
        extracted,
        base_language=config.model_language,
        model_locales=config.model_locales,
        locale_paths=config.locale_paths,
        decisions=decision_result.decisions,
    )

    # 4. Collect Git/test provenance before code attribution so scope="changed" can reuse it.
    provenance = collect_provenance(
        root,
        test_report_path=junit_result.report_path,
        test_report_timestamp=junit_result.report_timestamp,
        git_base=opts.git_base,
    )

    # 4b. Run bottom-up multi-language code attribution (Tree-sitter symbol reachability).
    func_to_req_ids: dict[str, list[str]] = {}
    for fn in extracted.functions:
        fid = fn.get("func_id")
        if fid:
            func_to_req_ids[fid] = sorted(set(fn.get("allocated_req_ids", [])))
    for req in extracted.requirements:
        rid = req.get("req_id")
        if not rid:
            continue
        for fid in req.get("allocated_functions", []):
            bucket = func_to_req_ids.setdefault(fid, [])
            if rid not in bucket:
                bucket.append(rid)

    effective_coverage_patterns = (
        opts.coverage_patterns
        if opts.coverage_patterns
        else tuple(config.code_attribution.coverage_reports)
    )
    effective_attr_cfg = CodeAttributionConfig(
        mode=(opts.unmodeled_mode or config.code_attribution.mode),  # type: ignore[arg-type]
        scope=(opts.unmodeled_scope or config.code_attribution.scope),  # type: ignore[arg-type]
        enforcement=("fail" if opts.fail_on_unmodeled else config.code_attribution.enforcement),
        ignore=list(config.code_attribution.ignore),
        coverage_reports=list(effective_coverage_patterns),
        coverage_enforcement=(
            "fail" if opts.fail_on_uncovered else config.code_attribution.coverage_enforcement
        ),
    )
    attribution_result = analyze_code_attribution(
        root,
        src_paths=effective_src_paths,
        test_paths=effective_test_paths,
        exclude=config.exclude,
        valid_func_ids=valid_func_ids,
        config=effective_attr_cfg,
        git_changed_files=provenance.get("git_changed_files", ()),
        coverage_patterns=effective_coverage_patterns,
        explicit_coverage_patterns=bool(opts.coverage_patterns),
        func_to_req_ids=func_to_req_ids,
    )

    extra_diagnostics = (
        scan_result.diagnostics
        + attribution_result.diagnostics
        + junit_result.diagnostics
        + match_result.diagnostics
        + decision_result.diagnostics
        + attachment_result.diagnostics
        + locale_result.diagnostics
    )

    workspace_files = collect_workspace_files(
        root,
        model_files=extracted.model_files,
        decision_paths=config.decision_paths,
        attachment_paths=config.attachment_paths,
        exclude=config.exclude,
        scanned_files=scan_result.scanned_files,
        impl_links=scan_result.impl_links,
        test_cases=match_result.test_cases,
        decisions=decision_result.decisions,
        attachments_by_req=attachment_result.attachments_by_req,
        orphan_code_links=scan_result.orphan_code_links,
        code_attribution=attribution_result.payload,
        ignore_patterns=effective_attr_cfg.ignore,
        src_paths=effective_src_paths,
        non_executable_files=attribution_result.non_executable_files,
    )

    ir = build_ir(
        extracted,
        root,
        allow_unlinked=effective_allow_unlinked,
        impl_links=scan_result.impl_links,
        test_cases=match_result.test_cases,
        decisions=decision_result.decisions,
        attachments_by_req=attachment_result.attachments_by_req,
        orphan_code_links=scan_result.orphan_code_links,
        extra_diagnostics=extra_diagnostics,
        extra_structural_errors=match_result.structural_errors,
        provenance=provenance,
        localization=locale_result.localization,
        code_attribution=attribution_result.payload,
        workspace_files=workspace_files,
    )
    ir["workspace_root"] = resolve_effective_workspace_root(root, config, opts)
    if baseline_ir is not None:
        ir["diff"] = compute_semantic_diff(baseline_ir, ir)
        apply_baseline_regression_gate(ir, allow_regression=opts.allow_regression)

    schema_errors = validate_ir(ir)
    if schema_errors:
        joined = "; ".join(schema_errors)
        raise ValueError(f"Generated IR failed ir.schema.json validation: {joined}")

    return AnalysisResult(ir=ir, notices=notices)


class IRCacheService:
    """Thread-safe cache wrapping run_analysis for FastAPI /api/ir and /api/refresh."""

    def __init__(
        self,
        workspace_root: Path | str,
        config: SpurolabeConfig,
        options: AnalysisOptions | None = None,
    ) -> None:
        self._workspace_root = Path(workspace_root).resolve()
        self._config = config
        self._options = options or AnalysisOptions()
        self._lock = threading.Lock()
        self._cached_ir: dict[str, Any] | None = None
        self._last_notices: list[str] = []

    @property
    def workspace_root(self) -> Path:
        """Return the resolved local workspace root directory."""
        return self._workspace_root

    @property
    def config(self) -> SpurolabeConfig:
        """Return the active SpurolabeConfig backing this cache service."""
        return self._config

    @property
    def effective_workspace_root(self) -> str:
        """Return the configured workspace root string exposed by /api/health."""
        return resolve_effective_workspace_root(self._workspace_root, self._config, self._options)

    @property
    def last_notices(self) -> list[str]:
        """Return notices collected during the most recent analysis run."""
        with self._lock:
            return list(self._last_notices)

    def get_ir(self, *, refresh: bool = False) -> dict[str, Any]:
        """Return cached Common IR v0.2.0 JSON, running analysis on first call or refresh."""
        with self._lock:
            if self._cached_ir is None or refresh:
                result = run_analysis(self._workspace_root, self._config, self._options)
                self._cached_ir = result.ir
                self._last_notices = result.notices
            return self._cached_ir

    def refresh(self) -> dict[str, Any]:
        """Force re-analysis and update the cached IR payload."""
        return self.get_ir(refresh=True)
