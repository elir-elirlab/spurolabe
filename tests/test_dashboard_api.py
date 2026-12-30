"""Tests for FastAPI dashboard endpoints, IR cache, static serving, and loopback guard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import spurolabe.service as service_mod
from spurolabe import __version__
from spurolabe.config import ConfigValidationError, DashboardConfig, load_config
from spurolabe.dashboard import StaticAssetsNotBuiltError, create_app
from spurolabe.model import validate_ir
from spurolabe.server import serve_dashboard
from spurolabe.service import AnalysisOptions

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"


# @req REQ-API-0001
def test_dashboard_api_health_ir_caching_refresh_and_static_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify /api/health, /api/ir cache + ?refresh=1, POST /api/refresh, and GET /."""
    call_count = 0
    original_run_analysis = service_mod.run_analysis

    def spy_run_analysis(*args: Any, **kwargs: Any) -> Any:
        nonlocal call_count
        call_count += 1
        return original_run_analysis(*args, **kwargs)

    monkeypatch.setattr(service_mod, "run_analysis", spy_run_analysis)
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)

    config = load_config(TASK_APP_ROOT)
    app = create_app(
        TASK_APP_ROOT,
        config,
        AnalysisOptions(link_root="/shared/repo/view"),
    )
    client = TestClient(app)

    # 1. /api/health returns version and effective workspace_root.
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json() == {
        "status": "ok",
        "version": __version__,
        "workspace_root": "/shared/repo/view",
        "wsl_distro": None,
    }
    assert call_count == 0

    # 2. First GET /api/ir triggers analysis once; second GET hits cache.
    first_ir_res = client.get("/api/ir")
    assert first_ir_res.status_code == 200
    first_ir = first_ir_res.json()
    assert validate_ir(first_ir) == []
    assert first_ir["workspace_root"] == "/shared/repo/view"
    assert call_count == 1

    second_ir_res = client.get("/api/ir")
    assert second_ir_res.status_code == 200
    assert call_count == 1

    # 3. GET /api/ir?refresh=1 and POST /api/refresh force re-analysis.
    forced_res = client.get("/api/ir?refresh=1")
    assert forced_res.status_code == 200
    assert call_count == 2

    post_res = client.post("/api/refresh")
    assert post_res.status_code == 200
    assert validate_ir(post_res.json()) == []
    assert call_count == 3

    # 4. GET / serves the built React static HTML without being shadowed.
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert '<div id="root"></div>' in root_res.text


def test_create_app_raises_when_static_assets_missing(tmp_path: Path) -> None:
    """Ensure missing frontend build output raises StaticAssetsNotBuiltError."""
    config = load_config(TASK_APP_ROOT)
    with pytest.raises(StaticAssetsNotBuiltError):
        create_app(TASK_APP_ROOT, config, static_dir=tmp_path / "missing_static")


# @req REQ-SEC-0001
def test_serve_dashboard_rejects_non_loopback_host() -> None:
    """Ensure serve_dashboard blocks non-loopback host bindings."""
    config = load_config(TASK_APP_ROOT)
    config.dashboard = DashboardConfig(host="0.0.0.0", port=8765)
    with pytest.raises(ConfigValidationError):
        serve_dashboard(TASK_APP_ROOT, config, open_browser=False)


# @req REQ-API-0001
def test_dashboard_api_health_reports_wsl_distro(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify /api/health exposes WSL_DISTRO_NAME for zero-config WSL2 editor deep links."""
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu-24.04")
    config = load_config(TASK_APP_ROOT)
    app = create_app(TASK_APP_ROOT, config)
    client = TestClient(app)

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["wsl_distro"] == "Ubuntu-24.04"


# @req REQ-API-0001
def test_dashboard_api_returns_400_with_detail_for_missing_baseline() -> None:
    """Return HTTP 400 with JSON detail (not 500) when --baseline file does not exist."""
    config = load_config(TASK_APP_ROOT)
    app = create_app(
        TASK_APP_ROOT,
        config,
        AnalysisOptions(baseline_path=Path("does-not-exist.json")),
    )
    client = TestClient(app)

    get_res = client.get("/api/ir")
    assert get_res.status_code == 400
    assert "does-not-exist.json" in get_res.json()["detail"]

    post_res = client.post("/api/refresh")
    assert post_res.status_code == 400
    assert "does-not-exist.json" in post_res.json()["detail"]


# @req REQ-API-0001
def test_dashboard_api_source_preview_and_guardrails(tmp_path: Path) -> None:
    """Verify GET /api/source returns full blocks with nosniff and enforces root bounds."""
    from spurolabe.config import SpurolabeConfig

    src_dir = tmp_path / "src"
    src_dir.mkdir()
    body = "\n".join(f"    step_{i} = {i}" for i in range(45))
    (src_dir / "workflow.py").write_text(f"def run() -> None:\n{body}\n", encoding="utf-8")
    (tmp_path / "secret.py").write_text("TOKEN = 'x'\n", encoding="utf-8")
    (tmp_path / ".spurolabe").mkdir()
    (tmp_path / ".spurolabe" / "config.toml").write_text("strict = false\n", encoding="utf-8")
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>ok</body></html>", encoding="utf-8")

    cfg = SpurolabeConfig(src_paths=["src"], test_paths=["tests"])
    client = TestClient(create_app(tmp_path, cfg, static_dir=static_dir))

    ok_res = client.get("/api/source", params={"path": "src/workflow.py", "line": 1})
    assert ok_res.status_code == 200
    assert ok_res.headers.get("x-content-type-options") == "nosniff"
    assert ok_res.headers.get("cache-control") == "no-store"
    payload = ok_res.json()
    assert payload["total_lines"] == 46
    assert payload["truncated"] is False
    assert "step_44 = 44" in payload["content"]

    assert client.get("/api/source", params={"path": "../secret.py", "line": 1}).status_code == 403
    assert (
        client.get("/api/source", params={"path": ".spurolabe/config.toml", "line": 1}).status_code
        == 403
    )
    assert (
        client.get("/api/source", params={"path": "src/missing.py", "line": 1}).status_code == 404
    )
    assert (
        client.get("/api/source", params={"path": "src/workflow.py", "line": 999}).status_code
        == 400
    )
