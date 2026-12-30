"""Local-only uvicorn server runner for the Spurolabe web dashboard."""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path

import uvicorn

from spurolabe.config import ConfigValidationError, SpurolabeConfig, validate_loopback_host
from spurolabe.dashboard.api import create_app
from spurolabe.service import AnalysisOptions


# @func FUNC-API-0001
def serve_dashboard(
    workspace_root: Path | str,
    config: SpurolabeConfig,
    options: AnalysisOptions | None = None,
    *,
    port: int | None = None,
    open_browser: bool = True,
    static_dir: Path | None = None,
) -> None:
    """Validate loopback binding, build the FastAPI app, and run uvicorn."""
    host = validate_loopback_host(config.dashboard.host)
    resolved_port = port if port is not None else config.dashboard.port
    if (
        isinstance(resolved_port, bool)
        or not isinstance(resolved_port, int)
        or not (1 <= resolved_port <= 65535)
    ):
        raise ConfigValidationError("Dashboard port must be an integer between 1 and 65535.")

    app = create_app(workspace_root, config, options, static_dir=static_dir)

    display_host = f"[{host}]" if ":" in host else host
    url = f"http://{display_host}:{resolved_port}"

    timer: threading.Timer | None = None
    if open_browser:
        # Open the default browser shortly after uvicorn binds the local socket.
        timer = threading.Timer(0.8, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    try:
        uvicorn.run(app, host=host, port=resolved_port, log_level="info")
    finally:
        if timer is not None:
            timer.cancel()
