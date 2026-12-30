"""Spike 2 & integration tests: dual Vite builds and safe single-file HTML snapshot."""

from __future__ import annotations

import copy
import re
from pathlib import Path

from spurolabe.dashboard import escape_json_for_inline_script, render_snapshot_html
from spurolabe.model import OpenSysMLAdapter, build_ir

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = REPO_ROOT / "src" / "spurolabe" / "dashboard" / "static"
SNAPSHOT_DIR = REPO_ROOT / "src" / "spurolabe" / "templates" / "snapshot"
TASK_APP_ROOT = REPO_ROOT / "tests" / "fixtures" / "task_app"
TASK_APP_MODEL = TASK_APP_ROOT / ".spurolabe" / "model" / "system.sysml"

EXTERNAL_SCRIPT_RE = re.compile(r"<script\b[^>]*\bsrc\s*=", re.IGNORECASE)
EXTERNAL_STYLESHEET_RE = re.compile(
    r"<link\b[^>]*\brel\s*=\s*[\"']?stylesheet[\"']?[^>]*\bhref\s*=",
    re.IGNORECASE,
)


# @req REQ-COMP-0001
def test_spike2_static_and_snapshot_outputs_exist() -> None:
    """Confirm normal static build and single-file snapshot template both exist properly."""
    assert (STATIC_DIR / "index.html").is_file()
    assert (STATIC_DIR / "assets").is_dir()
    assert any((STATIC_DIR / "assets").glob("*.js"))
    assert any((STATIC_DIR / "assets").glob("*.css"))

    static_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert 'rel="icon"' in static_html
    assert "data:image/svg+xml," in static_html

    static_licenses = STATIC_DIR / "THIRD_PARTY_LICENSES.txt"
    root_licenses = REPO_ROOT / "THIRD_PARTY_LICENSES.txt"
    assert static_licenses.is_file()
    assert root_licenses.is_file()
    assert root_licenses.read_text(encoding="utf-8") == static_licenses.read_text(encoding="utf-8")

    js_files = list((STATIC_DIR / "assets").glob("*.js"))
    assert js_files
    for js_file in js_files:
        assert "THIRD_PARTY_LICENSES.txt" in js_file.read_text(encoding="utf-8")

    snapshot_files = list(SNAPSHOT_DIR.iterdir())
    assert snapshot_files == [SNAPSHOT_DIR / "index.html"]

    template_html = (SNAPSHOT_DIR / "index.html").read_text(encoding="utf-8")
    assert 'rel="icon"' in template_html
    assert "data:image/svg+xml," in template_html
    assert not EXTERNAL_SCRIPT_RE.search(template_html)
    assert not EXTERNAL_STYLESHEET_RE.search(template_html)
    assert "/favicon.svg" not in template_html
    assert "/icons.svg" not in template_html
    assert ".react-flow" in template_html
    assert "THIRD-PARTY LICENSES" in template_html
    assert "Copyright" in template_html
    assert "Permission is hereby granted" in template_html
    assert "Permission to use, copy, modify" in template_html
    assert "Redistribution and use in source and binary forms" in template_html


# @req REQ-API-0001
def test_spike_end_to_end_snapshot_export_with_real_ir() -> None:
    """Inject Spike 1 IR into Spike 2 single-file HTML and verify self-containment."""
    adapter = OpenSysMLAdapter()
    extracted = adapter.extract([TASK_APP_MODEL], TASK_APP_ROOT)
    ir = build_ir(extracted, TASK_APP_ROOT, allow_unlinked=True)

    html = render_snapshot_html(ir)
    assert "<!-- __SPUROLABE_IR_SCRIPT__ -->" not in html
    assert "window.__SPUROLABE_IR__ = " in html
    assert "REQ-API-0002" in html
    assert "TaskApp::taskApp::webClient" in html
    assert "THIRD-PARTY LICENSES" in html
    assert not EXTERNAL_SCRIPT_RE.search(html)
    assert not EXTERNAL_STYLESHEET_RE.search(html)


# @req REQ-SEC-0002
def test_snapshot_html_escapes_script_closing_and_line_separators() -> None:
    """Prevent embedded '</script>' or U+2028/U+2029 from breaking HTML or JS."""
    adapter = OpenSysMLAdapter()
    extracted = adapter.extract([TASK_APP_MODEL], TASK_APP_ROOT)
    ir = build_ir(extracted, TASK_APP_ROOT, allow_unlinked=True)

    payload_ir = copy.deepcopy(ir)
    payload_ir["requirements"][0]["description"] = (
        "Injected </script><script>alert(1)</script> line\u2028sep\u2029end"
    )

    escaped = escape_json_for_inline_script(payload_ir)
    assert "</script>" not in escaped
    assert "<\\/script>" in escaped
    assert "\u2028" not in escaped
    assert "\u2029" not in escaped
    assert "\\u2028" in escaped
    assert "\\u2029" in escaped

    html = render_snapshot_html(payload_ir)
    # Count literal '</script>' occurrences inside the injected IR script block.
    marker = "window.__SPUROLABE_IR__ = "
    start_idx = html.index(marker)
    end_idx = html.index("</script>", start_idx)
    injected_slice = html[start_idx:end_idx]
    assert "alert(1)" in injected_slice
    assert "<\\/script>" in injected_slice
