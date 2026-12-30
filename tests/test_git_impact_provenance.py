"""Tests for Git changed-file provenance collection and --git-base CLI integration."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.model import validate_ir
from spurolabe.model.ir_builder import collect_git_changed_files, collect_provenance

runner = CliRunner()


def _git(repo: Path, *args: str) -> str:
    """Run a Git command inside a temporary test repository."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proc.stdout


def _init_git_repo(repo: Path) -> None:
    """Initialize a Git repository with local author settings for deterministic CI commits."""
    _git(repo, "init")
    _git(repo, "config", "user.name", "Spurolabe Test")
    _git(repo, "config", "user.email", "spurolabe-test@example.com")


# @req REQ-UI-0002
def test_collect_git_changed_files_handles_non_git_and_working_tree_variants(
    tmp_path: Path,
) -> None:
    """Collect staged, unstaged, untracked, and non-ASCII paths while handling non-Git dirs."""
    non_git = tmp_path / "plain_dir"
    non_git.mkdir()
    assert collect_git_changed_files(non_git) == []
    with pytest.raises(ValueError, match="Git repository"):
        collect_git_changed_files(non_git, git_base="HEAD")

    repo = tmp_path / "repo"
    repo.mkdir()
    _init_git_repo(repo)
    (repo / "src").mkdir()
    (repo / "src" / "tracked.py").write_text("v1 = 1\n", encoding="utf-8")
    (repo / "src" / "staged.py").write_text("s = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial")

    # Create unstaged, staged, untracked ASCII, and untracked Japanese file changes.
    (repo / "src" / "tracked.py").write_text("v1 = 2\n", encoding="utf-8")
    (repo / "src" / "staged.py").write_text("s = 2\n", encoding="utf-8")
    _git(repo, "add", "src/staged.py")
    (repo / "src" / "untracked.py").write_text("u = 1\n", encoding="utf-8")
    (repo / "src" / "日本語モジュール.py").write_text("j = 1\n", encoding="utf-8")

    changed = collect_git_changed_files(repo)
    assert changed == sorted(
        [
            "src/tracked.py",
            "src/staged.py",
            "src/untracked.py",
            "src/日本語モジュール.py",
        ]
    )


# @req REQ-UI-0002
def test_collect_git_base_diff_subdirectory_filter_and_cli_export(tmp_path: Path) -> None:
    """Support --git-base ref diffs, workspace scoping, invalid refs, and schema export."""
    repo = tmp_path / "mono"
    ws = repo / "apps" / "sample"
    (ws / ".spurolabe" / "model").mkdir(parents=True)
    (ws / ".spurolabe" / "reports").mkdir(parents=True)
    (ws / "src").mkdir()
    (ws / "tests").mkdir()
    (repo / "outside.txt").write_text("outside v1\n", encoding="utf-8")

    (ws / ".spurolabe" / "config.toml").write_text(
        'model_paths = [".spurolabe/model"]\nsrc_paths = ["src"]\ntest_paths = ["tests"]\n'
        'junit_xml = [".spurolabe/reports/*.xml"]\n',
        encoding="utf-8",
    )
    (ws / ".spurolabe" / "model" / "system.sysml").write_text(
        """
package MiniImpact {
    part def ApiDef {
        doc /* API component */
        perform action <'FUNC-API-0001'> handle {
            doc /* Handle request */
        }
    }
    part <'FUNC-SYS-0001'> sys : ApiDef {
        doc /* Root system */
    }
    requirement <'REQ-SYS-0001'> rootReq {
        doc /* Root req */
        requirement <'REQ-API-0001'> leafReq {
            doc /* Leaf req */
        }
    }
    allocate sys.handle to rootReq.leafReq;
}
""".strip(),
        encoding="utf-8",
    )
    (ws / "src" / "api.py").write_text(
        "# @func FUNC-API-0001\ndef handle():\n    return 1\n", encoding="utf-8"
    )
    (ws / "tests" / "test_api.py").write_text(
        "# @req REQ-API-0001\ndef test_handle():\n    assert True\n", encoding="utf-8"
    )

    _init_git_repo(repo)
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base commit")

    # Commit a change inside ws/src/api.py and outside the workspace root.
    (ws / "src" / "api.py").write_text(
        "# @func FUNC-API-0001\ndef handle():\n    return 2\n", encoding="utf-8"
    )
    (repo / "outside.txt").write_text("outside v2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "second commit")

    prov = collect_provenance(ws, git_base="HEAD~1")
    assert prov["git_base_ref"] == "HEAD~1"
    # Only workspace-relative paths inside `ws` should appear; outside.txt must be filtered out.
    assert prov["git_changed_files"] == ["src/api.py"]

    with pytest.raises(ValueError, match="Invalid --git-base"):
        collect_provenance(ws, git_base="nonexistent-branch-ref")

    out_json = tmp_path / "impact_ir.json"
    res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(out_json),
            "--git-base",
            "HEAD~1",
            "--workspace",
            str(ws),
        ],
    )
    assert res.exit_code == 0, res.output
    ir = json.loads(out_json.read_text(encoding="utf-8"))
    assert validate_ir(ir) == []
    assert ir["provenance"]["git_base_ref"] == "HEAD~1"
    assert ir["provenance"]["git_changed_files"] == ["src/api.py"]

    bad_res = runner.invoke(
        app,
        ["check", "--git-base", "nonexistent-branch-ref", "--workspace", str(ws)],
    )
    assert bad_res.exit_code == 1
    assert "Invalid --git-base" in bad_res.output
