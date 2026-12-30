"""Tests for `detect_project_layout`, `discover_project`, and `spurolabe discover` CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.model import (
    DISCOVER_SCHEMA_VERSION,
    detect_project_layout,
    discover_project,
)
from spurolabe.model.code_scanner import DEFAULT_TEST_PATH_GLOBS

runner = CliRunner()

FIXTURE_TASK_APP = Path(__file__).resolve().parent / "fixtures" / "task_app"


# @req REQ-CLI-0003
def test_detect_project_layout_fallback_and_polyglot_runners(tmp_path: Path) -> None:
    """Verify layout fallback for empty dirs and multi-runner detection for existing projects."""
    empty_layout = detect_project_layout(tmp_path)
    assert empty_layout.src_paths == ["src"]
    assert empty_layout.test_paths == ["tests", *DEFAULT_TEST_PATH_GLOBS]
    assert empty_layout.test_runners == []

    proj = tmp_path / "polyglot"
    (proj / "backend" / "src").mkdir(parents=True)
    (proj / "backend" / "src" / "server.py").write_text(
        "def serve():\n    pass\n", encoding="utf-8"
    )
    (proj / "backend" / "tests").mkdir(parents=True)
    (proj / "backend" / "tests" / "test_server.py").write_text(
        "def test_serve():\n    assert True\n", encoding="utf-8"
    )
    (proj / "frontend" / "src").mkdir(parents=True)
    (proj / "frontend" / "src" / "index.tsx").write_text(
        "export function main() { return 1; }\n", encoding="utf-8"
    )
    (proj / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths = ["backend/tests"]\n', encoding="utf-8"
    )
    (proj / "frontend" / "package.json").write_text(
        json.dumps({"devDependencies": {"vitest": "^2.0.0"}, "scripts": {"test": "vitest run"}}),
        encoding="utf-8",
    )

    layout = detect_project_layout(proj)
    assert layout.src_paths == ["backend/src", "frontend/src"]
    assert layout.test_paths == ["backend/tests", *DEFAULT_TEST_PATH_GLOBS]
    runner_names = {item["name"] for item in layout.test_runners}
    assert runner_names == {"pytest", "vitest"}
    runner_cmds = {item["name"]: item["junit_command"] for item in layout.test_runners}
    assert ".spurolabe/reports/junit/pytest.xml" in runner_cmds["pytest"]
    assert ".spurolabe/reports/junit/vitest.xml" in runner_cmds["vitest"]


# @req REQ-CLI-0003
def test_discover_project_on_task_app_fixture() -> None:
    """Verify discover_project inspects modules, tests, existing IDs, and tags on task_app."""
    payload = discover_project(FIXTURE_TASK_APP)
    assert payload["schema_version"] == DISCOVER_SCHEMA_VERSION
    assert payload["has_config"] is True
    assert payload["scale"]["recommended_strategy"] == "full"
    assert payload["scale"]["source_files"] >= 2
    assert payload["scale"]["test_files"] >= 2
    assert "python" in payload["languages"]
    assert "typescript" in payload["languages"]

    existing = payload["existing_spurolabe"]
    assert ".spurolabe/model/system.sysml" in existing["model_files"]
    assert len(existing["existing_func_ids"]) >= 1
    assert len(existing["existing_req_ids"]) >= 1
    assert len(existing["code_func_tags"]) >= 1
    assert len(existing["code_req_tags"]) >= 1

    module_paths = {mod["path"] for mod in payload["modules"]}
    assert "src/task_api.py" in module_paths
    assert "src/web_client.tsx" in module_paths
    test_paths = {test["path"] for test in payload["tests"]}
    assert "tests/test_task_api.py" in test_paths


# @req REQ-CLI-0003
def test_discover_project_without_config_with_docs_scope_and_truncation(tmp_path: Path) -> None:
    """Verify discovery works without config.toml and supports docs, --scope, and max_files."""
    (tmp_path / "README.md").write_text("# Sample App\n\nOverview.\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "spec.md").write_text("# Feature Spec\n\nDetails.\n", encoding="utf-8")
    (tmp_path / "app" / "auth").mkdir(parents=True)
    (tmp_path / "app" / "billing").mkdir(parents=True)
    (tmp_path / "app" / "auth" / "main.py").write_text(
        "# @func FUNC-AUTH-0001\ndef login():\n    return True\n", encoding="utf-8"
    )
    (tmp_path / "app" / "billing" / "invoice.py").write_text(
        "def create_invoice():\n    return 1\n", encoding="utf-8"
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_auth.py").write_text(
        "# @req REQ-AUTH-0001\ndef test_login():\n    assert True\n", encoding="utf-8"
    )

    full = discover_project(tmp_path)
    assert full["has_config"] is False
    assert full["configured_layout"]["src_paths"] == ["app"]
    doc_paths = {doc["path"] for doc in full["docs"]}
    assert {"README.md", "docs/spec.md"} <= doc_paths
    auth_mod = next(m for m in full["modules"] if m["path"] == "app/auth/main.py")
    assert "login" in auth_mod["symbols"]
    assert auth_mod["existing_func_tags"] == ["FUNC-AUTH-0001"]
    assert auth_mod["is_entrypoint_candidate"] is True

    scoped = discover_project(tmp_path, scopes=["app/billing"])
    assert [m["path"] for m in scoped["modules"]] == ["app/billing/invoice.py"]
    assert scoped["tests"] == []

    truncated = discover_project(tmp_path, max_files=2)
    assert truncated["truncated"]["files_truncated"] is True
    assert truncated["truncated"]["total_discovered_files"] == 3
    assert len(truncated["modules"]) + len(truncated["tests"]) == 2

    with pytest.raises(ValueError, match="does not exist"):
        discover_project(tmp_path, scopes=["nonexistent"])

    with pytest.raises(ValueError, match="inside workspace"):
        discover_project(tmp_path, scopes=["../outside"])


# @req REQ-CLI-0003
def test_cli_discover_json_summary_output_and_errors(tmp_path: Path) -> None:
    """Verify `spurolabe discover` CLI supports json, summary, output file, and errors."""
    json_res = runner.invoke(app, ["discover", "--workspace", str(FIXTURE_TASK_APP)])
    assert json_res.exit_code == 0, json_res.output
    parsed = json.loads(json_res.output)
    assert parsed["schema_version"] == DISCOVER_SCHEMA_VERSION

    summary_res = runner.invoke(
        app, ["discover", "--format", "summary", "--workspace", str(FIXTURE_TASK_APP)]
    )
    assert summary_res.exit_code == 0, summary_res.output
    assert "Scale: source=" in summary_res.output
    assert "recommended_strategy=full" in summary_res.output

    out_file = tmp_path / "out" / "discovery.json"
    file_res = runner.invoke(
        app,
        [
            "discover",
            "--workspace",
            str(FIXTURE_TASK_APP),
            "--scope",
            "src",
            "--output",
            str(out_file),
        ],
    )
    assert file_res.exit_code == 0, file_res.output
    assert out_file.is_file()
    file_payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert file_payload["scopes"] == ["src"]

    bad_max = runner.invoke(
        app,
        ["discover", "--max-files", "0", "--workspace", str(FIXTURE_TASK_APP)],
    )
    assert bad_max.exit_code == 1
