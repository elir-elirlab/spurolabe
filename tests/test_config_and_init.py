"""Tests for configuration loading and `spurolabe init` scaffolding."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import ConfigNotFoundError, ConfigValidationError, load_config
from spurolabe.model import OpenSysMLAdapter, build_ir, validate_ir
from spurolabe.model.code_scanner import DEFAULT_TEST_PATH_GLOBS

runner = CliRunner()


# @req REQ-CLI-0001
@pytest.mark.parametrize(
    ("target", "expected_skills_root"),
    [
        ("agents", Path(".agents/skills")),
        ("claude", Path(".claude/skills")),
        ("codex", Path(".codex/skills")),
        ("cursor", Path(".cursor/skills")),
        ("none", None),
    ],
)
def test_init_targets_and_skill_placement(
    tmp_path: Path,
    target: str,
    expected_skills_root: Path | None,
) -> None:
    """Verify `spurolabe init` creates .spurolabe/ files and places both skills by target."""
    result = runner.invoke(app, ["init", "--target", target, "--workspace", str(tmp_path)])
    assert result.exit_code == 0, result.output

    assert (tmp_path / ".spurolabe" / "config.toml").is_file()
    assert (tmp_path / ".spurolabe" / "model" / "system.sysml").is_file()
    assert (tmp_path / ".spurolabe" / "reports" / ".gitkeep").is_file()
    assert (tmp_path / ".spurolabe" / "reports" / ".gitignore").is_file()

    if expected_skills_root is not None:
        for skill_name in ("spurolabe", "spurolabe-import"):
            skill_root = tmp_path / expected_skills_root / skill_name
            assert (skill_root / "SKILL.md").is_file()
            assert (skill_root / "references" / "modeling-rules.md").is_file()
            assert (skill_root / "references" / "troubleshooting.md").is_file()
    else:
        assert not (tmp_path / ".agents").exists()
        assert not (tmp_path / ".claude").exists()
        assert not (tmp_path / ".codex").exists()
        assert not (tmp_path / ".cursor").exists()


def test_init_protects_existing_files_unless_force(tmp_path: Path) -> None:
    """Ensure `spurolabe init` skips existing files unless --force is passed."""
    cfg_path = tmp_path / ".spurolabe" / "config.toml"
    cfg_path.parent.mkdir(parents=True)
    cfg_path.write_text("strict = true\n", encoding="utf-8")

    first = runner.invoke(app, ["init", "--target", "none", "--workspace", str(tmp_path)])
    assert first.exit_code == 0
    assert "skipped" in first.output
    assert cfg_path.read_text(encoding="utf-8") == "strict = true\n"

    second = runner.invoke(
        app, ["init", "--target", "none", "--force", "--workspace", str(tmp_path)]
    )
    assert second.exit_code == 0
    assert "overwritten" in second.output
    assert "model_paths" in cfg_path.read_text(encoding="utf-8")


def test_init_starter_model_runs_cleanly_through_check(tmp_path: Path) -> None:
    """Confirm starter system.sysml parses cleanly and exits 0 by default (1 under --strict)."""
    init_res = runner.invoke(app, ["init", "--workspace", str(tmp_path)])
    assert init_res.exit_code == 0, init_res.output

    default_check = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert default_check.exit_code == 0, default_check.output
    assert "Diagnostics: 0 | Structural Errors: 0" in default_check.output

    strict_check = runner.invoke(app, ["check", "--strict", "--workspace", str(tmp_path)])
    assert strict_check.exit_code == 1, strict_check.output
    assert "UNLINKED" in strict_check.output


# @req REQ-SEC-0001
def test_load_config_defaults_missing_and_non_loopback_rejection(tmp_path: Path) -> None:
    """Validate config loading, missing file error, and loopback-only host enforcement."""
    with pytest.raises(ConfigNotFoundError):
        load_config(tmp_path)

    default_cfg = load_config(tmp_path, require_file=False)
    assert default_cfg.dashboard.host == "127.0.0.1"
    assert default_cfg.dashboard.port == 8765
    assert default_cfg.model_language == "en"
    assert default_cfg.strict is False

    cfg_dir = tmp_path / ".spurolabe"
    cfg_dir.mkdir()
    (cfg_dir / "config.toml").write_text(
        'model_language = "   "\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigValidationError):
        load_config(tmp_path)

    (cfg_dir / "config.toml").write_text(
        '[dashboard]\nhost = "0.0.0.0"\nport = 8765\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigValidationError):
        load_config(tmp_path)


# @req REQ-CLI-0001
def test_init_lang_ja_generates_valid_japanese_starter_model(tmp_path: Path) -> None:
    """`spurolabe init --lang ja` scaffolds Japanese SysML names cleanly with 0 diagnostics."""
    init_res = runner.invoke(
        app, ["init", "--target", "agents", "--lang", "ja", "--workspace", str(tmp_path)]
    )
    assert init_res.exit_code == 0, init_res.output

    cfg = load_config(tmp_path)
    assert cfg.model_language == "ja"

    starter_sysml = (tmp_path / ".spurolabe" / "model" / "system.sysml").read_text(encoding="utf-8")
    assert "'スターターアプリ'" in starter_sysml

    chk_res = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert chk_res.exit_code == 0, chk_res.output
    assert "Diagnostics: 0 | Structural Errors: 0" in chk_res.output

    bad_lang = runner.invoke(
        app, ["init", "--lang", "   ", "--workspace", str(tmp_path / "bad_lang")]
    )
    assert bad_lang.exit_code == 1


# @req REQ-CLI-0001
def test_bundled_skill_structure_and_sysml_template_parses_cleanly(tmp_path: Path) -> None:
    """Verify bundled 3-file skill triggers, length guard, and 0-warning SysML template."""
    res = runner.invoke(app, ["init", "--target", "agents", "--workspace", str(tmp_path)])
    assert res.exit_code == 0, res.output

    skill_dir = tmp_path / ".agents" / "skills" / "spurolabe"
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert len(skill_text.splitlines()) <= 115
    assert "references/modeling-rules.md" in skill_text
    assert "references/troubleshooting.md" in skill_text
    assert "--baseline" in skill_text

    modeling_rules = (skill_dir / "references" / "modeling-rules.md").read_text(encoding="utf-8")
    assert "MR-01" in modeling_rules
    assert "MR-10" in modeling_rules
    assert "model_language" in modeling_rules
    troubleshooting = (skill_dir / "references" / "troubleshooting.md").read_text(encoding="utf-8")
    assert "M1_ID_ON_DEFINITION" in troubleshooting
    assert "M4_UNOWNED_FEATURE" in troubleshooting
    sysml_blocks = re.findall(r"```sysml\n(.*?)```", modeling_rules, flags=re.DOTALL)
    assert len(sysml_blocks) >= 1

    adapter = OpenSysMLAdapter()
    for idx, block in enumerate(sysml_blocks):
        sample_path = tmp_path / f"sample_{idx}.sysml"
        sample_path.write_text(block, encoding="utf-8")
        extracted = adapter.extract([sample_path], tmp_path)
        assert extracted.model_valid is True, extracted.diagnostics
        assert extracted.structural_errors == 0
        assert extracted.diagnostics == []

        ir = build_ir(extracted, tmp_path)
        assert validate_ir(ir) == []


# @req REQ-CLI-0001
# @req REQ-CLI-0003
def test_init_auto_detects_existing_layout_and_emits_target_hints(tmp_path: Path) -> None:
    """Verify `spurolabe init` populates detected roots and prints target-aware next steps."""
    # Empty directory falls back to default src/tests.
    empty_dir = tmp_path / "empty_ws"
    empty_dir.mkdir()
    empty_res = runner.invoke(app, ["init", "--target", "codex", "--workspace", str(empty_dir)])
    assert empty_res.exit_code == 0, empty_res.output
    empty_cfg = load_config(empty_dir)
    assert empty_cfg.src_paths == ["src"]
    assert empty_cfg.test_paths == ["tests", *DEFAULT_TEST_PATH_GLOBS]
    assert "$spurolabe-import" in empty_res.output

    # Non-default existing project layout gets detected into config.toml.
    existing_dir = tmp_path / "existing_ws"
    (existing_dir / "app").mkdir(parents=True)
    (existing_dir / "app" / "main.py").write_text("def run():\n    pass\n", encoding="utf-8")
    (existing_dir / "frontend" / "src").mkdir(parents=True)
    (existing_dir / "frontend" / "src" / "App.tsx").write_text(
        "export function App() { return null; }\n", encoding="utf-8"
    )
    (existing_dir / "__tests__").mkdir(parents=True)
    (existing_dir / "__tests__" / "app.test.ts").write_text(
        'it("works", () => {});\n', encoding="utf-8"
    )

    existing_res = runner.invoke(
        app, ["init", "--target", "cursor", "--workspace", str(existing_dir)]
    )
    assert existing_res.exit_code == 0, existing_res.output
    existing_cfg = load_config(existing_dir)
    assert existing_cfg.src_paths == ["app", "frontend/src"]
    assert existing_cfg.test_paths == ["__tests__", *DEFAULT_TEST_PATH_GLOBS]
    assert "/spurolabe-import" in existing_res.output


# @req REQ-CLI-0003
def test_bundled_import_skill_is_tool_agnostic_and_complete(tmp_path: Path) -> None:
    """Verify bundled spurolabe-import skill avoids tool macros and documents bootstrap workflow."""
    res = runner.invoke(app, ["init", "--target", "claude", "--workspace", str(tmp_path)])
    assert res.exit_code == 0, res.output

    import_skill = tmp_path / ".claude" / "skills" / "spurolabe-import"
    skill_text = (import_skill / "SKILL.md").read_text(encoding="utf-8")
    assert "name: spurolabe-import" in skill_text
    assert "$ARGUMENTS" not in skill_text
    assert "spurolabe discover" in skill_text
    assert "[INFERRED]" in skill_text
    assert "Stage 1" in skill_text
    assert "Stage 4" in skill_text
    assert "references/modeling-rules.md" in skill_text
    assert "references/troubleshooting.md" in skill_text
    assert (import_skill / "references" / "modeling-rules.md").is_file()
    assert (import_skill / "references" / "troubleshooting.md").is_file()


# @req REQ-CLI-0001
def test_init_generates_reports_gitignore_with_safe_whitelist_and_force_guard(
    tmp_path: Path,
) -> None:
    """Verify generated reports/.gitignore ignores transient outputs and respects --force."""
    gitignore_path = tmp_path / ".spurolabe" / "reports" / ".gitignore"

    init_res = runner.invoke(app, ["init", "--target", "none", "--workspace", str(tmp_path)])
    assert init_res.exit_code == 0, init_res.output
    assert gitignore_path.is_file()

    generated = gitignore_path.read_text(encoding="utf-8")
    assert "\n*\n" in generated
    assert "!.gitignore" in generated
    assert "!.gitkeep" in generated
    # Option A keeps baseline.json ignored by default to avoid leaking local workspace_root paths.
    assert "# !baseline.json" in generated

    # Confirm overwrite protection without --force and overwrite behavior with --force.
    gitignore_path.write_text("# custom\n", encoding="utf-8")
    skipped_res = runner.invoke(app, ["init", "--target", "none", "--workspace", str(tmp_path)])
    assert skipped_res.exit_code == 0, skipped_res.output
    assert "skipped" in skipped_res.output
    assert gitignore_path.read_text(encoding="utf-8") == "# custom\n"

    forced_res = runner.invoke(
        app, ["init", "--target", "none", "--force", "--workspace", str(tmp_path)]
    )
    assert forced_res.exit_code == 0, forced_res.output
    assert "overwritten" in forced_res.output
    assert gitignore_path.read_text(encoding="utf-8") == generated

    # Verify real git check-ignore semantics inside an isolated repository.
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True, text=True)
    for ignored_rel in (
        ".spurolabe/reports/pytest.xml",
        ".spurolabe/reports/dashboard.html",
        ".spurolabe/reports/tmp.json",
        ".spurolabe/reports/baseline.json",
        ".spurolabe/reports/sub/nested.xml",
    ):
        chk = subprocess.run(
            ["git", "check-ignore", "-q", ignored_rel],
            cwd=tmp_path,
            check=False,
        )
        assert chk.returncode == 0, f"Expected {ignored_rel} to be ignored by git"

    for tracked_rel in (
        ".spurolabe/reports/.gitignore",
        ".spurolabe/reports/.gitkeep",
    ):
        chk = subprocess.run(
            ["git", "check-ignore", "-q", tracked_rel],
            cwd=tmp_path,
            check=False,
        )
        assert chk.returncode == 1, f"Expected {tracked_rel} NOT to be ignored by git"

    # Uncommenting `!baseline.json` opts baseline snapshots back into Git tracking.
    gitignore_path.write_text(
        generated.replace("# !baseline.json", "!baseline.json"),
        encoding="utf-8",
    )
    opt_in_chk = subprocess.run(
        ["git", "check-ignore", "-q", ".spurolabe/reports/baseline.json"],
        cwd=tmp_path,
        check=False,
    )
    assert opt_in_chk.returncode == 1, "Expected baseline.json NOT to be ignored when opted in"


@pytest.mark.parametrize("raw_value", ["0", "-5", "true", '"40"'])
def test_load_config_rejects_invalid_max_snippet_lines(tmp_path: Path, raw_value: str) -> None:
    """Reject non-integer, boolean, or non-positive max_snippet_lines values."""
    cfg_dir = tmp_path / ".spurolabe"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "config.toml").write_text(f"max_snippet_lines = {raw_value}\n", encoding="utf-8")
    with pytest.raises(ConfigValidationError, match="max_snippet_lines"):
        load_config(tmp_path)


def test_load_config_accepts_custom_max_snippet_lines(tmp_path: Path) -> None:
    """Allow positive integer max_snippet_lines overrides in config.toml."""
    cfg_dir = tmp_path / ".spurolabe"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "config.toml").write_text("max_snippet_lines = 120\n", encoding="utf-8")
    assert load_config(tmp_path).max_snippet_lines == 120
