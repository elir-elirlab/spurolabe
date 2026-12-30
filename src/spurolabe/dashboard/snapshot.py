"""Safe Common IR v0.2.0 injection into the single-file HTML snapshot template."""

from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path
from typing import Any

# Placeholder marker placed inside frontend/index.html <head>.
IR_SCRIPT_PLACEHOLDER = "<!-- __SPUROLABE_IR_SCRIPT__ -->"


def escape_json_for_inline_script(ir_dict: dict[str, Any]) -> str:
    """Serialize IR to JSON and escape sequences that can break inline HTML <script> tags.

    Replaces '</' with '<\\/' to prevent embedded '</script>' snippets from closing the
    script tag early, and escapes U+2028 / U+2029 line separators for JS safety.
    """
    raw_json = json.dumps(ir_dict, ensure_ascii=False)
    return raw_json.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def load_snapshot_template(template_path: Path | None = None) -> str:
    """Read the Vite singlefile snapshot HTML template text."""
    if template_path is not None:
        return template_path.read_text(encoding="utf-8")

    template_resource = files("spurolabe").joinpath("templates/snapshot/index.html")
    return template_resource.read_text(encoding="utf-8")


# @func FUNC-API-0002
def render_snapshot_html(
    ir_dict: dict[str, Any],
    template_path: Path | None = None,
) -> str:
    """Embed Common IR v0.2.0 JSON into the single-file HTML snapshot template."""
    template_html = load_snapshot_template(template_path)
    if IR_SCRIPT_PLACEHOLDER not in template_html:
        raise ValueError(
            f"Snapshot template does not contain expected placeholder: {IR_SCRIPT_PLACEHOLDER}"
        )

    escaped_json = escape_json_for_inline_script(ir_dict)
    inline_script = f"<script>window.__SPUROLABE_IR__ = {escaped_json};</script>"
    return template_html.replace(IR_SCRIPT_PLACEHOLDER, inline_script, 1)
