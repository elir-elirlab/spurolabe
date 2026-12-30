"""Managed workspace file synchronization, drift detection, and config key hints."""

from __future__ import annotations

import json
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal


class SkillTarget(StrEnum):
    """Supported Agent Skill installation directories for `spurolabe init` / `sync`."""

    agents = "agents"
    claude = "claude"
    codex = "codex"
    cursor = "cursor"
    none = "none"


# Root skill directory per --target where both `spurolabe/` and `spurolabe-import/` live.
SKILL_ROOT_DIRS: dict[SkillTarget, Path] = {
    SkillTarget.agents: Path(".agents/skills"),
    SkillTarget.claude: Path(".claude/skills"),
    SkillTarget.codex: Path(".codex/skills"),
    SkillTarget.cursor: Path(".cursor/skills"),
}

# Backwards-compatible mapping to the primary `spurolabe` skill directory per --target.
SKILL_TARGET_DIRS: dict[SkillTarget, Path] = {
    target_key: root_dir / "spurolabe" for target_key, root_dir in SKILL_ROOT_DIRS.items()
}

SKILL_REFERENCE_FILES: tuple[Path, ...] = (
    Path("references/modeling-rules.md"),
    Path("references/troubleshooting.md"),
)

SKILL_TEMPLATE_FILES: tuple[Path, ...] = (
    Path("SKILL.md"),
    *SKILL_REFERENCE_FILES,
)

# Backwards-compatible mapping to each target's entrypoint SKILL.md path.
SKILL_TARGET_PATHS: dict[SkillTarget, Path] = {
    target_key: base_dir / "SKILL.md" for target_key, base_dir in SKILL_TARGET_DIRS.items()
}

ManagedStatus = Literal["missing", "outdated", "up_to_date"]

REPORTS_GITIGNORE_CUSTOM_MARKER = "# --- custom rules below (preserved by spurolabe sync) ---"


@dataclass(slots=True)
class ManagedFileStatus:
    """Comparison result for a single tool-managed workspace file."""

    rel_path: str
    dest: Path
    expected_content: str
    status: ManagedStatus
    create_only: bool = False


@dataclass(slots=True)
class MissingConfigKey:
    """Recommended key present in the bundled config template but absent from user config."""

    key: str
    default_snippet: str


@dataclass(slots=True)
class WorkspaceSyncReport:
    """Snapshot of managed-file drift and missing config keys for a workspace."""

    workspace_root: Path
    targets: list[SkillTarget] = field(default_factory=list)
    files: list[ManagedFileStatus] = field(default_factory=list)
    missing_config_keys: list[MissingConfigKey] = field(default_factory=list)

    @property
    def pending_files(self) -> list[ManagedFileStatus]:
        """Return managed files that need creation or update."""
        return [item for item in self.files if item.status != "up_to_date"]

    @property
    def is_stale(self) -> bool:
        """Return True when any managed file differs or any recommended config key is missing."""
        return bool(self.pending_files or self.missing_config_keys)


def _normalize_newlines(text: str) -> str:
    """Normalize CRLF/CR line endings to LF so OS differences never cause false drift."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _resolve_expected_reports_gitignore(template_text: str, current_text: str | None) -> str:
    """Build expected reports/.gitignore preserving `!baseline.json` opt-in and custom rules."""
    norm_template = _normalize_newlines(template_text)
    if current_text is None:
        return norm_template

    norm_current = _normalize_newlines(current_text)
    current_lines = norm_current.splitlines()
    marker_idx = next(
        (
            idx
            for idx, line in enumerate(current_lines)
            if line.strip() == REPORTS_GITIGNORE_CUSTOM_MARKER
        ),
        None,
    )
    if marker_idx is not None:
        managed_lines = current_lines[:marker_idx]
        custom_lines = current_lines[marker_idx + 1 :]
    else:
        # Legacy or hand-edited file without marker: check whole file for baseline opt-in.
        managed_lines = current_lines
        custom_lines = []

    baseline_opted_in = any(line.strip() == "!baseline.json" for line in managed_lines)
    resolved_template_lines = [
        "!baseline.json" if baseline_opted_in and line.strip() == "# !baseline.json" else line
        for line in norm_template.splitlines()
    ]
    return "\n".join([*resolved_template_lines, *custom_lines]) + "\n"


def _format_toml_value(value: Any) -> str:
    """Format a primitive TOML default value (bool, int, float, str, list) as a valid literal."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_format_toml_value(item) for item in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def _collect_missing_keys(
    template_data: dict[str, Any],
    user_data: dict[str, Any],
    prefix: tuple[str, ...] = (),
) -> list[MissingConfigKey]:
    """Recursively find template config keys missing from a user's parsed TOML dict."""
    missing: list[MissingConfigKey] = []
    for key, default_value in template_data.items():
        path = (*prefix, key)
        dotted_key = ".".join(path)
        if key not in user_data:
            if isinstance(default_value, dict):
                # Emit each nested default key individually so users can copy it cleanly.
                missing.extend(_collect_missing_keys(default_value, {}, prefix=path))
            else:
                if prefix:
                    table_header = ".".join(prefix)
                    snippet = f"[{table_header}] {key} = {_format_toml_value(default_value)}"
                else:
                    snippet = f"{key} = {_format_toml_value(default_value)}"
                missing.append(MissingConfigKey(key=dotted_key, default_snippet=snippet))
        elif isinstance(default_value, dict):
            user_sub = user_data[key]
            if isinstance(user_sub, dict):
                missing.extend(_collect_missing_keys(default_value, user_sub, prefix=path))
    return missing


def build_skill_files(root: Path, target: SkillTarget) -> list[tuple[Path, str]]:
    """Build destination paths and expected contents for both bundled skills of a target."""
    if target == SkillTarget.none:
        return []

    template_pkg = files("spurolabe.templates.init")
    skills_root = SKILL_ROOT_DIRS[target]
    primary_skill_dir = skills_root / "spurolabe"
    import_skill_dir = skills_root / "spurolabe-import"

    planned: list[tuple[Path, str]] = []
    for rel_skill_path in SKILL_TEMPLATE_FILES:
        planned.append(
            (
                root / primary_skill_dir / rel_skill_path,
                template_pkg.joinpath(*rel_skill_path.parts).read_text(encoding="utf-8"),
            )
        )

    # Install `spurolabe-import` as an independent sibling skill sharing reference templates.
    planned.append(
        (
            root / import_skill_dir / "SKILL.md",
            template_pkg.joinpath("import_skill", "SKILL.md").read_text(encoding="utf-8"),
        )
    )
    for rel_ref_path in SKILL_REFERENCE_FILES:
        planned.append(
            (
                root / import_skill_dir / rel_ref_path,
                template_pkg.joinpath(*rel_ref_path.parts).read_text(encoding="utf-8"),
            )
        )
    return planned


def detect_installed_skill_targets(root: Path) -> list[SkillTarget]:
    """Detect all skill targets that already contain `spurolabe` or `spurolabe-import`."""
    detected: list[SkillTarget] = []
    for target, skills_root in SKILL_ROOT_DIRS.items():
        if (root / skills_root / "spurolabe").exists() or (
            root / skills_root / "spurolabe-import"
        ).exists():
            detected.append(target)
    return detected


def detect_missing_config_keys(root: Path) -> list[MissingConfigKey]:
    """Compare bundled config.toml defaults against the workspace's config.toml safely.

    Returns an empty list if the workspace config is absent or invalid TOML so
    non-blocking checks never crash on malformed user files.
    """
    config_path = root / ".spurolabe" / "config.toml"
    if not config_path.is_file():
        return []

    template_pkg = files("spurolabe.templates.init")
    try:
        template_data = tomllib.loads(
            template_pkg.joinpath("config.toml").read_text(encoding="utf-8")
        )
        user_data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return []

    return _collect_missing_keys(template_data, user_data)


def inspect_workspace_sync(
    workspace_root: Path | str,
    *,
    targets: Sequence[SkillTarget] | None = None,
) -> WorkspaceSyncReport:
    """Inspect managed workspace files and config keys without modifying any files."""
    root = Path(workspace_root).resolve()
    template_pkg = files("spurolabe.templates.init")

    if targets is None:
        resolved_targets = detect_installed_skill_targets(root)
    else:
        # Preserve caller order, deduplicate repeated flags, and ignore `none`.
        resolved_targets = []
        seen: set[SkillTarget] = set()
        for target in targets:
            if target == SkillTarget.none or target in seen:
                continue
            seen.add(target)
            resolved_targets.append(target)

    reports_gitignore_path = root / ".spurolabe" / "reports" / ".gitignore"
    planned: list[tuple[Path, str, bool]] = [
        (root / ".spurolabe" / "reports" / ".gitkeep", "", True),
        (
            reports_gitignore_path,
            template_pkg.joinpath("reports.gitignore").read_text(encoding="utf-8"),
            False,
        ),
    ]
    for target in resolved_targets:
        for dest, content in build_skill_files(root, target):
            planned.append((dest, content, False))

    file_statuses: list[ManagedFileStatus] = []
    for dest, expected_content, create_only in planned:
        rel_path = dest.relative_to(root).as_posix()
        if not dest.exists():
            status: ManagedStatus = "missing"
        elif create_only:
            status = "up_to_date"
        elif dest == reports_gitignore_path:
            current_text = dest.read_text(encoding="utf-8", errors="replace")
            expected_content = _resolve_expected_reports_gitignore(expected_content, current_text)
            norm_current = _normalize_newlines(current_text)
            if norm_current and not norm_current.endswith("\n"):
                norm_current += "\n"
            if norm_current == _normalize_newlines(expected_content):
                status = "up_to_date"
            else:
                status = "outdated"
        else:
            current_text = dest.read_text(encoding="utf-8", errors="replace")
            if _normalize_newlines(current_text) == _normalize_newlines(expected_content):
                status = "up_to_date"
            else:
                status = "outdated"
        file_statuses.append(
            ManagedFileStatus(
                rel_path=rel_path,
                dest=dest,
                expected_content=expected_content,
                status=status,
                create_only=create_only,
            )
        )

    return WorkspaceSyncReport(
        workspace_root=root,
        targets=resolved_targets,
        files=file_statuses,
        missing_config_keys=detect_missing_config_keys(root),
    )


# @func FUNC-CLI-0005
def apply_workspace_sync(
    workspace_root: Path | str,
    *,
    targets: Sequence[SkillTarget] | None = None,
    dry_run: bool = False,
) -> tuple[WorkspaceSyncReport, list[str]]:
    """Sync tool-managed workspace files while never touching user models, ADRs, or config.toml."""
    report = inspect_workspace_sync(workspace_root, targets=targets)
    lines: list[str] = []

    for item in report.files:
        if item.status == "up_to_date":
            lines.append(f"up-to-date   {item.rel_path}")
            continue

        if item.status == "missing":
            verb = "would create" if dry_run else "created"
        else:
            verb = "would update" if dry_run else "updated"

        if not dry_run:
            item.dest.parent.mkdir(parents=True, exist_ok=True)
            item.dest.write_text(item.expected_content, encoding="utf-8")

        lines.append(f"{verb:<12} {item.rel_path}")

    return report, lines


def format_stale_workspace_note(report: WorkspaceSyncReport) -> str | None:
    """Format a concise non-blocking CLI note when managed files or config keys are stale."""
    if not report.is_stale:
        return None

    parts: list[str] = []
    pending_count = len(report.pending_files)
    if pending_count > 0:
        parts.append(f"{pending_count} managed file(s) differ")

    missing_keys = report.missing_config_keys
    if missing_keys:
        key_names = ", ".join(item.key for item in missing_keys)
        parts.append(f"{len(missing_keys)} new config key(s): {key_names}")

    return f"Note: Workspace out of sync ({'; '.join(parts)}). Run 'spurolabe sync' to update."
