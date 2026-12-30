"""Dashboard server and offline HTML snapshot utilities."""

from spurolabe.dashboard.api import StaticAssetsNotBuiltError, create_app, resolve_static_dir
from spurolabe.dashboard.snapshot import escape_json_for_inline_script, render_snapshot_html

__all__ = [
    "StaticAssetsNotBuiltError",
    "create_app",
    "escape_json_for_inline_script",
    "render_snapshot_html",
    "resolve_static_dir",
]
