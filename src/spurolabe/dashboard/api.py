"""FastAPI application serving Common IR v0.2.0 endpoints and built React assets."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from spurolabe import __version__
from spurolabe.config import SpurolabeConfig
from spurolabe.model import BaselineLoadError, OpenSysMLRuntimeError
from spurolabe.model.attachment_scanner import read_attachment_preview
from spurolabe.model.code_scanner import read_source_block_preview
from spurolabe.service import AnalysisOptions, IRCacheService


class StaticAssetsNotBuiltError(FileNotFoundError):
    """Raised when the Vite-built frontend static directory is missing."""


def resolve_static_dir(static_dir: Path | None = None) -> Path:
    """Resolve and validate the built frontend static asset directory."""
    resolved = (
        Path(static_dir).resolve()
        if static_dir is not None
        else Path(__file__).resolve().parent / "static"
    )
    if not (resolved / "index.html").is_file():
        raise StaticAssetsNotBuiltError(
            f"Built dashboard static assets not found at '{resolved}'. "
            "Run 'npm --prefix frontend run build:all' first."
        )
    return resolved


# @func FUNC-API-0001
def create_app(
    workspace_root: Path | str,
    config: SpurolabeConfig,
    options: AnalysisOptions | None = None,
    *,
    static_dir: Path | None = None,
    cache_service: IRCacheService | None = None,
) -> FastAPI:
    """Create a FastAPI instance with /api/* endpoints and static React UI delivery."""
    resolved_static_dir = resolve_static_dir(static_dir)
    cache = cache_service or IRCacheService(workspace_root, config, options)

    app = FastAPI(title="Spurolabe Dashboard", version=__version__)

    # Register API endpoints BEFORE mounting StaticFiles at "/" so /api/* is never shadowed.
    @app.get("/api/health")
    def health() -> dict[str, str | None]:
        """Return server status, version, effective workspace root, and optional WSL distro."""
        wsl_distro = (os.environ.get("WSL_DISTRO_NAME") or "").strip() or None
        return {
            "status": "ok",
            "version": __version__,
            "workspace_root": cache.effective_workspace_root,
            "wsl_distro": wsl_distro,
        }

    @app.get("/api/ir", response_model=None)
    def get_ir(refresh: bool = False) -> dict[str, Any] | Response:
        """Return cached Common IR v0.2.0 JSON, or re-analyze when refresh=1."""
        try:
            return cache.get_ir(refresh=refresh)
        except OpenSysMLRuntimeError as exc:
            return JSONResponse(status_code=503, content={"detail": str(exc)})
        except (BaselineLoadError, ValueError) as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.post("/api/refresh", response_model=None)
    def refresh_ir() -> dict[str, Any] | Response:
        """Re-run model analysis and return the updated Common IR v0.2.0 JSON."""
        try:
            return cache.refresh()
        except OpenSysMLRuntimeError as exc:
            return JSONResponse(status_code=503, content={"detail": str(exc)})
        except (BaselineLoadError, ValueError) as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/api/attachments")
    def get_attachment(path: str = Query(..., min_length=1)) -> Response:
        """Serve a validated requirement attachment preview strictly inside attachment_paths."""
        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        }
        preview, status_code, error_message = read_attachment_preview(
            cache.workspace_root,
            path,
            cache.config.attachment_paths,
        )
        if preview is None:
            return JSONResponse(
                status_code=status_code,
                content={"error": error_message or "Attachment could not be read."},
                headers=security_headers,
            )
        if preview.kind == "image" and preview.raw_bytes is not None:
            return Response(
                content=preview.raw_bytes,
                media_type=preview.media_type,
                headers=security_headers,
            )
        return JSONResponse(
            status_code=200,
            content={
                "path": preview.path,
                "name": preview.name,
                "kind": preview.kind,
                "media_type": preview.media_type,
                "size_bytes": preview.size_bytes,
                "truncated": preview.truncated,
                "content": preview.content,
            },
            headers=security_headers,
        )

    @app.get("/api/source")
    def get_source_block(
        path: str = Query(..., min_length=1),
        line: int = Query(..., ge=1),
    ) -> Response:
        """Serve a validated full semantic source block strictly inside src_paths/test_paths."""
        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        }
        preview, status_code, error_message = read_source_block_preview(
            cache.workspace_root,
            path,
            line,
            src_paths=cache.config.src_paths,
            test_paths=cache.config.test_paths,
            exclude=cache.config.exclude,
        )
        if preview is None:
            return JSONResponse(
                status_code=status_code,
                content={"error": error_message or "Source block could not be read."},
                headers=security_headers,
            )
        return JSONResponse(
            status_code=200,
            content={
                "file": preview.file,
                "line": preview.line,
                "end_line": preview.end_line,
                "total_lines": preview.total_lines,
                "truncated": preview.truncated,
                "content": preview.content,
            },
            headers=security_headers,
        )

    # Mount the React + Vite static bundle last at root with SPA/index.html support.
    app.mount(
        "/",
        StaticFiles(directory=str(resolved_static_dir), html=True),
        name="dashboard-static",
    )
    return app
