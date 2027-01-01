"""Typer CLI entry point for Spurolabe (init/sync/discover/check/export/impact/dashboard)."""

from __future__ import annotations

import copy
import json
import re
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import Annotated

import typer

from spurolabe import __version__
from spurolabe.config import (
    ConfigNotFoundError,
    ConfigValidationError,
    load_config,
    validate_locale_code,
)
from spurolabe.dashboard import StaticAssetsNotBuiltError, render_snapshot_html
from spurolabe.model import (
    BaselineLoadError,
    ImpactAnalysisError,
    OpenSysMLAdapter,
    OpenSysMLRuntimeError,
    analyze_git_impact,
    analyze_whatif_impact,
    build_starter_locale_yaml,
    compute_semantic_diff,
    count_inferred_elements,
    detect_project_layout,
    discover_project,
    format_discovery_summary,
    format_impact_summary,
    format_impact_tests_only,
    get_leaf_regressions,
    load_baseline_ir,
    load_ir_file,
    scan_decisions,
    sync_locale_files,
)
from spurolabe.server import serve_dashboard
from spurolabe.service import AnalysisOptions, resolve_baseline_path, run_analysis
from spurolabe.workspace_sync import (
    SkillTarget,
    apply_workspace_sync,
    build_skill_files,
    format_stale_workspace_note,
    inspect_workspace_sync,
)

app = typer.Typer(
    name="spurolabe",
    help="Know what your AI built.",
    no_args_is_help=True,
)
locale_app = typer.Typer(
    name="locale",
    help="Manage sidecar translation files for multilingual models.",
    no_args_is_help=True,
)
app.add_typer(locale_app, name="locale")


def _parse_locale_options(
    raw_values: list[str] | None,
    *,
    key: str,
    exclude_lang: str | None = None,
) -> list[str]:
    """Split comma-separated/repeated locale flags, validate, deduplicate, and exclude base."""
    if not raw_values:
        return []
    result: list[str] = []
    seen: set[str] = set()
    excluded = exclude_lang.strip().lower() if exclude_lang else None
    for raw in raw_values:
        for part in raw.split(","):
            token = part.strip()
            if not token:
                continue
            validated = validate_locale_code(token, key=key)
            lowered = validated.lower()
            if excluded and lowered == excluded:
                continue
            if lowered not in seen:
                seen.add(lowered)
                result.append(validated)
    return result


# @func FUNC-SYS-0001
def _version_callback(value: bool) -> None:
    """Print the CLI version string and exit immediately."""
    if value:
        typer.echo(f"spurolabe {__version__}")
        raise typer.Exit()


# @func FUNC-SYS-0001
@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show the Spurolabe version and exit.",
        ),
    ] = False,
) -> None:
    """Know what your AI built."""


class ExportFormat(StrEnum):
    """Supported output formats for `spurolabe export --format`."""

    html = "html"
    json = "json"


class DiscoverFormat(StrEnum):
    """Supported output formats for `spurolabe discover --format`."""

    json = "json"
    summary = "summary"


class ImpactFormat(StrEnum):
    """Supported output formats for `spurolabe impact --format`."""

    summary = "summary"
    json = "json"


class UnmodeledMode(StrEnum):
    """Supported bottom-up attribution modes for `spurolabe check --unmodeled-mode`."""

    off = "off"
    file = "file"
    reachability = "reachability"


class UnmodeledScope(StrEnum):
    """Supported scopes for `spurolabe check --unmodeled-scope`."""

    all = "all"
    changed = "changed"


def _resolve_workspace(workspace: Path | None) -> Path:
    """Resolve explicit --workspace path or default to the current working directory."""
    return (workspace or Path.cwd()).resolve()


def _write_template_file(dest: Path, content: str, *, force: bool, root: Path) -> str:
    """Write a starter file unless it exists and --force is not specified."""
    rel = dest.relative_to(root).as_posix()
    existed = dest.exists()
    if existed and not force:
        return f"skipped  {rel} (already exists; pass --force to overwrite)"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    verb = "overwritten" if existed else "created"
    return f"{verb:<11} {rel}"


def _emit_notices(notices: list[str]) -> None:
    """Print non-fatal service notices to stderr."""
    for notice in notices:
        typer.echo(notice, err=True)


def _fmt_delta(value: int) -> str:
    """Format an integer summary delta with an explicit '+' sign when positive."""
    return f"+{value}" if value > 0 else str(value)


def _format_next_step_hint(target: SkillTarget) -> str:
    """Return a target-specific onboarding hint shown after `spurolabe init` completes."""
    if target in (SkillTarget.claude, SkillTarget.cursor):
        return (
            "Next step (existing project): run `spurolabe discover --format summary` "
            "or ask your agent with `/spurolabe-import`."
        )
    if target == SkillTarget.codex:
        return (
            "Next step (existing project): run `spurolabe discover --format summary` "
            "or invoke `$spurolabe-import` in Codex CLI."
        )
    if target == SkillTarget.agents:
        return (
            "Next step (existing project): run `spurolabe discover --format summary` "
            "or invoke `spurolabe-import` "
            "(`/spurolabe-import` / `$spurolabe-import` / natural language)."
        )
    return (
        "Next step (existing project): run `spurolabe discover --format summary` "
        "to inspect detected layout."
    )


# @func FUNC-CLI-0001
@app.command()
def init(
    target: Annotated[
        SkillTarget,
        typer.Option(
            "--target",
            help=(
                "Where to install the bundled Agent Skills "
                "(agents, claude, codex, cursor, or none)."
            ),
        ),
    ] = SkillTarget.agents,
    lang: Annotated[
        str,
        typer.Option(
            "--lang",
            help="Natural language for SysML v2 model names and doc comments (e.g. en, ja).",
        ),
    ] = "en",
    locales: Annotated[
        list[str] | None,
        typer.Option(
            "--locales",
            help=(
                "Optional sidecar translation locale(s) for multilingual modeling "
                "(repeatable or comma-separated, e.g. --locales ja,es)."
            ),
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite existing starter files if present."),
    ] = False,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Initialize .spurolabe/ configuration, starter model, and Agent Skills."""
    normalized_lang = lang.strip()
    if not normalized_lang:
        typer.echo("Error: --lang must be a non-empty language code.", err=True)
        raise typer.Exit(code=1)

    try:
        normalized_locales = _parse_locale_options(
            locales,
            key="--locales",
            exclude_lang=normalized_lang,
        )
    except ConfigValidationError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    root = _resolve_workspace(workspace)
    template_pkg = files("spurolabe.templates.init")

    # Auto-detect existing source/test roots when present; empty workspaces fall back to src/tests.
    detected_layout = detect_project_layout(root)

    config_text = template_pkg.joinpath("config.toml").read_text(encoding="utf-8")
    # Update model_language, model_locales, and paths via JSON quoting for TOML safety.
    config_text = config_text.replace(
        'model_language = "en"',
        f"model_language = {json.dumps(normalized_lang)}",
        1,
    )
    if normalized_locales:
        config_text = config_text.replace(
            "model_locales = []",
            f"model_locales = {json.dumps(normalized_locales)}",
            1,
        )
    config_text = config_text.replace(
        'src_paths = ["src"]',
        f"src_paths = {json.dumps(detected_layout.src_paths)}",
        1,
    )
    config_text = re.sub(
        r"test_paths\s*=\s*\[.*?\]",
        f"test_paths = {json.dumps(detected_layout.test_paths)}",
        config_text,
        count=1,
        flags=re.DOTALL,
    )
    starter_model_name = (
        "system.ja.sysml" if normalized_lang.lower().startswith("ja") else "system.sysml"
    )

    planned_files: list[tuple[Path, str]] = [
        (
            root / ".spurolabe" / "config.toml",
            config_text,
        ),
        (
            root / ".spurolabe" / "model" / "system.sysml",
            template_pkg.joinpath(starter_model_name).read_text(encoding="utf-8"),
        ),
        (
            root / ".spurolabe" / "reports" / ".gitkeep",
            "",
        ),
        (
            root / ".spurolabe" / "reports" / ".gitignore",
            template_pkg.joinpath("reports.gitignore").read_text(encoding="utf-8"),
        ),
    ]
    for loc in normalized_locales:
        planned_files.append(
            (
                root / ".spurolabe" / "locales" / f"{loc}.yaml",
                build_starter_locale_yaml(
                    base_language=normalized_lang,
                    target_locale=loc,
                ),
            )
        )

    planned_files.extend(build_skill_files(root, target))

    typer.echo(f"Initializing spurolabe in {root}:")
    for dest, content in planned_files:
        typer.echo("  " + _write_template_file(dest, content, force=force, root=root))
    typer.echo(_format_next_step_hint(target))


# @func FUNC-CLI-0005
@app.command()
def sync(
    target: Annotated[
        list[SkillTarget] | None,
        typer.Option(
            "--target",
            help=(
                "Skill target(s) to sync (agents, claude, codex, cursor, or none). "
                "Omit to auto-detect installed skill directories."
            ),
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Preview managed file updates and new config keys without writing files.",
        ),
    ] = False,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Update workspace skills and managed files to match the installed Spurolabe version."""
    root = _resolve_workspace(workspace)
    config_path = root / ".spurolabe" / "config.toml"
    if not config_path.is_file():
        typer.echo(
            f"Error: Configuration file not found: {config_path}. Run 'spurolabe init' first.",
            err=True,
        )
        raise typer.Exit(code=1)

    report, lines = apply_workspace_sync(root, targets=target, dry_run=dry_run)
    header_suffix = " (dry-run)" if dry_run else ""
    typer.echo(f"Syncing spurolabe managed files in {root}{header_suffix}:")
    for line in lines:
        typer.echo(f"  {line}")

    if target is None and not report.targets:
        typer.echo(
            "Note: No installed Agent Skill directories detected "
            "(pass --target <agents|claude|codex|cursor> to install skills)."
        )

    if report.missing_config_keys:
        typer.echo(
            "New recommended config keys missing from .spurolabe/config.toml "
            "(not modified automatically):"
        )
        for item in report.missing_config_keys:
            typer.echo(f"  - {item.key}: {item.default_snippet}")


# @func FUNC-CLI-0002
@app.command()
def check(
    junit: Annotated[
        list[str] | None,
        typer.Option("--junit", help="JUnit XML path or glob pattern (repeatable)."),
    ] = None,
    baseline: Annotated[
        Path | None,
        typer.Option("--baseline", help="Previous Common IR JSON path for semantic diff."),
    ] = None,
    git_base: Annotated[
        str | None,
        typer.Option(
            "--git-base",
            help="Git ref (e.g. main, HEAD~1) to include committed changes in impact analysis.",
        ),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Fail CI gate when any leaf requirement is unlinked (require 100% coverage).",
        ),
    ] = False,
    allow_regression: Annotated[
        bool,
        typer.Option(
            "--allow-regression",
            help=(
                "Allow leaf requirement V&V regressions against --baseline "
                "without failing the CI gate."
            ),
        ),
    ] = False,
    unmodeled_mode: Annotated[
        UnmodeledMode | None,
        typer.Option(
            "--unmodeled-mode",
            help="Override code attribution mode: off, file, or reachability.",
        ),
    ] = None,
    unmodeled_scope: Annotated[
        UnmodeledScope | None,
        typer.Option(
            "--unmodeled-scope",
            help="Override code attribution scope: all or changed.",
        ),
    ] = None,
    fail_on_unmodeled: Annotated[
        bool,
        typer.Option(
            "--fail-on-unmodeled",
            help="Fail CI gate (exit 1) when unmodeled code findings are reported.",
        ),
    ] = False,
    coverage: Annotated[
        list[str] | None,
        typer.Option(
            "--coverage",
            help="Cobertura XML or LCOV path/glob pattern for dynamic coverage (repeatable).",
        ),
    ] = None,
    fail_on_uncovered: Annotated[
        bool,
        typer.Option(
            "--fail-on-uncovered",
            help="Fail CI gate (exit 1) when U4_UNCOVERED_BEHAVIOR findings are reported.",
        ),
    ] = False,
    src: Annotated[
        list[str] | None,
        typer.Option("--src", help="Override source scan root (repeatable)."),
    ] = None,
    tests: Annotated[
        list[str] | None,
        typer.Option("--tests", help="Override test scan root (repeatable)."),
    ] = None,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Analyze model/code/tests, print V&V summary, and exit with CI gate code."""
    root = _resolve_workspace(workspace)
    try:
        config = load_config(root)
        options = AnalysisOptions(
            strict=True if strict else None,
            allow_regression=allow_regression,
            unmodeled_mode=unmodeled_mode.value if unmodeled_mode is not None else None,
            unmodeled_scope=unmodeled_scope.value if unmodeled_scope is not None else None,
            fail_on_unmodeled=fail_on_unmodeled,
            fail_on_uncovered=fail_on_uncovered,
            coverage_patterns=tuple(coverage or ()),
            junit_patterns=tuple(junit or ()),
            baseline_path=baseline,
            git_base=git_base,
            src_paths=tuple(src or ()),
            test_paths=tuple(tests or ()),
        )
        result = run_analysis(root, config, options)
    except (
        BaselineLoadError,
        ConfigNotFoundError,
        ConfigValidationError,
        OpenSysMLRuntimeError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    _emit_notices(result.notices)

    ir = result.ir
    summary = ir["summary"]
    counts = summary["counts"]
    ci_gate = summary["ci_gate"]

    typer.echo(
        f"Status: {summary['overall_status'].upper()} (model_valid={summary['model_valid']})"
    )
    typer.echo(
        f"Leaf Requirements: {counts['leaf_requirements_total']} "
        f"(pass={counts['pass']}, warn={counts['warn']}, "
        f"fail={counts['fail']}, unlinked={counts['unlinked']})"
    )
    uc_part = (
        f"Use Cases: {counts['use_cases_total']} | " if counts.get("use_cases_total", 0) > 0 else ""
    )
    typer.echo(
        f"Functions: {counts['functions_total']} | "
        f"{uc_part}"
        f"Test Cases: {counts['test_cases_total']} | "
        f"Orphan Code Links: {counts['orphan_code_links']}"
    )
    non_locale_info_diags = [
        diag
        for diag in ir["diagnostics"]
        if not (diag.get("source") == "locale_scanner" and diag.get("severity") == "info")
        and not (
            diag.get("source") == "code_attribution"
            and diag.get("code")
            in (
                "U1_UNMODELED_FILE",
                "U2_UNMODELED_ENTRYPOINT",
                "U3_UNMODELED_FUNCTION",
                "U4_UNCOVERED_BEHAVIOR",
            )
        )
    ]
    typer.echo(
        f"Diagnostics: {len(non_locale_info_diags)} | "
        f"Structural Errors: {counts['structural_errors']}"
    )
    if non_locale_info_diags:
        for diag in non_locale_info_diags[:10]:
            loc = diag.get("location")
            loc_str = f" ({loc['file']}:{loc['line']})" if loc else ""
            typer.echo(f"  [{diag['severity'].upper()}] {diag['code']}: {diag['message']}{loc_str}")
        if len(non_locale_info_diags) > 10:
            typer.echo(f"  ... and {len(non_locale_info_diags) - 10} more diagnostics")

    code_attr = ir.get("code_attribution")
    if isinstance(code_attr, dict):
        ca_policy = code_attr["policy"]
        ca_metrics = code_attr["metrics"]
        ca_findings = code_attr["findings"]
        ca_ignored = code_attr["ignored"]
        unmodeled_findings = [
            item for item in ca_findings if item["code"] != "U4_UNCOVERED_BEHAVIOR"
        ]
        uncovered_findings = [
            item for item in ca_findings if item["code"] == "U4_UNCOVERED_BEHAVIOR"
        ]
        ratio_bps = int(round(ca_metrics["attribution_ratio"] * 10000))
        tenths = ratio_bps // 10
        if ca_metrics.get("unmodeled_symbols", 0) > 0 and tenths >= 1000:
            tenths = 999
        pct = tenths / 10.0
        n_entry = sum(1 for item in unmodeled_findings if item["code"] == "U2_UNMODELED_ENTRYPOINT")
        n_file = sum(1 for item in unmodeled_findings if item["code"] == "U1_UNMODELED_FILE")
        n_func = sum(1 for item in unmodeled_findings if item["code"] == "U3_UNMODELED_FUNCTION")
        typer.echo(
            f"Code Attribution (mode={ca_policy['mode']}, scope={ca_policy['scope']}): "
            f"{pct:.1f}% attributed "
            f"({n_entry} entrypoints, {n_file} files, {n_func} functions, "
            f"ignored={len(ca_ignored)})"
        )
        for item in unmodeled_findings[:10]:
            label = item["symbol"] or item["file"]
            typer.echo(f"  [{item['code']}] {label} ({item['file']}:{item['line']})")
        if len(unmodeled_findings) > 10:
            typer.echo(f"  ... and {len(unmodeled_findings) - 10} more unmodeled code finding(s)")
        dyn_cov = code_attr.get("dynamic_coverage")
        if isinstance(dyn_cov, dict) and dyn_cov.get("enabled"):
            cov_sum = dyn_cov.get("summary")
            if isinstance(cov_sum, dict):
                line_pct = cov_sum["line_rate"] * 100.0
                typer.echo(
                    f"Dynamic Coverage: {line_pct:.1f}% lines "
                    f"({cov_sum['lines_covered']}/{cov_sum['lines_total']}, "
                    f"uncovered_behaviors={cov_sum['uncovered_attributed_symbols']})"
                )
            for item in uncovered_findings[:10]:
                label = item["symbol"] or item["file"]
                dc = item.get("dynamic_coverage") or {}
                total_l = dc.get("total_lines", 0)
                typer.echo(
                    f"  [{item['code']}] {label} ({item['file']}:{item['line']}, 0/{total_l} lines)"
                )
            if len(uncovered_findings) > 10:
                typer.echo(
                    f"  ... and {len(uncovered_findings) - 10} more uncovered behavior finding(s)"
                )

    localization = ir.get("localization")
    if isinstance(localization, dict) and localization.get("locales"):
        typer.echo(f"Locales (base={localization['base_language']}):")
        label_map = {
            "L1_MISSING_TRANSLATION": "MISSING",
            "L2_ORPHAN_TRANSLATION": "ORPHAN",
            "L3_STALE_TRANSLATION": "STALE",
        }
        for loc_code, catalog in localization["locales"].items():
            stats = catalog["stats"]
            typer.echo(
                f"  {loc_code}: {stats['translated']}/{stats['total']} translated "
                f"(missing={stats['missing']}, stale={stats['stale']}, orphan={stats['orphan']})"
            )
            prefix = f"[{loc_code}] "
            loc_diags = [
                diag
                for diag in ir["diagnostics"]
                if diag.get("source") == "locale_scanner"
                and diag.get("severity") == "info"
                and str(diag.get("message", "")).startswith(prefix)
            ]
            for diag in loc_diags[:10]:
                tag = label_map.get(str(diag.get("code", "")), str(diag.get("code", "")))
                msg = str(diag.get("message", ""))[len(prefix) :]
                typer.echo(f"    - [{tag}] {msg}")
            if len(loc_diags) > 10:
                typer.echo(f"    ... and {len(loc_diags) - 10} more locale notice(s)")

    diff = ir.get("diff")
    if diff is not None:
        delta = diff["summary_delta"]
        reqs_diff = diff["requirements"]
        vv = diff["vv_transitions"]
        arch = diff["architecture"]
        beh = diff["behaviors"]
        typer.echo(f"Diff vs baseline ({diff['baseline_generated_at']}):")
        typer.echo(
            "  Leaf Delta: "
            f"total={_fmt_delta(delta['leaf_requirements_total'])}, "
            f"pass={_fmt_delta(delta['pass'])}, "
            f"warn={_fmt_delta(delta['warn'])}, "
            f"fail={_fmt_delta(delta['fail'])}, "
            f"unlinked={_fmt_delta(delta['unlinked'])}"
        )
        typer.echo(
            f"  Requirements: +{len(reqs_diff['added'])} / "
            f"-{len(reqs_diff['removed'])} / "
            f"~{len(reqs_diff['modified'])} modified"
        )
        uc_diff = diff.get("use_cases")
        if isinstance(uc_diff, dict) and (
            uc_diff.get("added") or uc_diff.get("removed") or uc_diff.get("modified")
        ):
            typer.echo(
                f"  Use Cases: +{len(uc_diff.get('added', []))} / "
                f"-{len(uc_diff.get('removed', []))} / "
                f"~{len(uc_diff.get('modified', []))} modified"
            )
        typer.echo(
            f"  V&V Transitions: {len(vv['regressions'])} regressions, "
            f"{len(vv['improvements'])} improvements"
        )
        for item in vv["regressions"]:
            typer.echo(
                f"    Regression: {item['req_id']} ({item['from_status']} -> {item['to_status']})"
            )
        for item in vv["improvements"]:
            typer.echo(
                f"    Improvement: {item['req_id']} ({item['from_status']} -> {item['to_status']})"
            )
        typer.echo(
            "  Structure: "
            f"nodes +{len(arch['added_nodes'])}/-{len(arch['removed_nodes'])}, "
            f"connections +{len(arch['added_connections'])}/-{len(arch['removed_connections'])}, "
            f"states +{len(beh['added_states'])}/-{len(beh['removed_states'])}, "
            f"transitions +{len(beh['added_transitions'])}/-{len(beh['removed_transitions'])}"
        )
        ca_diff = diff.get("code_attribution")
        if isinstance(ca_diff, dict):
            added_unc = ca_diff.get("added_uncovered") or []
            resolved_unc = ca_diff.get("resolved_uncovered") or []
            unc_suffix = (
                f", +{len(added_unc)}/-{len(resolved_unc)} uncovered"
                if (added_unc or resolved_unc)
                else ""
            )
            typer.echo(
                "  Code Attribution: "
                f"+{len(ca_diff['added_unmodeled'])}/-{len(ca_diff['resolved_unmodeled'])} "
                f"unmodeled, +{len(ca_diff['added_ignored'])} ignored overrides{unc_suffix}"
            )

    if ci_gate["passed"] and diff is not None and allow_regression:
        leaf_regressions = get_leaf_regressions(ir)
        if leaf_regressions:
            typer.echo(
                f"Note: {len(leaf_regressions)} leaf requirement V&V regression(s) "
                "allowed via --allow-regression."
            )

    if ci_gate["passed"] and counts["unlinked"] > 0:
        typer.echo(
            f"Note: {counts['unlinked']} unlinked leaf requirement(s) remaining "
            "(use --strict to require 100% verification coverage)."
        )

    inferred = count_inferred_elements(ir)
    if inferred["total"] > 0:
        uc_suffix = (
            f", use_cases={inferred['use_cases']}" if inferred.get("use_cases", 0) > 0 else ""
        )
        typer.echo(
            f"Note: {inferred['total']} AI-inferred item(s) awaiting human review "
            f"(reqs={inferred['requirements']}, features={inferred['functions']}, "
            f"components={inferred['components']}{uc_suffix})."
        )

    stale_note = format_stale_workspace_note(inspect_workspace_sync(root))
    if stale_note:
        typer.echo(stale_note)

    if ci_gate["blocking_reasons"]:
        typer.echo("Blocking reasons:")
        for reason in ci_gate["blocking_reasons"]:
            typer.echo(f"  - {reason}")

    raise typer.Exit(code=int(ci_gate["exit_code"]))


# @func FUNC-CLI-0003
@app.command()
def export(
    format: Annotated[
        ExportFormat,
        typer.Option("--format", "-f", help="Export format: html or json."),
    ],
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Destination file path."),
    ],
    junit: Annotated[
        list[str] | None,
        typer.Option("--junit", help="JUnit XML path or glob pattern (repeatable)."),
    ] = None,
    coverage: Annotated[
        list[str] | None,
        typer.Option(
            "--coverage",
            help="Cobertura XML or LCOV path/glob pattern for dynamic coverage (repeatable).",
        ),
    ] = None,
    baseline: Annotated[
        Path | None,
        typer.Option("--baseline", help="Previous Common IR JSON path for semantic diff."),
    ] = None,
    git_base: Annotated[
        str | None,
        typer.Option(
            "--git-base",
            help="Git ref (e.g. main, HEAD~1) to include committed changes in impact analysis.",
        ),
    ] = None,
    link_root: Annotated[
        str | None,
        typer.Option(
            "--link-root",
            help=(
                "Override workspace_root for editor links with a local path or explicit URI prefix "
                "(e.g. vscode://vscode-remote/wsl+Ubuntu/home/me/repo)."
            ),
        ),
    ] = None,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Export Common IR v0.2.0 as JSON or a standalone single-file HTML snapshot."""
    root = _resolve_workspace(workspace)
    try:
        config = load_config(root)
        options = AnalysisOptions(
            junit_patterns=tuple(junit or ()),
            coverage_patterns=tuple(coverage or ()),
            baseline_path=baseline,
            git_base=git_base,
            link_root=link_root,
        )
        result = run_analysis(root, config, options)
        rendered = (
            render_snapshot_html(result.ir)
            if format == ExportFormat.html
            else json.dumps(result.ir, indent=2, ensure_ascii=False) + "\n"
        )
    except (
        BaselineLoadError,
        ConfigNotFoundError,
        ConfigValidationError,
        OpenSysMLRuntimeError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    _emit_notices(result.notices)

    out_path = output if output.is_absolute() else root / output
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(rendered, encoding="utf-8")
    typer.echo(f"Exported {format.value} to {out_path}")


# @func FUNC-API-0001
@app.command()
def dashboard(
    port: Annotated[
        int | None,
        typer.Option("--port", help="Override local server port from .spurolabe/config.toml."),
    ] = None,
    no_open: Annotated[
        bool,
        typer.Option("--no-open", help="Do not automatically open the web browser."),
    ] = False,
    junit: Annotated[
        list[str] | None,
        typer.Option("--junit", help="JUnit XML path or glob pattern (repeatable)."),
    ] = None,
    coverage: Annotated[
        list[str] | None,
        typer.Option(
            "--coverage",
            help="Cobertura XML or LCOV path/glob pattern for dynamic coverage (repeatable).",
        ),
    ] = None,
    baseline: Annotated[
        Path | None,
        typer.Option("--baseline", help="Previous Common IR JSON path for semantic diff."),
    ] = None,
    git_base: Annotated[
        str | None,
        typer.Option(
            "--git-base",
            help="Git ref (e.g. main, HEAD~1) to include committed changes in impact analysis.",
        ),
    ] = None,
    link_root: Annotated[
        str | None,
        typer.Option(
            "--link-root",
            help=(
                "Override workspace_root for editor links with a local path or explicit URI prefix "
                "(e.g. vscode://vscode-remote/wsl+Ubuntu/home/me/repo)."
            ),
        ),
    ] = None,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Launch the localhost-only FastAPI web dashboard."""
    root = _resolve_workspace(workspace)
    try:
        config = load_config(root)
        options = AnalysisOptions(
            junit_patterns=tuple(junit or ()),
            coverage_patterns=tuple(coverage or ()),
            baseline_path=baseline,
            git_base=git_base,
            link_root=link_root,
        )
        serve_dashboard(
            root,
            config,
            options,
            port=port,
            open_browser=not no_open,
        )
    except (
        BaselineLoadError,
        ConfigNotFoundError,
        ConfigValidationError,
        OpenSysMLRuntimeError,
        StaticAssetsNotBuiltError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc


# @func FUNC-CLI-0004
@app.command()
def discover(
    scope: Annotated[
        list[str] | None,
        typer.Option(
            "--scope", help="Limit discovery to specific directory/file scope (repeatable)."
        ),
    ] = None,
    format: Annotated[
        DiscoverFormat,
        typer.Option("--format", "-f", help="Output format: json or summary."),
    ] = DiscoverFormat.json,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write discovery output to file instead of stdout."),
    ] = None,
    max_files: Annotated[
        int,
        typer.Option("--max-files", help="Maximum number of code/test files to detail in output."),
    ] = 200,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Scan an existing project's layout, docs, modules, tests, and existing tags."""
    root = _resolve_workspace(workspace)
    try:
        payload = discover_project(
            root,
            scopes=tuple(scope or ()),
            max_files=max_files,
        )
    except (
        ConfigValidationError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    rendered = (
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        if format == DiscoverFormat.json
        else format_discovery_summary(payload) + "\n"
    )

    if output is not None:
        out_path = output if output.is_absolute() else root / output
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        typer.echo(f"Wrote discovery {format.value} to {out_path}")
    else:
        typer.echo(rendered, nl=False)


# @func FUNC-CLI-0006
@app.command()
def impact(
    target: Annotated[
        list[str] | None,
        typer.Option(
            "--target",
            "-t",
            help=(
                "What-If target (REQ-*, FUNC-*, UC-*, or Component id/qname/name; "
                "optional requirement:/feature:/use_case:/component: prefix). Repeatable."
            ),
        ),
    ] = None,
    file: Annotated[
        list[str] | None,
        typer.Option(
            "--file",
            help="What-If hypothetical changed file path relative to workspace (repeatable).",
        ),
    ] = None,
    git_base: Annotated[
        str | None,
        typer.Option(
            "--git-base",
            help="Git ref (e.g. main, HEAD~1) to include committed changes (Git mode only).",
        ),
    ] = None,
    baseline: Annotated[
        Path | None,
        typer.Option(
            "--baseline",
            help="Previous Common IR JSON to include semantic model diff seeds (Git mode only).",
        ),
    ] = None,
    ir: Annotated[
        Path | None,
        typer.Option(
            "--ir",
            help="Pre-exported Common IR JSON path to skip OpenSysML re-analysis.",
        ),
    ] = None,
    format: Annotated[
        ImpactFormat,
        typer.Option("--format", "-f", help="Output format: summary or json."),
    ] = ImpactFormat.summary,
    tests_only: Annotated[
        bool,
        typer.Option(
            "--tests-only",
            help="Output only affected test file paths (one per line) for runner piping.",
        ),
    ] = False,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Write impact output to file instead of stdout."),
    ] = None,
    junit: Annotated[
        list[str] | None,
        typer.Option("--junit", help="JUnit XML path or glob pattern (repeatable)."),
    ] = None,
    src: Annotated[
        list[str] | None,
        typer.Option("--src", help="Override source scan root (repeatable)."),
    ] = None,
    tests: Annotated[
        list[str] | None,
        typer.Option("--tests", help="Override test scan root (repeatable)."),
    ] = None,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Analyze change impact from current Git changes or What-If targets/files."""
    root = _resolve_workspace(workspace)
    is_whatif = bool(target or file)

    if tests_only and format == ImpactFormat.json:
        typer.echo("Error: --tests-only cannot be combined with --format json.", err=True)
        raise typer.Exit(code=1)
    if is_whatif and git_base is not None:
        typer.echo(
            "Error: --git-base cannot be combined with --target or --file (What-If mode).",
            err=True,
        )
        raise typer.Exit(code=1)
    if is_whatif and baseline is not None:
        typer.echo(
            "Error: --baseline cannot be combined with --target or --file (What-If mode).",
            err=True,
        )
        raise typer.Exit(code=1)
    if ir is not None and (junit or src or tests or git_base is not None):
        typer.echo(
            "Error: --ir cannot be combined with --junit, --src, --tests, or --git-base.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        notices: list[str] = []
        if ir is not None:
            resolved_ir = resolve_baseline_path(root, ir)
            ir_data = load_ir_file(resolved_ir)
            if baseline is not None:
                resolved_baseline = resolve_baseline_path(root, baseline)
                baseline_ir = load_baseline_ir(resolved_baseline)
                ir_data = copy.deepcopy(ir_data)
                ir_data["diff"] = compute_semantic_diff(baseline_ir, ir_data)
            ir_source = "file"
        else:
            config = load_config(root)
            options = AnalysisOptions(
                junit_patterns=tuple(junit or ()),
                baseline_path=baseline,
                git_base=git_base,
                src_paths=tuple(src or ()),
                test_paths=tuple(tests or ()),
            )
            result = run_analysis(root, config, options)
            ir_data = result.ir
            ir_source = "live"
            notices = result.notices

        if is_whatif:
            report = analyze_whatif_impact(
                ir_data,
                targets=tuple(target or ()),
                simulated_files=tuple(file or ()),
                workspace_root=root,
                ir_source=ir_source,
            )
        else:
            report = analyze_git_impact(ir_data, ir_source=ir_source)
    except (
        BaselineLoadError,
        ConfigNotFoundError,
        ConfigValidationError,
        ImpactAnalysisError,
        OpenSysMLRuntimeError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    _emit_notices(notices)

    if tests_only:
        rendered = format_impact_tests_only(report)
    elif format == ImpactFormat.json:
        rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    else:
        rendered = format_impact_summary(report) + "\n"

    if output is not None:
        out_path = output if output.is_absolute() else root / output
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        label = "tests-only" if tests_only else format.value
        typer.echo(f"Wrote impact {label} to {out_path}")
    else:
        typer.echo(rendered, nl=False)


# @func FUNC-CLI-0007
@locale_app.command("sync")
def locale_sync(
    lang: Annotated[
        list[str] | None,
        typer.Option(
            "--lang",
            help=(
                "Locale code(s) to sync (repeatable or comma-separated). "
                "Defaults to model_locales in .spurolabe/config.toml."
            ),
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Preview locale YAML updates without writing files.",
        ),
    ] = False,
    prune: Annotated[
        bool,
        typer.Option(
            "--prune",
            help="Remove orphan translation keys no longer present in the model.",
        ),
    ] = False,
    workspace: Annotated[
        Path | None,
        typer.Option("--workspace", help="Target project root directory (defaults to CWD)."),
    ] = None,
) -> None:
    """Create or update sidecar translation YAML files for multilingual models."""
    root = _resolve_workspace(workspace)
    try:
        config = load_config(root)
        requested_locales = (
            _parse_locale_options(lang, key="--lang", exclude_lang=config.model_language)
            if lang
            else [
                code
                for code in config.model_locales
                if code.lower() != config.model_language.lower()
            ]
        )
        if not requested_locales:
            raise ValueError(
                "No model_locales configured in .spurolabe/config.toml "
                "(pass --lang <code> or set model_locales)."
            )
        extracted = OpenSysMLAdapter().extract(config.model_paths, root)
        decision_result = scan_decisions(
            root,
            decision_paths=config.decision_paths,
            exclude=config.exclude,
        )
        report = sync_locale_files(
            root,
            extracted,
            base_language=config.model_language,
            target_locales=requested_locales,
            locale_paths=config.locale_paths,
            dry_run=dry_run,
            prune=prune,
            decisions=decision_result.decisions,
        )
    except (
        ConfigNotFoundError,
        ConfigValidationError,
        OpenSysMLRuntimeError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    suffix = " (dry-run)" if report.dry_run else ""
    typer.echo(f"Syncing model locales (base={config.model_language}){suffix}:")
    for item in report.files:
        verb = item.action
        if report.dry_run and verb in ("created", "updated"):
            verb = "would create" if verb == "created" else "would update"
        typer.echo(
            f"  {verb:<12} {item.file} "
            f"(total={item.total}, added={item.added}, stale={item.stale}, "
            f"orphan={item.orphan}, pruned={item.pruned})"
        )
