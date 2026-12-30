"""Tests for `spurolabe check` and `spurolabe export` CLI subcommands."""

from __future__ import annotations

import importlib.metadata
import json
import re
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

import spurolabe
from spurolabe import __version__
from spurolabe.cli import app
from spurolabe.model import validate_ir

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"
EXTERNAL_SCRIPT_RE = re.compile(r"<script\b[^>]*\bsrc\s*=", re.IGNORECASE)
EXTERNAL_STYLESHEET_RE = re.compile(
    r"<link\b[^>]*\brel\s*=\s*[\"']?stylesheet[\"']?[^>]*\bhref\s*=",
    re.IGNORECASE,
)

runner = CliRunner()


# @req REQ-CLI-0002
def test_cli_check_on_task_app_fixture() -> None:
    """Verify CI exit codes 0 (default allows unlinked) and 1 (--strict) on TaskApp fixture."""
    default_res = runner.invoke(app, ["check", "--workspace", str(TASK_APP_ROOT)])
    assert default_res.exit_code == 0, default_res.output
    assert "Leaf Requirements: 5" in default_res.output
    assert "Note: 1 unlinked leaf requirement(s) remaining" in default_res.output

    strict_res = runner.invoke(app, ["check", "--strict", "--workspace", str(TASK_APP_ROOT)])
    assert strict_res.exit_code == 1, strict_res.output
    assert "Leaf Requirements: 5" in strict_res.output
    assert "Blocking reasons:" in strict_res.output
    assert "--strict" in strict_res.output


# @req REQ-CLI-0002
def test_cli_export_json_and_html_snapshots(tmp_path: Path) -> None:
    """Verify `spurolabe export` writes valid JSON IR and standalone HTML snapshot."""
    json_out = tmp_path / "out" / "ir.json"
    json_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(json_out),
            "--link-root",
            "/custom/editor/root",
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert json_res.exit_code == 0, json_res.output
    ir = json.loads(json_out.read_text(encoding="utf-8"))
    assert validate_ir(ir) == []
    assert ir["workspace_root"] == "/custom/editor/root"

    html_out = tmp_path / "out" / "dashboard.html"
    html_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "html",
            "--output",
            str(html_out),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert html_res.exit_code == 0, html_res.output
    html = html_out.read_text(encoding="utf-8")
    assert "window.__SPUROLABE_IR__ = " in html
    assert "REQ-API-0002" in html
    assert not EXTERNAL_SCRIPT_RE.search(html)
    assert not EXTERNAL_STYLESHEET_RE.search(html)


def test_cli_junit_and_baseline_integration(tmp_path: Path) -> None:
    """Ensure --junit loads reports and --baseline produces a schema-valid diff or clean error."""
    baseline_out = tmp_path / "baseline.json"
    first = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(baseline_out),
            "--junit",
            ".spurolabe/reports/*.xml",
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert first.exit_code == 0, first.output
    assert "--junit parsing" not in first.output

    json_out = tmp_path / "ir_with_diff.json"
    second = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(json_out),
            "--junit",
            ".spurolabe/reports/*.xml",
            "--baseline",
            str(baseline_out),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert second.exit_code == 0, second.output
    assert "--baseline semantic diff" not in second.output
    exported = json.loads(json_out.read_text(encoding="utf-8"))
    assert validate_ir(exported) == []
    assert exported["summary"]["counts"]["test_cases_total"] == 4
    assert exported["diff"] is not None
    assert exported["diff"]["requirements"] == {"added": [], "removed": [], "modified": []}

    missing = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(tmp_path / "unused.json"),
            "--baseline",
            "missing_prev_ir.json",
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert missing.exit_code == 1
    assert "does not exist" in missing.output


def test_cli_check_without_init_exits_with_helpful_error(tmp_path: Path) -> None:
    """Verify `spurolabe check` fails cleanly when .spurolabe/config.toml is absent."""
    res = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert res.exit_code == 1
    assert "spurolabe init" in res.output


def test_cli_version_flags() -> None:
    """Verify --version and -V print the version string and lowercase -v is unbound."""
    expected = f"spurolabe {__version__}\n"

    long_res = runner.invoke(app, ["--version"])
    assert long_res.exit_code == 0, long_res.output
    assert long_res.output == expected

    short_res = runner.invoke(app, ["-V"])
    assert short_res.exit_code == 0, short_res.output
    assert short_res.output == expected

    lower_res = runner.invoke(app, ["-v"])
    assert lower_res.exit_code != 0

    help_res = runner.invoke(app, ["--help"])
    assert help_res.exit_code == 0, help_res.output
    # Rich/Typer splits ANSI styling across '--' and 'version' when color output is enabled in CI.
    plain_help = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", help_res.output)
    assert "--version" in plain_help
    assert "-V" in plain_help


def test_version_single_sourced_from_pyproject(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure __version__ matches pyproject.toml, metadata, and uninstalled fallback."""
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    expected_version = pyproject["project"]["version"]
    assert __version__ == expected_version
    assert importlib.metadata.version("spurolabe") == __version__

    def _raise_not_found(_name: str) -> str:
        raise importlib.metadata.PackageNotFoundError("spurolabe")

    monkeypatch.setattr(spurolabe, "_package_version", _raise_not_found)
    assert spurolabe._load_version() == expected_version
