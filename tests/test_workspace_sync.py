"""Tests for `spurolabe sync`, config key hints, and non-blocking drift checks."""

from __future__ import annotations

import shutil
from pathlib import Path

from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.workspace_sync import (
    REPORTS_GITIGNORE_CUSTOM_MARKER,
    SKILL_ROOT_DIRS,
    SkillTarget,
    inspect_workspace_sync,
)

runner = CliRunner()


def _init_workspace(tmp_path: Path, target: str = "agents") -> None:
    """Scaffold a starter workspace with `spurolabe init` for sync testing."""
    res = runner.invoke(app, ["init", "--target", target, "--workspace", str(tmp_path)])
    assert res.exit_code == 0, res.output


# @req REQ-CLI-0004
def test_sync_auto_detects_multiple_targets_and_protects_user_assets(tmp_path: Path) -> None:
    """`sync` updates stale/legacy skills across targets without touching model, ADR, or config."""
    _init_workspace(tmp_path, target="agents")

    # Simulate a second installed target (claude) in legacy layout (missing spurolabe-import/).
    claude_primary = tmp_path / SKILL_ROOT_DIRS[SkillTarget.claude] / "spurolabe" / "SKILL.md"
    claude_primary.parent.mkdir(parents=True, exist_ok=True)
    claude_primary.write_text("old claude skill\n", encoding="utf-8")

    # Make managed files outdated in agents target and reports/.gitignore.
    agents_skill = tmp_path / SKILL_ROOT_DIRS[SkillTarget.agents] / "spurolabe" / "SKILL.md"
    agents_skill.write_text("outdated agents skill\n", encoding="utf-8")
    reports_gitignore = tmp_path / ".spurolabe" / "reports" / ".gitignore"
    reports_gitignore.write_text("# old gitignore\n", encoding="utf-8")

    # Customize user-owned assets that must NEVER be overwritten.
    model_path = tmp_path / ".spurolabe" / "model" / "system.sysml"
    custom_model = model_path.read_text(encoding="utf-8") + "\n// user customization\n"
    model_path.write_text(custom_model, encoding="utf-8")

    config_path = tmp_path / ".spurolabe" / "config.toml"
    custom_config = config_path.read_text(encoding="utf-8") + "\n# user comment\n"
    config_path.write_text(custom_config, encoding="utf-8")

    adr_path = tmp_path / ".spurolabe" / "docs" / "decisions" / "0001-keep.md"
    adr_path.parent.mkdir(parents=True, exist_ok=True)
    adr_text = "# Keep me\n"
    adr_path.write_text(adr_text, encoding="utf-8")

    # Remove agents spurolabe-import to confirm missing sibling skills get restored.
    shutil.rmtree(tmp_path / SKILL_ROOT_DIRS[SkillTarget.agents] / "spurolabe-import")

    sync_res = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_res.exit_code == 0, sync_res.output
    assert "updated      .agents/skills/spurolabe/SKILL.md" in sync_res.output
    assert "created      .agents/skills/spurolabe-import/SKILL.md" in sync_res.output
    assert "updated      .claude/skills/spurolabe/SKILL.md" in sync_res.output
    assert "created      .claude/skills/spurolabe-import/SKILL.md" in sync_res.output
    assert "updated      .spurolabe/reports/.gitignore" in sync_res.output

    # Verify user-owned files remain byte-for-byte untouched.
    assert model_path.read_text(encoding="utf-8") == custom_model
    assert config_path.read_text(encoding="utf-8") == custom_config
    assert adr_path.read_text(encoding="utf-8") == adr_text

    # Subsequent sync should report every managed file as up-to-date.
    second = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert second.exit_code == 0, second.output
    assert "updated" not in second.output
    assert "created" not in second.output
    assert "up-to-date" in second.output


# @req REQ-CLI-0004
def test_sync_dry_run_and_explicit_target_options(tmp_path: Path) -> None:
    """`--dry-run` previews without writing; `--target` installs or scopes sync explicitly."""
    _init_workspace(tmp_path, target="none")

    reports_gitignore = tmp_path / ".spurolabe" / "reports" / ".gitignore"
    reports_gitignore.write_text("stale\n", encoding="utf-8")

    # Missing config fails with exit code 1.
    empty_dir = tmp_path / "uninitialized"
    empty_dir.mkdir()
    missing_res = runner.invoke(app, ["sync", "--workspace", str(empty_dir)])
    assert missing_res.exit_code == 1
    assert "spurolabe init" in missing_res.output

    # Dry-run shows pending updates without mutating disk.
    dry_res = runner.invoke(
        app, ["sync", "--target", "cursor", "--dry-run", "--workspace", str(tmp_path)]
    )
    assert dry_res.exit_code == 0, dry_res.output
    assert "(dry-run)" in dry_res.output
    assert "would update .spurolabe/reports/.gitignore" in dry_res.output
    assert "would create .cursor/skills/spurolabe/SKILL.md" in dry_res.output
    assert reports_gitignore.read_text(encoding="utf-8") == "stale\n"
    assert not (tmp_path / ".cursor").exists()

    # `--target none` updates only reports/ and leaves skill dirs untouched.
    none_res = runner.invoke(app, ["sync", "--target", "none", "--workspace", str(tmp_path)])
    assert none_res.exit_code == 0, none_res.output
    assert "updated      .spurolabe/reports/.gitignore" in none_res.output
    assert not (tmp_path / ".cursor").exists()

    # Explicit `--target cursor` installs both bundled skills into .cursor/skills/.
    cursor_res = runner.invoke(app, ["sync", "--target", "cursor", "--workspace", str(tmp_path)])
    assert cursor_res.exit_code == 0, cursor_res.output
    assert (tmp_path / ".cursor" / "skills" / "spurolabe" / "SKILL.md").is_file()
    assert (tmp_path / ".cursor" / "skills" / "spurolabe-import" / "SKILL.md").is_file()


# @req REQ-CLI-0004
def test_sync_reports_missing_config_keys_without_modifying_config(tmp_path: Path) -> None:
    """New template keys missing from user config.toml are hinted with defaults, never edited."""
    _init_workspace(tmp_path, target="agents")
    config_path = tmp_path / ".spurolabe" / "config.toml"
    minimal_cfg = (
        'model_paths = [".spurolabe/model"]\n'
        'src_paths = ["src"]\n'
        'test_paths = ["tests"]\n'
        "[dashboard]\n"
        'host = "127.0.0.1"\n'
    )
    config_path.write_text(minimal_cfg, encoding="utf-8")

    res = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert res.exit_code == 0, res.output
    assert "New recommended config keys missing from .spurolabe/config.toml" in res.output
    assert 'decision_paths: decision_paths = [".spurolabe/docs/decisions"]' in res.output
    assert "dashboard.port: [dashboard] port = 8765" in res.output
    # Ensure config.toml was NOT modified.
    assert config_path.read_text(encoding="utf-8") == minimal_cfg


# @req REQ-CLI-0004
def test_check_emits_nonblocking_stale_workspace_note(tmp_path: Path) -> None:
    """`spurolabe check` prints a non-blocking sync hint when skills or config keys are stale."""
    _init_workspace(tmp_path, target="agents")

    # Freshly initialized workspace must NOT show any out-of-sync note.
    clean_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert clean_check.exit_code == 0, clean_check.output
    assert "Workspace out of sync" not in clean_check.output

    # Make one skill file stale and remove a config key; check still exits 0 and prints Note.
    skill_md = tmp_path / SKILL_ROOT_DIRS[SkillTarget.agents] / "spurolabe" / "SKILL.md"
    skill_md.write_text("stale content\n", encoding="utf-8")
    config_path = tmp_path / ".spurolabe" / "config.toml"
    full_cfg = config_path.read_text(encoding="utf-8")
    reduced_cfg = full_cfg.replace('decision_paths = [".spurolabe/docs/decisions"]\n', "")
    config_path.write_text(reduced_cfg, encoding="utf-8")

    stale_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert stale_check.exit_code == 0, stale_check.output
    assert "Note: Workspace out of sync" in stale_check.output
    assert "1 managed file(s) differ" in stale_check.output
    assert "decision_paths" in stale_check.output
    assert "spurolabe sync" in stale_check.output

    # Syncing resolves the managed file drift; restoring config key clears the entire note.
    sync_res = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_res.exit_code == 0, sync_res.output
    config_path.write_text(full_cfg, encoding="utf-8")

    fixed_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert fixed_check.exit_code == 0, fixed_check.output
    assert "Workspace out of sync" not in fixed_check.output


# @req REQ-CLI-0004
def test_reports_gitignore_preserves_baseline_opt_in_and_custom_rules(tmp_path: Path) -> None:
    """`!baseline.json` opt-in and rules below the custom marker stay synced and preserved."""
    _init_workspace(tmp_path, target="agents")
    gitignore_path = tmp_path / ".spurolabe" / "reports" / ".gitignore"
    template_text = gitignore_path.read_text(encoding="utf-8")
    assert REPORTS_GITIGNORE_CUSTOM_MARKER in template_text

    # 1. Uncommenting `!baseline.json` must not trigger drift in check or overwrite in sync.
    opted_in = template_text.replace("# !baseline.json", "!baseline.json")
    gitignore_path.write_text(opted_in, encoding="utf-8")
    assert inspect_workspace_sync(tmp_path).is_stale is False

    check_opt_in = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert check_opt_in.exit_code == 0, check_opt_in.output
    assert "Workspace out of sync" not in check_opt_in.output

    sync_opt_in = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_opt_in.exit_code == 0, sync_opt_in.output
    assert "up-to-date   .spurolabe/reports/.gitignore" in sync_opt_in.output
    assert "\n!baseline.json\n" in gitignore_path.read_text(encoding="utf-8")

    # 2. Custom rules below the marker line must not trigger drift or be removed by sync.
    custom_tail = "# Keep curated reports\n!custom-report.json\n!exports/*.html\n"
    with_custom = opted_in + custom_tail
    gitignore_path.write_text(with_custom, encoding="utf-8")
    assert inspect_workspace_sync(tmp_path).is_stale is False

    check_custom = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert check_custom.exit_code == 0, check_custom.output
    assert "Workspace out of sync" not in check_custom.output

    sync_custom = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_custom.exit_code == 0, sync_custom.output
    assert "up-to-date   .spurolabe/reports/.gitignore" in sync_custom.output
    assert gitignore_path.read_text(encoding="utf-8") == with_custom

    # 3. Missing final trailing newline must not trigger false drift.
    gitignore_path.write_text(with_custom.rstrip("\n"), encoding="utf-8")
    assert inspect_workspace_sync(tmp_path).is_stale is False

    # 4. Outdated managed header updates cleanly while preserving opt-in and custom rules.
    stale_with_custom = (
        "# old managed header\n"
        "*\n"
        "!.gitignore\n"
        "!.gitkeep\n"
        "!baseline.json\n"
        "\n"
        f"{REPORTS_GITIGNORE_CUSTOM_MARKER}\n"
        f"{custom_tail}"
    )
    gitignore_path.write_text(stale_with_custom, encoding="utf-8")
    stale_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert stale_check.exit_code == 0, stale_check.output
    assert "Note: Workspace out of sync" in stale_check.output
    assert "1 managed file(s) differ" in stale_check.output

    sync_merge = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_merge.exit_code == 0, sync_merge.output
    assert "updated      .spurolabe/reports/.gitignore" in sync_merge.output
    assert gitignore_path.read_text(encoding="utf-8") == with_custom

    after_merge_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert after_merge_check.exit_code == 0, after_merge_check.output
    assert "Workspace out of sync" not in after_merge_check.output

    # 5. Legacy file without marker migrates cleanly while keeping `!baseline.json` opt-in.
    legacy_opted_in = "# legacy header\n*\n!.gitignore\n!.gitkeep\n!baseline.json\n"
    gitignore_path.write_text(legacy_opted_in, encoding="utf-8")
    sync_legacy = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_legacy.exit_code == 0, sync_legacy.output
    assert "updated      .spurolabe/reports/.gitignore" in sync_legacy.output
    assert gitignore_path.read_text(encoding="utf-8") == opted_in

    after_legacy_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert after_legacy_check.exit_code == 0, after_legacy_check.output
    assert "Workspace out of sync" not in after_legacy_check.output
