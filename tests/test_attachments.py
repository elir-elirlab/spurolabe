"""Unit and integration tests for requirement attachments (@attach) and preview API."""

from __future__ import annotations

import textwrap
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import SpurolabeConfig, load_config
from spurolabe.dashboard.api import create_app
from spurolabe.model.attachment_scanner import (
    MAX_TEXT_PREVIEW_BYTES,
    classify_attachment,
    scan_requirement_attachments,
)
from spurolabe.model.opensysml_adapter import parse_attach_directives, parse_review_metadata
from spurolabe.service import run_analysis

runner = CliRunner()


def _make_dummy_static_dir(base: Path) -> Path:
    static_dir = base / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    (static_dir / "index.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
    return static_dir


# @req REQ-MOD-0006
def test_parse_attach_directives_and_review_marker_coexistence() -> None:
    """@attach lines are parsed with optional labels and stripped from requirement descriptions."""
    raw_doc = textwrap.dedent(
        """\
        [INFERRED: docs/spec.md:10] Reports semantic diff accurately.
        @attach REQ-MOD-0004/diff-sample.json Semantic Diff Sample
        @attach "shared/design note.md" Shared Design Note
        @attach REQ-MOD-0004/wireframe.png
        Keep this trailing explanation.
        """
    )
    review_status, inferred_source, without_marker = parse_review_metadata(raw_doc)
    directives, cleaned_desc = parse_attach_directives(without_marker)

    assert review_status == "inferred"
    assert inferred_source == "docs/spec.md:10"
    assert directives == [
        ("REQ-MOD-0004/diff-sample.json", "Semantic Diff Sample"),
        ("shared/design note.md", "Shared Design Note"),
        ("REQ-MOD-0004/wireframe.png", None),
    ]
    assert cleaned_desc == "Reports semantic diff accurately.\nKeep this trailing explanation."


# @req REQ-MOD-0006
def test_scan_requirement_attachments_validation_and_svg_safety(tmp_path: Path) -> None:
    """Scanner resolves valid/shared files, flags missing/outside paths, and treats .svg as text."""
    att_root = tmp_path / ".spurolabe" / "attachments"
    req_dir = att_root / "REQ-UI-0001"
    shared_dir = att_root / "shared"
    req_dir.mkdir(parents=True)
    shared_dir.mkdir(parents=True)

    (req_dir / "note.md").write_text("# Design\nHello", encoding="utf-8")
    (shared_dir / "diagram.svg").write_text(
        "<svg><script>alert(1)</script></svg>", encoding="utf-8"
    )
    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("top secret", encoding="utf-8")

    # Symlink escaping attachment_paths must be rejected as W_ATTACHMENT_OUTSIDE_ROOT.
    escape_link = req_dir / "escape.txt"
    escape_link.symlink_to(secret_file)

    assert classify_attachment(shared_dir / "diagram.svg") == ("text", "text/plain")

    requirements = [
        {
            "req_id": "REQ-UI-0001",
            "location": {
                "file": ".spurolabe/model/system.sysml",
                "line": 12,
                "column": None,
                "end_line": None,
                "end_column": None,
            },
            "_raw_attachments": [
                ("REQ-UI-0001/note.md", "Design Note"),
                (".spurolabe/attachments/shared/diagram.svg", "SVG Source"),
                ("REQ-UI-0001/missing.json", None),
                ("../../secret.txt", "Traversal"),
                ("REQ-UI-0001/escape.txt", "Symlink Escape"),
            ],
        }
    ]

    result = scan_requirement_attachments(tmp_path, requirements, [".spurolabe/attachments"])
    entries = result.attachments_by_req["REQ-UI-0001"]
    assert len(entries) == 5

    by_label = {e["label"]: e for e in entries}
    assert by_label["Design Note"]["kind"] == "markdown"
    assert by_label["Design Note"]["exists"] is True
    assert by_label["Design Note"]["path"] == ".spurolabe/attachments/REQ-UI-0001/note.md"

    assert by_label["SVG Source"]["kind"] == "text"
    assert by_label["SVG Source"]["media_type"] == "text/plain"
    assert by_label["SVG Source"]["exists"] is True

    assert by_label["missing.json"]["exists"] is False
    assert by_label["missing.json"]["size_bytes"] is None

    assert by_label["Traversal"]["exists"] is False
    assert by_label["Symlink Escape"]["exists"] is False

    codes = [d["code"] for d in result.diagnostics]
    assert codes == [
        "W_ATTACHMENT_MISSING",
        "W_ATTACHMENT_OUTSIDE_ROOT",
        "W_ATTACHMENT_OUTSIDE_ROOT",
    ]
    assert all(
        d["source"] == "attachment_scanner" and d["severity"] == "warning"
        for d in result.diagnostics
    )


# @req REQ-MOD-0006
def test_run_analysis_populates_requirement_attachments_e2e(tmp_path: Path) -> None:
    """run_analysis parses @attach directives, validates IR schema, and strips @attach lines."""
    model_dir = tmp_path / ".spurolabe" / "model"
    att_dir = tmp_path / ".spurolabe" / "attachments" / "REQ-UI-0001"
    model_dir.mkdir(parents=True)
    att_dir.mkdir(parents=True)
    (att_dir / "sample.json").write_text('{"ok": true}\n', encoding="utf-8")

    (model_dir / "system.sysml").write_text(
        textwrap.dedent(
            """\
            package AttachDemo {
                part def AppDef {
                    doc /* Demo app component. */
                    perform action <'FUNC-UI-0001'> renderView {
                        doc /* Renders dashboard. */
                    }
                }
                part <'FUNC-SYS-0001'> app : AppDef {
                    doc /* Root app. */
                }
                requirement <'REQ-SYS-0001'> rootReq {
                    doc /* Root requirement. */
                    requirement <'REQ-UI-0001'> uiReq {
                        doc /* Renders attachments cleanly.
                        @attach REQ-UI-0001/sample.json Sample JSON
                        */
                    }
                }
                allocate app.renderView to rootReq.uiReq;
            }
            """
        ),
        encoding="utf-8",
    )

    (tmp_path / ".spurolabe" / "config.toml").write_text(
        textwrap.dedent(
            """\
            model_paths = [".spurolabe/model"]
            attachment_paths = [".spurolabe/attachments"]
            src_paths = ["src"]
            test_paths = ["tests"]
            """
        ),
        encoding="utf-8",
    )

    cfg = load_config(tmp_path)
    ir = run_analysis(tmp_path, cfg).ir
    ui_req = next(r for r in ir["requirements"] if r["req_id"] == "REQ-UI-0001")
    assert ui_req["description"] == "Renders attachments cleanly."
    assert len(ui_req["attachments"]) == 1
    assert ui_req["attachments"][0]["label"] == "Sample JSON"
    assert ui_req["attachments"][0]["kind"] == "json"
    assert ui_req["attachments"][0]["exists"] is True
    assert "_raw_attachments" not in ui_req


# @req REQ-MOD-0006
def test_api_attachments_preview_security_and_truncation(tmp_path: Path) -> None:
    """GET /api/attachments serves previews with nosniff and blocks traversal/symlinks."""
    att_dir = tmp_path / ".spurolabe" / "attachments" / "REQ-UI-0001"
    att_dir.mkdir(parents=True)
    (att_dir / "note.md").write_text("# Spec\n\nBody text.", encoding="utf-8")
    (att_dir / "big.txt").write_text("A" * (MAX_TEXT_PREVIEW_BYTES + 250), encoding="utf-8")
    # Minimal valid 1x1 PNG bytes.
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00"
        b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    (att_dir / "shot.png").write_bytes(png_bytes)

    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    (att_dir / "symlink.txt").symlink_to(outside)

    cfg = SpurolabeConfig(attachment_paths=[".spurolabe/attachments"])
    client = TestClient(create_app(tmp_path, cfg, static_dir=_make_dummy_static_dir(tmp_path)))

    md_res = client.get(
        "/api/attachments", params={"path": ".spurolabe/attachments/REQ-UI-0001/note.md"}
    )
    assert md_res.status_code == 200
    assert md_res.headers.get("x-content-type-options") == "nosniff"
    md_json = md_res.json()
    assert md_json["kind"] == "markdown"
    assert md_json["truncated"] is False
    assert "# Spec" in md_json["content"]

    big_res = client.get(
        "/api/attachments", params={"path": ".spurolabe/attachments/REQ-UI-0001/big.txt"}
    )
    assert big_res.status_code == 200
    big_json = big_res.json()
    assert big_json["truncated"] is True
    assert len(big_json["content"]) == MAX_TEXT_PREVIEW_BYTES

    img_res = client.get(
        "/api/attachments", params={"path": ".spurolabe/attachments/REQ-UI-0001/shot.png"}
    )
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/png"
    assert img_res.headers.get("x-content-type-options") == "nosniff"
    assert img_res.content == png_bytes

    trav_res = client.get("/api/attachments", params={"path": "../../secret.txt"})
    assert trav_res.status_code == 403

    sym_res = client.get(
        "/api/attachments", params={"path": ".spurolabe/attachments/REQ-UI-0001/symlink.txt"}
    )
    assert sym_res.status_code == 403

    miss_res = client.get(
        "/api/attachments", params={"path": ".spurolabe/attachments/REQ-UI-0001/missing.md"}
    )
    assert miss_res.status_code == 404


# @req REQ-MOD-0006
def test_sync_reports_missing_attachment_paths_key(tmp_path: Path) -> None:
    """`spurolabe sync` notifies workspaces when attachment_paths is missing from config.toml."""
    init_res = runner.invoke(app, ["init", "--target", "agents", "--workspace", str(tmp_path)])
    assert init_res.exit_code == 0, init_res.output

    config_path = tmp_path / ".spurolabe" / "config.toml"
    full_cfg = config_path.read_text(encoding="utf-8")
    assert 'attachment_paths = [".spurolabe/attachments"]' in full_cfg

    reduced_cfg = full_cfg.replace('attachment_paths = [".spurolabe/attachments"]\n', "")
    config_path.write_text(reduced_cfg, encoding="utf-8")

    sync_res = runner.invoke(app, ["sync", "--workspace", str(tmp_path)])
    assert sync_res.exit_code == 0, sync_res.output
    assert 'attachment_paths: attachment_paths = [".spurolabe/attachments"]' in sync_res.output
