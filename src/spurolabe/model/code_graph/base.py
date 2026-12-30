"""Shared extractor protocol, inline directive parser, and fallback extractor."""

from __future__ import annotations

import re
from typing import Any, Protocol

from spurolabe.model.code_graph.types import FileSymbolGraph, SymbolNode
from spurolabe.model.code_scanner import TAG_PATTERN, is_comment_line

# Match audited inline ignore tags:
#   @spurolabe-ignore: <reason>
#   @spurolabe-ignore-file: <reason>
# Reason after ':' is optional in regex so blank overrides trigger U0_IGNORE_MISSING_REASON.
IGNORE_DIRECTIVE_RE = re.compile(
    r"@spurolabe-ignore(-file)?(?:\s*:\s*(.*))?$",
    re.IGNORECASE,
)
_FUNC_TAG_RE = re.compile(r"@func\s+(FUNC-[A-Z][A-Z0-9]{1,7}-\d{4,})\b")

# Common comment prefixes stripped before checking directive payloads.
_BLOCK_COMMENT_WRAP_RE = re.compile(r"^\s*(?:/\*+|\*+/?|//+|#+)\s?")
_TRAILING_BLOCK_CLOSE_RE = re.compile(r"\s*\*+/\s*$")


class LanguageExtractor(Protocol):
    """Interface implemented by every Tree-sitter or fallback language extractor."""

    extensions: frozenset[str]
    language: str

    def extract_file(self, rel_posix: str, raw_text: str) -> FileSymbolGraph:
        """Parse one UTF-8 source file into a normalized FileSymbolGraph."""
        ...


def make_diagnostic(
    *,
    code: str,
    message: str,
    rel_posix: str,
    line: int,
    severity: str = "warning",
) -> dict[str, Any]:
    """Create a schema-compliant IR Diagnostic originating from code_attribution."""
    return {
        "severity": severity,
        "source": "code_attribution",
        "code": code,
        "message": message,
        "location": {
            "file": rel_posix,
            "line": max(1, line),
            "column": None,
            "end_line": None,
            "end_column": None,
        },
    }


def strip_comment_markers(text: str) -> str:
    """Strip leading/trailing single-line or block comment delimiters from one line."""
    cleaned = _BLOCK_COMMENT_WRAP_RE.sub("", text.strip())
    cleaned = _TRAILING_BLOCK_CLOSE_RE.sub("", cleaned)
    return cleaned.strip()


def node_text(source_bytes: bytes, node: Any) -> str:
    """Decode the UTF-8 source text spanned by a Tree-sitter node."""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def collect_leading_directives(
    lines: list[str],
    target_line_1based: int,
    *,
    rel_posix: str,
    is_python: bool = False,
    py_comments: set[int] | None = None,
    diagnostics: list[dict[str, Any]],
) -> tuple[list[str], str | None]:
    """Collect @func IDs and an optional @spurolabe-ignore reason right above target_line.

    Walks upward across contiguous comment lines (and decorators/attributes), stopping
    at the first blank line or non-comment/non-decorator statement.
    """
    func_tags: list[str] = []
    ignore_reason: str | None = None
    seen_funcs: set[str] = set()

    idx = target_line_1based - 2  # 0-based line immediately preceding target_line
    while idx >= 0:
        raw_line = lines[idx]
        stripped = raw_line.strip()
        if not stripped:
            break

        line_no = idx + 1
        comment_ok = is_comment_line(stripped) and (
            not is_python or py_comments is None or line_no in py_comments
        )
        if comment_ok:
            for tag_id in _FUNC_TAG_RE.findall(stripped):
                if tag_id not in seen_funcs:
                    seen_funcs.add(tag_id)
                    func_tags.append(tag_id)

            cleaned = strip_comment_markers(stripped)
            ign_match = IGNORE_DIRECTIVE_RE.search(cleaned)
            if ign_match and ign_match.group(1) is None:
                raw_reason = (ign_match.group(2) or "").strip()
                if raw_reason:
                    if ignore_reason is None:
                        ignore_reason = raw_reason
                else:
                    diagnostics.append(
                        make_diagnostic(
                            code="U0_IGNORE_MISSING_REASON",
                            message=(
                                "@spurolabe-ignore requires a non-empty reason "
                                f"after ':' ({rel_posix}:{line_no})."
                            ),
                            rel_posix=rel_posix,
                            line=line_no,
                            severity="warning",
                        )
                    )
            idx -= 1
            continue

        # Allow jumping over Python decorators, Rust attributes, or C++ attribute specifiers.
        if stripped.startswith(("@", "#[", "[[")) and not TAG_PATTERN.search(stripped):
            idx -= 1
            continue
        # Handle closing line of multi-line decorators or attributes.
        if stripped.endswith((")", "]")) and idx > 0:
            prev_stripped = lines[idx - 1].strip()
            if prev_stripped.startswith(("@", "#[", ",")) or stripped in (")", ")]"):
                idx -= 1
                continue
        break

    func_tags.reverse()
    return func_tags, ignore_reason


def extract_file_ignore_directive(
    lines: list[str],
    *,
    rel_posix: str,
    is_python: bool = False,
    py_comments: set[int] | None = None,
    diagnostics: list[dict[str, Any]],
) -> tuple[str | None, int | None]:
    """Extract @spurolabe-ignore-file: <reason> from leading file header comments."""
    in_docstring = False
    delim = ""
    for idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        line_no = idx + 1
        if not stripped:
            continue

        if is_python and not in_docstring and (stripped.startswith(('"""', "'''"))):
            # Allow module docstring before header ignore comment.
            q = stripped[:3]
            if stripped.count(q) >= 2 and len(stripped) > 3:
                continue
            in_docstring = True
            delim = q
            continue
        if in_docstring:
            if delim in stripped:
                in_docstring = False
            continue

        if stripped.startswith("#!"):
            continue

        comment_ok = is_comment_line(stripped) and (
            not is_python or py_comments is None or line_no in py_comments
        )
        if not comment_ok:
            break

        cleaned = strip_comment_markers(stripped)
        match = IGNORE_DIRECTIVE_RE.search(cleaned)
        if match and match.group(1) is not None:
            reason = (match.group(2) or "").strip()
            if reason:
                return reason, line_no
            diagnostics.append(
                make_diagnostic(
                    code="U0_IGNORE_MISSING_REASON",
                    message=(
                        "@spurolabe-ignore-file requires a non-empty reason "
                        f"after ':' ({rel_posix}:{line_no})."
                    ),
                    rel_posix=rel_posix,
                    line=line_no,
                    severity="warning",
                )
            )
    return None, None


class FallbackExtractor:
    """Graceful file-level extractor for languages without a Tree-sitter grammar."""

    extensions: frozenset[str] = frozenset()
    language: str = "unknown"

    def extract_file(self, rel_posix: str, raw_text: str) -> FileSymbolGraph:
        """Scan @func and @spurolabe-ignore-file comments and emit a module-level symbol."""
        lines = raw_text.splitlines()
        diagnostics: list[dict[str, Any]] = []
        file_ignore_reason, file_ignore_line = extract_file_ignore_directive(
            lines,
            rel_posix=rel_posix,
            diagnostics=diagnostics,
        )

        func_tags: list[str] = []
        seen_funcs: set[str] = set()
        first_code_line = 0
        for idx, raw_line in enumerate(lines):
            stripped = raw_line.strip()
            if not stripped:
                continue
            if is_comment_line(stripped):
                for tag_id in _FUNC_TAG_RE.findall(stripped):
                    if tag_id not in seen_funcs:
                        seen_funcs.add(tag_id)
                        func_tags.append(tag_id)
                continue
            if first_code_line == 0:
                first_code_line = idx + 1

        symbols: list[SymbolNode] = []
        if first_code_line > 0:
            symbols.append(
                SymbolNode(
                    symbol_id=f"{rel_posix}::<module>",
                    kind="module",
                    name="<module>",
                    qualified_name="<module>",
                    file=rel_posix,
                    line=first_code_line,
                    end_line=max(first_code_line, len(lines)),
                    is_executable=True,
                    visibility="public",
                    is_entrypoint=False,
                    func_tags=func_tags,
                    ignore_reason=file_ignore_reason,
                    language=self.language,
                )
            )

        return FileSymbolGraph(
            file=rel_posix,
            language=self.language,
            symbols=symbols,
            file_ignore_reason=file_ignore_reason,
            file_ignore_line=file_ignore_line,
            diagnostics=diagnostics,
        )
