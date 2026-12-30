"""Requirement attachment resolver and safe preview reader for @attach directives."""

from __future__ import annotations

import mimetypes
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Literal

AttachmentKind = Literal["markdown", "json", "text", "image", "other"]

MAX_TEXT_PREVIEW_BYTES = 100 * 1024
MAX_IMAGE_PREVIEW_BYTES = 10 * 1024 * 1024

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")

# SVG is intentionally classified as plain text so untrusted markup is never rendered as XML.
_TEXT_EXTENSIONS: dict[str, str] = {
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".toml": "application/toml",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".tsv": "text/tab-separated-values",
    ".xml": "application/xml",
    ".sql": "application/sql",
    ".sysml": "text/plain",
    ".py": "text/x-python",
    ".ts": "text/plain",
    ".tsx": "text/plain",
    ".js": "text/plain",
    ".jsx": "text/plain",
    ".css": "text/css",
    ".html": "text/plain",
    ".htm": "text/plain",
    ".ini": "text/plain",
    ".conf": "text/plain",
    ".log": "text/plain",
    ".svg": "text/plain",
}

_IMAGE_EXTENSIONS: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


@dataclass(slots=True)
class AttachmentScanResult:
    """Normalized RequirementAttachment metadata grouped by req_id plus non-fatal warnings."""

    attachments_by_req: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class AttachmentPreviewData:
    """Payload returned by read_attachment_preview for safe FastAPI delivery."""

    path: str
    name: str
    kind: AttachmentKind
    media_type: str
    size_bytes: int
    truncated: bool = False
    content: str | None = None
    raw_bytes: bytes | None = None


def classify_attachment(path: Path) -> tuple[AttachmentKind, str]:
    """Classify a file path into a safe preview kind and MIME type."""
    ext = path.suffix.lower()
    if ext in (".md", ".markdown"):
        return "markdown", "text/markdown"
    if ext == ".json":
        return "json", "application/json"
    if ext in _TEXT_EXTENSIONS:
        return "text", _TEXT_EXTENSIONS[ext]
    if ext in _IMAGE_EXTENSIONS:
        return "image", _IMAGE_EXTENSIONS[ext]
    guessed = mimetypes.guess_type(path.name)[0]
    return "other", guessed or "application/octet-stream"


def _diag(
    code: str,
    message: str,
    location: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build a non-fatal attachment_scanner warning diagnostic matching ir.schema.json."""
    return {
        "severity": "warning",
        "source": "attachment_scanner",
        "code": code,
        "message": message,
        "location": dict(location) if location is not None else None,
    }


def _normalize_raw_path(raw_path: str) -> str:
    """Normalize backslashes and leading './' without discarding traversal segments."""
    cleaned = raw_path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def resolve_attachment_roots(workspace_root: Path, attachment_paths: Sequence[str]) -> list[Path]:
    """Resolve configured attachment directories strictly inside workspace_root."""
    root = workspace_root.resolve()
    resolved_roots: list[Path] = []
    seen: set[Path] = set()
    for raw_root in attachment_paths:
        if not isinstance(raw_root, str) or not raw_root.strip():
            continue
        candidate = (root / raw_root.strip()).resolve()
        if not candidate.is_relative_to(root):
            continue
        if candidate not in seen:
            seen.add(candidate)
            resolved_roots.append(candidate)
    return resolved_roots


def _candidate_rel_to_roots(
    workspace_root: Path,
    allowed_roots: Sequence[Path],
    normalized: str,
) -> list[tuple[Path, Path]]:
    """Build (allowed_root, candidate_path) pairs for root-relative and repo-relative inputs."""
    root = workspace_root.resolve()
    pairs: list[tuple[Path, Path]] = []

    repo_candidate = root / normalized
    # Check if the caller supplied a repo-relative path pointing inside one of the attachment roots.
    for allowed in allowed_roots:
        try:
            allowed_rel = allowed.relative_to(root).as_posix().rstrip("/")
        except ValueError:
            continue
        if allowed_rel and (normalized == allowed_rel or normalized.startswith(f"{allowed_rel}/")):
            pairs.append((allowed, repo_candidate))

    # Also support root-relative paths such as 'REQ-MOD-0004/sample.json'.
    for allowed in allowed_roots:
        pair = (allowed, allowed / normalized)
        if pair not in pairs:
            pairs.append(pair)

    return pairs


def resolve_safe_attachment_path(
    workspace_root: Path,
    raw_path: str,
    attachment_paths: Sequence[str],
) -> tuple[Path | None, str, str | None]:
    """Resolve an attachment path strictly within configured attachment_paths.

    Returns (resolved_file_or_none, repo_relative_or_display_path, error_code_or_none).
    error_code is None when valid, 'W_ATTACHMENT_OUTSIDE_ROOT' when disallowed, or
    'W_ATTACHMENT_MISSING' when allowed but not an existing regular file.
    """
    root = workspace_root.resolve()
    normalized = _normalize_raw_path(raw_path)

    if (
        not normalized
        or "\x00" in normalized
        or normalized.startswith("/")
        or bool(_WINDOWS_DRIVE_RE.match(normalized))
    ):
        return None, normalized or raw_path, "W_ATTACHMENT_OUTSIDE_ROOT"

    allowed_roots = resolve_attachment_roots(root, attachment_paths)
    if not allowed_roots:
        return None, normalized, "W_ATTACHMENT_OUTSIDE_ROOT"

    candidates = _candidate_rel_to_roots(root, allowed_roots, normalized)

    first_valid_missing_rel: str | None = None
    saw_outside_escape = False

    for allowed_root, candidate in candidates:
        resolved = candidate.resolve()
        if not resolved.is_relative_to(allowed_root) or not resolved.is_relative_to(root):
            saw_outside_escape = True
            continue
        rel_posix = resolved.relative_to(root).as_posix()
        if resolved.is_file():
            return resolved, rel_posix, None
        if first_valid_missing_rel is None:
            first_valid_missing_rel = rel_posix

    if first_valid_missing_rel is not None and not saw_outside_escape:
        return None, first_valid_missing_rel, "W_ATTACHMENT_MISSING"

    # Reject traversal segments ('..') or symlinks escaping attachment_paths as outside root.
    if saw_outside_escape:
        return None, normalized, "W_ATTACHMENT_OUTSIDE_ROOT"

    default_rel = PurePosixPath(
        allowed_roots[0].relative_to(root).as_posix(), normalized
    ).as_posix()
    return None, default_rel, "W_ATTACHMENT_MISSING"


# @func FUNC-MOD-0009
def scan_requirement_attachments(
    workspace_root: Path | str,
    requirements: Sequence[dict[str, Any]],
    attachment_paths: Sequence[str],
    *,
    raw_attachments_by_req: Mapping[str, Sequence[tuple[str, str | None]]] | None = None,
) -> AttachmentScanResult:
    """Resolve @attach directives declared on requirements into IR metadata and diagnostics."""
    root = Path(workspace_root).resolve()
    attachments_by_req: dict[str, list[dict[str, Any]]] = {}
    diagnostics: list[dict[str, Any]] = []

    for req in requirements:
        req_id = str(req.get("req_id", ""))
        raw_items = (
            raw_attachments_by_req.get(req_id)
            if raw_attachments_by_req is not None
            else req.get("_raw_attachments")
        ) or []
        if not raw_items:
            continue

        location = req.get("location")
        entries: list[dict[str, Any]] = []
        seen_paths: set[str] = set()

        for raw_path, raw_label in raw_items:
            resolved_file, display_path, error_code = resolve_safe_attachment_path(
                root,
                str(raw_path),
                attachment_paths,
            )

            if display_path in seen_paths:
                continue
            seen_paths.add(display_path)

            file_name = PurePosixPath(display_path).name or str(raw_path)
            label = (
                str(raw_label).strip()
                if isinstance(raw_label, str) and raw_label.strip()
                else file_name
            )

            if error_code == "W_ATTACHMENT_OUTSIDE_ROOT":
                kind, media_type = classify_attachment(Path(file_name))
                entries.append(
                    {
                        "path": display_path,
                        "name": file_name,
                        "label": label,
                        "kind": kind,
                        "media_type": media_type,
                        "size_bytes": None,
                        "exists": False,
                    }
                )
                diagnostics.append(
                    _diag(
                        "W_ATTACHMENT_OUTSIDE_ROOT",
                        f"Requirement '{req_id}' attachment '{raw_path}' escapes "
                        "configured attachment_paths.",
                        location,
                    )
                )
                continue

            if error_code == "W_ATTACHMENT_MISSING" or resolved_file is None:
                kind, media_type = classify_attachment(Path(file_name))
                entries.append(
                    {
                        "path": display_path,
                        "name": file_name,
                        "label": label,
                        "kind": kind,
                        "media_type": media_type,
                        "size_bytes": None,
                        "exists": False,
                    }
                )
                diagnostics.append(
                    _diag(
                        "W_ATTACHMENT_MISSING",
                        f"Requirement '{req_id}' attachment '{display_path}' does not exist.",
                        location,
                    )
                )
                continue

            kind, media_type = classify_attachment(resolved_file)
            size_bytes = resolved_file.stat().st_size
            entries.append(
                {
                    "path": display_path,
                    "name": resolved_file.name,
                    "label": label,
                    "kind": kind,
                    "media_type": media_type,
                    "size_bytes": size_bytes,
                    "exists": True,
                }
            )

        if entries:
            attachments_by_req[req_id] = entries

    return AttachmentScanResult(attachments_by_req=attachments_by_req, diagnostics=diagnostics)


def read_attachment_preview(
    workspace_root: Path | str,
    raw_path: str,
    attachment_paths: Sequence[str],
) -> tuple[AttachmentPreviewData | None, int, str | None]:
    """Validate and read a bounded preview payload for GET /api/attachments.

    Returns (preview_or_none, http_status, error_message_or_none).
    """
    root = Path(workspace_root).resolve()
    resolved_file, display_path, error_code = resolve_safe_attachment_path(
        root,
        raw_path,
        attachment_paths,
    )
    if error_code == "W_ATTACHMENT_OUTSIDE_ROOT":
        return None, 403, f"Attachment path '{display_path}' is outside allowed attachment_paths."
    if error_code == "W_ATTACHMENT_MISSING" or resolved_file is None:
        return None, 404, f"Attachment '{display_path}' was not found."

    kind, media_type = classify_attachment(resolved_file)
    size_bytes = resolved_file.stat().st_size

    if kind == "image":
        if size_bytes > MAX_IMAGE_PREVIEW_BYTES:
            return (
                None,
                413,
                f"Image attachment exceeds {MAX_IMAGE_PREVIEW_BYTES} bytes preview limit.",
            )
        return (
            AttachmentPreviewData(
                path=display_path,
                name=resolved_file.name,
                kind=kind,
                media_type=media_type,
                size_bytes=size_bytes,
                raw_bytes=resolved_file.read_bytes(),
            ),
            200,
            None,
        )

    if kind in ("markdown", "json", "text"):
        with resolved_file.open("rb") as handle:
            raw_chunk = handle.read(MAX_TEXT_PREVIEW_BYTES + 1)
        truncated = len(raw_chunk) > MAX_TEXT_PREVIEW_BYTES
        if truncated:
            raw_chunk = raw_chunk[:MAX_TEXT_PREVIEW_BYTES]
        text = raw_chunk.decode("utf-8", errors="replace")
        return (
            AttachmentPreviewData(
                path=display_path,
                name=resolved_file.name,
                kind=kind,
                media_type=media_type,
                size_bytes=size_bytes,
                truncated=truncated,
                content=text,
            ),
            200,
            None,
        )

    return (
        AttachmentPreviewData(
            path=display_path,
            name=resolved_file.name,
            kind=kind,
            media_type=media_type,
            size_bytes=size_bytes,
            truncated=False,
            content=None,
        ),
        200,
        None,
    )
