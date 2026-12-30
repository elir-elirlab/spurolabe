"""Tests for actionable OpenSysML runtime error classification, notices, CLI, and API."""

from __future__ import annotations

from pathlib import Path

import opensysml
import pytest
from fastapi.testclient import TestClient
from opensysml import binary as opensysml_binary
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import load_config
from spurolabe.dashboard import create_app
from spurolabe.model import (
    OpenSysMLAdapter,
    OpenSysMLRuntimeError,
    format_opensysml_runtime_error,
    maybe_notify_first_run_download,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"
runner = CliRunner()


# @req REQ-MOD-0007
def test_format_opensysml_runtime_error_categories() -> None:
    """Verify classification and OPENSYSML_BINARY hints across all 4 failure categories."""
    checksum_err = type("ChecksumMismatchError", (RuntimeError,), {})("sha256 mismatch")
    wrapped_verify = format_opensysml_runtime_error(checksum_err)
    assert wrapped_verify.category == "verification"
    assert "OPENSYSML_BINARY" in wrapped_verify.hint
    assert "proxy" in wrapped_verify.hint.lower()

    perm_err = PermissionError("Permission denied: '/Users/dev/.opensysml/bin'")
    wrapped_perm = format_opensysml_runtime_error(perm_err)
    assert wrapped_perm.category == "permissions"
    assert "~/.opensysml/bin/" in wrapped_perm.hint
    assert "OPENSYSML_BINARY" in wrapped_perm.hint

    wrapped_perm_custom = format_opensysml_runtime_error(
        perm_err, configured_binary="/opt/bin/sysml-grpc"
    )
    assert wrapped_perm_custom.category == "permissions"
    assert "/opt/bin/sysml-grpc" in wrapped_perm_custom.hint

    conn_err = ConnectionError("GitHub unreachable")
    wrapped_dl = format_opensysml_runtime_error(conn_err)
    assert wrapped_dl.category == "binary_download"
    assert "~59 MB" in wrapped_dl.hint
    assert "OPENSYSML_BINARY" in wrapped_dl.hint

    timeout_err = RuntimeError("service timed out")
    wrapped_startup = format_opensysml_runtime_error(timeout_err)
    assert wrapped_startup.category == "startup"
    assert "OPENSYSML_BINARY" in wrapped_startup.hint
    assert "timed out" in str(wrapped_startup)


# @req REQ-MOD-0007
def test_first_run_download_notice_emitted_only_when_binary_missing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Emit first-run notice to stderr only when no binary is cached, on PATH, or configured."""
    missing_bin = tmp_path / "sysml-grpc"
    monkeypatch.delenv("OPENSYSML_BINARY", raising=False)
    monkeypatch.setattr(opensysml_binary, "get_binary_path", lambda: str(missing_bin))
    monkeypatch.setattr(opensysml_binary, "binary_on_path", lambda: None)

    assert maybe_notify_first_run_download() is True
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "~59 MB" in captured.err

    # Cached binary -> silent.
    missing_bin.write_text("stub", encoding="utf-8")
    assert maybe_notify_first_run_download() is False
    assert capsys.readouterr().err == ""

    # Missing cache, but binary exists on PATH -> silent.
    missing_bin.unlink()
    monkeypatch.setattr(opensysml_binary, "binary_on_path", lambda: "/usr/local/bin/sysml-grpc")
    assert maybe_notify_first_run_download() is False
    assert capsys.readouterr().err == ""

    # Missing cache and PATH, but OPENSYSML_BINARY explicitly set -> silent.
    monkeypatch.setattr(opensysml_binary, "binary_on_path", lambda: None)
    monkeypatch.setenv("OPENSYSML_BINARY", "/custom/sysml-grpc")
    assert maybe_notify_first_run_download() is False
    assert capsys.readouterr().err == ""


# @req REQ-CLI-0002
def test_cli_check_and_export_render_clean_opensysml_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """CLI check/export must exit 1 with concise OPENSYSML_BINARY guidance and no traceback."""

    def _fail_connection(*_args: object, **_kwargs: object) -> object:
        raise ConnectionError("GitHub unreachable")

    monkeypatch.delenv("OPENSYSML_BINARY", raising=False)
    monkeypatch.setattr(opensysml, "Connection", _fail_connection)
    monkeypatch.setattr(opensysml_binary, "get_binary_path", lambda: str(tmp_path / "missing"))
    monkeypatch.setattr(opensysml_binary, "binary_on_path", lambda: None)

    check_res = runner.invoke(app, ["check", "--workspace", str(TASK_APP_ROOT)])
    assert check_res.exit_code == 1
    assert "Error: Failed to download or connect to the OpenSysML engine" in check_res.output
    assert "OPENSYSML_BINARY" in check_res.output
    assert "Traceback" not in check_res.output

    export_res = runner.invoke(
        app,
        [
            "export",
            "--format",
            "json",
            "--output",
            str(tmp_path / "out.json"),
            "--workspace",
            str(TASK_APP_ROOT),
        ],
    )
    assert export_res.exit_code == 1
    assert "Error: Failed to download or connect to the OpenSysML engine" in export_res.output
    assert "OPENSYSML_BINARY" in export_res.output
    assert "Traceback" not in export_res.output


# @req REQ-API-0001
def test_dashboard_api_returns_503_json_on_opensysml_runtime_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Live dashboard /api/ir and /api/refresh return 503 JSON detail on engine failure."""
    runtime_err = OpenSysMLRuntimeError(
        "Failed to start the OpenSysML engine (sysml-grpc): offline",
        category="binary_download",
        hint="Set OPENSYSML_BINARY=/path/to/sysml-grpc.",
    )

    def _fail_extract(*_args: object, **_kwargs: object) -> object:
        raise runtime_err

    monkeypatch.setattr(OpenSysMLAdapter, "extract", _fail_extract)

    config = load_config(TASK_APP_ROOT)
    fastapi_app = create_app(TASK_APP_ROOT, config)
    client = TestClient(fastapi_app)

    ir_res = client.get("/api/ir")
    assert ir_res.status_code == 503
    assert "OPENSYSML_BINARY" in ir_res.json()["detail"]

    refresh_res = client.post("/api/refresh")
    assert refresh_res.status_code == 503
    assert "OPENSYSML_BINARY" in refresh_res.json()["detail"]
