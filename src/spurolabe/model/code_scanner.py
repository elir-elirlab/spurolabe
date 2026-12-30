"""Source and test code tag scanner extracting @func / @req links and snippets."""

from __future__ import annotations

import fnmatch
import io
import os
import re
import tokenize
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Literal, Protocol

# Tag regex defined in Common IR v0.2.0 Specification §5.2.
TAG_PATTERN = re.compile(r"@(func|req)\s+((?:FUNC|REQ)-[A-Z][A-Z0-9]{1,7}-\d{4,})\b")

MAX_SNIPPET_LINES = 40
MAX_SOURCE_PREVIEW_BYTES = 200 * 1024
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")

DEFAULT_EXCLUDED_NAMES = frozenset(
    {
        ".git",
        ".venv",
        "node_modules",
        "target",
        "dist",
        "build",
        "__pycache__",
        ".pytest_cache",
    }
)

# Binary cache/build artifacts never scanned and never listed in workspace_files.
BINARY_CACHE_EXTENSIONS = frozenset(
    {
        ".pyc",
        ".pyo",
        ".map",
    }
)

# Non-code source assets skipped by tag/symbol scanners but listed by path as role="asset".
NON_CODE_EXTENSIONS = frozenset(
    {
        ".html",
        ".htm",
        ".xml",
        ".json",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".svg",
        ".ico",
        ".pdf",
        ".zip",
        ".lock",
        ".toml",
        ".md",
        ".txt",
        ".yaml",
        ".yml",
        ".css",
        ".scss",
        ".sass",
        ".less",
        ".styl",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".webp",
        ".avif",
        ".bmp",
        ".tiff",
        ".csv",
        ".tsv",
        ".sql",
    }
)

# Combined extension set skipped during code tag scanning and attribution parsing.
IGNORED_EXTENSIONS = BINARY_CACHE_EXTENSIONS | NON_CODE_EXTENSIONS | frozenset({".sysml"})

# Standard glob patterns appended to detected test directories in config templates and init.
DEFAULT_TEST_PATH_GLOBS: tuple[str, ...] = (
    "**/__tests__/**",
    "**/test/**",
    "**/*.test.*",
    "**/*.spec.*",
    "**/*_test.*",
)

# Symbol extraction patterns ordered from most specific to general.
_PY_DEF_RE = re.compile(r"^(?:async\s+)?def\s+([A-Za-z_]\w*)\b")
_PY_CLASS_RE = re.compile(r"^class\s+([A-Za-z_]\w*)\b")
_TS_FUNC_RE = re.compile(
    r"^(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\b"
)
_TS_CLASS_RE = re.compile(
    r"^(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)\b"
)
_TS_VAR_RE = re.compile(r"^(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=")
_JS_TEST_RE = re.compile(r"^(?:it|test)(?:\.(?:only|skip|concurrent|todo))?\s*\(\s*(['\"`])(.+?)\1")
_RUST_FN_RE = re.compile(r"^(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\b")
_RUST_STRUCT_RE = re.compile(r"^(?:pub(?:\([^)]*\))?\s+)?struct\s+([A-Za-z_]\w*)\b")
_CPP_GTEST_RE = re.compile(
    r"^(?:TEST_F|TEST_P|TYPED_TEST|TEST)\s*\(\s*([A-Za-z_]\w*)\s*,\s*([A-Za-z_]\w*)\s*\)"
)
_CPP_CLASS_RE = re.compile(r"^(?:template\s*<[^>]*>\s*)?(?:class|struct)\s+([A-Za-z_]\w*)\b")
_CPP_FUNC_RE = re.compile(
    r"^(?:(?:template\s*<[^>]*>\s*)|(?:inline|static|virtual|constexpr|consteval|explicit|extern)\s+)*"
    r"(?:[\w:<>&*\s]+?)\s+((?:[A-Za-z_]\w*::)*~?[A-Za-z_]\w*)\s*\("
)
_CPP_EXTENSIONS = frozenset({".cpp", ".cc", ".cxx", ".c++", ".hpp", ".hh", ".hxx", ".h++", ".h"})
_CPP_NON_FUNC_KEYWORDS = frozenset({"if", "for", "while", "switch", "catch", "return", "else"})


@dataclass(slots=True)
class ScannedTest:
    """Intermediate test-tag record extracted before JUnit XML execution matching."""

    test_id: str
    req_ids: list[str]
    file: str
    line: int
    symbol: str
    snippet: str
    snippet_truncated: bool


@dataclass(slots=True)
class SourceBlockPreview:
    """Full semantic source-block payload returned by GET /api/source."""

    file: str
    line: int
    end_line: int
    total_lines: int
    truncated: bool
    content: str


@dataclass(slots=True)
class CodeScanResult:
    """Result returned by any CodeScanner implementation."""

    impl_links: list[dict[str, Any]] = field(default_factory=list)
    scanned_tests: list[ScannedTest] = field(default_factory=list)
    orphan_code_links: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    scanned_files: list[dict[str, str]] = field(default_factory=list)


class CodeScanner(Protocol):
    """Abstract scanner interface so AST/Tree-sitter scanners can replace regex scanning."""

    def scan(
        self,
        workspace_root: Path | str,
        *,
        src_paths: Sequence[str],
        test_paths: Sequence[str],
        exclude: Sequence[str],
        valid_func_ids: set[str],
        valid_req_ids: set[str],
        max_snippet_lines: int = MAX_SNIPPET_LINES,
    ) -> CodeScanResult:
        """Scan source and test roots and return model-checked code links."""
        ...


def _python_comment_lines(raw_text: str) -> set[int] | None:
    """Return 1-based line numbers containing genuine Python COMMENT tokens.

    Returning None on tokenization errors lets the scanner fall back cleanly
    if a Python file temporarily has invalid syntax.
    """
    comment_lines: set[int] = set()
    try:
        for tok in tokenize.generate_tokens(io.StringIO(raw_text).readline):
            if tok.type == tokenize.COMMENT:
                comment_lines.add(tok.start[0])
    except (tokenize.TokenError, IndentationError):
        return None
    return comment_lines


def _is_comment_line(stripped: str) -> bool:
    """Return True if a stripped line looks like a single-line or block comment line."""
    if stripped.startswith(("//", "/*", "*")):
        return True
    if stripped.startswith("#"):
        # Exclude shebangs (#!) and Rust attributes (#[...]) from comment detection.
        return not stripped.startswith(("#!", "#["))
    return False


def _is_decorator_or_attr(stripped: str) -> bool:
    """Return True for Python decorators (@...) or Rust attributes (#[...])."""
    if stripped.startswith("#["):
        return True
    if stripped.startswith("@") and not TAG_PATTERN.search(stripped):
        return True
    return False


def _extract_symbol(stripped: str) -> str | None:
    """Extract a function, class, test case, or variable name from a target line."""
    for pattern in (
        _PY_DEF_RE,
        _PY_CLASS_RE,
        _JS_TEST_RE,
        _TS_FUNC_RE,
        _TS_CLASS_RE,
        _TS_VAR_RE,
        _RUST_FN_RE,
        _RUST_STRUCT_RE,
    ):
        match = pattern.match(stripped)
        if match:
            # _JS_TEST_RE stores the test title in capture group 2.
            return match.group(2) if pattern is _JS_TEST_RE else match.group(1)

    gtest_match = _CPP_GTEST_RE.match(stripped)
    if gtest_match:
        return f"{gtest_match.group(1)}.{gtest_match.group(2)}"

    cpp_class_match = _CPP_CLASS_RE.match(stripped)
    if cpp_class_match:
        return cpp_class_match.group(1)

    cpp_func_match = _CPP_FUNC_RE.match(stripped)
    if cpp_func_match:
        candidate = cpp_func_match.group(1)
        leaf = candidate.rsplit("::", 1)[-1].lstrip("~")
        if leaf not in _CPP_NON_FUNC_KEYWORDS:
            return candidate
    return None


_RUST_CHAR_LITERAL_RE = re.compile(
    r"'(?:\\(?:[nrt\\0'\"]|x[0-9a-fA-F]{2}|u\{[0-9a-fA-F_]+\})|[^'\\])'"
)
_RUST_RAW_STRING_START_RE = re.compile(r'r(#*)"')
_TS_RETURN_TYPE_FOLLOW_CHARS = frozenset({"{", "|", "&", "[", "="})


def _find_python_header_end(lines: list[str], start_idx: int) -> tuple[int, bool]:
    """Find the line ending a Python def/class header (depth-0 ':') and inline suite flag."""
    depth = 0
    quote: str | None = None

    for line_idx in range(start_idx, len(lines)):
        line = lines[line_idx]
        col = 0
        length = len(line)
        while col < length:
            ch = line[col]
            if quote is not None:
                if ch == "\\":
                    col += 2
                    continue
                if line.startswith(quote, col):
                    col += len(quote)
                    quote = None
                    continue
                col += 1
                continue

            if ch == "#":
                # Rest of line is a comment; ignore ':' or ')' inside it.
                break
            if line.startswith('"""', col) or line.startswith("'''", col):
                quote = line[col : col + 3]
                col += 3
                continue
            if ch in ('"', "'"):
                quote = ch
                col += 1
                continue
            if ch in "([{":
                depth += 1
            elif ch in ")]}" and depth > 0:
                depth -= 1
            elif ch == ":" and depth == 0:
                remainder = line[col + 1 :].strip()
                has_inline_suite = bool(remainder and not remainder.startswith("#"))
                return line_idx, has_inline_suite
            col += 1

    return start_idx, False


def _extract_python_block(
    lines: list[str],
    start_idx: int,
    *,
    max_lines: int | None = MAX_SNIPPET_LINES,
) -> tuple[str, bool]:
    """Extract an indentation-delimited Python block up to max_lines (or unbounded if None)."""
    first_line = lines[start_idx]
    base_indent = len(first_line) - len(first_line.lstrip(" \t"))
    header_end_idx, has_inline_suite = _find_python_header_end(lines, start_idx)
    end_idx = header_end_idx + 1

    if not has_inline_suite:
        for idx in range(header_end_idx + 1, len(lines)):
            line = lines[idx]
            stripped = line.strip()
            if not stripped:
                continue
            indent = len(line) - len(line.lstrip(" \t"))
            if indent <= base_indent:
                break
            end_idx = idx + 1

    block = lines[start_idx:end_idx]
    # Trim trailing blank lines while keeping at least the header lines.
    while len(block) > header_end_idx - start_idx + 1 and not block[-1].strip():
        block.pop()

    truncated = max_lines is not None and len(block) > max_lines
    if truncated and max_lines is not None:
        block = block[:max_lines]
    return "\n".join(block), truncated


def _iter_c_style_chars(
    lines: list[str], start_idx: int, *, is_rust: bool
) -> Iterator[tuple[int, str]]:
    """Yield (line_idx, ch) outside comments and string/char/template literals."""
    in_block_comment = False
    in_string: str | None = None
    raw_string_end: str | None = None
    in_template = False
    template_brace_stack: list[int] = []

    for line_idx in range(start_idx, len(lines)):
        line = lines[line_idx]
        col = 0
        length = len(line)

        while col < length:
            if in_block_comment:
                close_idx = line.find("*/", col)
                if close_idx == -1:
                    break
                in_block_comment = False
                col = close_idx + 2
                continue

            if raw_string_end is not None:
                close_idx = line.find(raw_string_end, col)
                if close_idx == -1:
                    break
                col = close_idx + len(raw_string_end)
                raw_string_end = None
                continue

            if in_string is not None:
                ch = line[col]
                if ch == "\\":
                    col += 2
                    continue
                if ch == in_string:
                    in_string = None
                col += 1
                continue

            if in_template:
                ch = line[col]
                if ch == "\\":
                    col += 2
                    continue
                if ch == "`":
                    in_template = False
                    col += 1
                    continue
                if ch == "$" and col + 1 < length and line[col + 1] == "{":
                    template_brace_stack.append(0)
                    in_template = False
                    col += 2
                    continue
                col += 1
                continue

            ch = line[col]
            if ch == "/" and col + 1 < length:
                nxt = line[col + 1]
                if nxt == "/":
                    break
                if nxt == "*":
                    in_block_comment = True
                    col += 2
                    continue

            if is_rust and ch == "r":
                prev_is_ident = col > 0 and (line[col - 1].isalnum() or line[col - 1] == "_")
                if not prev_is_ident:
                    raw_match = _RUST_RAW_STRING_START_RE.match(line, col)
                    if raw_match:
                        raw_string_end = '"' + raw_match.group(1)
                        col = raw_match.end()
                        continue

            if ch == '"':
                in_string = '"'
                col += 1
                continue

            if ch == "'":
                if is_rust:
                    char_match = _RUST_CHAR_LITERAL_RE.match(line, col)
                    if char_match:
                        col = char_match.end()
                        continue
                    # Lifetime marker (e.g. 'a, 'static); yield and advance by 1.
                    yield line_idx, ch
                    col += 1
                    continue
                in_string = "'"
                col += 1
                continue

            if not is_rust and ch == "`":
                in_template = True
                col += 1
                continue

            if not is_rust and template_brace_stack:
                if ch == "{":
                    template_brace_stack[-1] += 1
                elif ch == "}":
                    if template_brace_stack[-1] == 0:
                        template_brace_stack.pop()
                        in_template = True
                        col += 1
                        continue
                    template_brace_stack[-1] -= 1

            yield line_idx, ch
            col += 1


def _finalize_snippet(
    lines: list[str],
    start_idx: int,
    end_idx: int,
    *,
    max_lines: int | None = MAX_SNIPPET_LINES,
) -> tuple[str, bool]:
    """Slice lines[start_idx:end_idx] and enforce max_lines truncation when set."""
    block = lines[start_idx:end_idx]
    truncated = max_lines is not None and len(block) > max_lines
    if truncated and max_lines is not None:
        block = block[:max_lines]
    return "\n".join(block), truncated


def _extract_call_block(
    lines: list[str],
    start_idx: int,
    *,
    max_lines: int | None = MAX_SNIPPET_LINES,
) -> tuple[str, bool] | None:
    """Extract a JS/TS call expression like it(...)/test(...) across multi-line arguments."""
    paren_depth = 0
    saw_open = False

    for line_idx, ch in _iter_c_style_chars(lines, start_idx, is_rust=False):
        if ch == "(":
            saw_open = True
            paren_depth += 1
        elif ch == ")" and saw_open:
            paren_depth -= 1
            if paren_depth == 0:
                return _finalize_snippet(lines, start_idx, line_idx + 1, max_lines=max_lines)

    return None


def _extract_brace_block(
    lines: list[str],
    start_idx: int,
    *,
    is_rust: bool = False,
    require_params: bool = False,
    max_lines: int | None = MAX_SNIPPET_LINES,
) -> tuple[str, bool] | None:
    """Extract a { ... } block across multi-line signatures without fixed lookahead limits."""
    char_iter = _iter_c_style_chars(lines, start_idx, is_rust=is_rust)
    buffered: tuple[int, str] | None = None

    def next_non_ws() -> tuple[int, str] | None:
        nonlocal buffered
        if buffered is not None:
            item = buffered
            buffered = None
            return item
        for item in char_iter:
            if not item[1].isspace():
                return item
        return None

    def push_back(item: tuple[int, str] | None) -> None:
        nonlocal buffered
        buffered = item

    paren_depth = 0
    bracket_depth = 0
    saw_params_open = False
    params_closed = not require_params

    while (tok := next_non_ws()) is not None:
        line_idx, ch = tok

        if ch == "(":
            paren_depth += 1
            if require_params:
                saw_params_open = True
            continue
        if ch == ")":
            if paren_depth > 0:
                paren_depth -= 1
                if require_params and saw_params_open and paren_depth == 0:
                    params_closed = True
            continue
        if ch == "[":
            bracket_depth += 1
            continue
        if ch == "]":
            if bracket_depth > 0:
                bracket_depth -= 1
            continue

        # Ignore braces inside parameter lists or index/tuple types.
        if paren_depth > 0 or bracket_depth > 0 or not params_closed:
            continue

        if ch == ";":
            return _finalize_snippet(lines, start_idx, line_idx + 1, max_lines=max_lines)

        if ch == "{":
            brace_depth = 1
            body_end_idx = line_idx + 1
            while (body_tok := next_non_ws()) is not None:
                b_line_idx, b_ch = body_tok
                body_end_idx = b_line_idx + 1
                if b_ch == "{":
                    brace_depth += 1
                elif b_ch == "}":
                    brace_depth -= 1
                    if brace_depth == 0:
                        break

            if not is_rust:
                lookahead = next_non_ws()
                if lookahead is not None and lookahead[1] in _TS_RETURN_TYPE_FOLLOW_CHARS:
                    # Inline TS object return type (e.g. '): { ok: boolean } {'); keep scanning.
                    push_back(lookahead)
                    continue
                push_back(lookahead)

            return _finalize_snippet(lines, start_idx, body_end_idx, max_lines=max_lines)

    return None


def _extract_snippet(
    lines: list[str],
    target_idx: int,
    file_ext: str,
    *,
    max_lines: int | None = MAX_SNIPPET_LINES,
) -> tuple[str, bool]:
    """Extract a code snippet around target_idx obeying Spec §5.2 boundaries."""
    stripped = lines[target_idx].strip()

    if file_ext in (".py", ".pyi") and (_PY_DEF_RE.match(stripped) or _PY_CLASS_RE.match(stripped)):
        return _extract_python_block(lines, target_idx, max_lines=max_lines)

    if _JS_TEST_RE.match(stripped):
        call_res = _extract_call_block(lines, target_idx, max_lines=max_lines)
        if call_res is not None:
            return call_res
        brace_res = _extract_brace_block(
            lines, target_idx, is_rust=False, require_params=False, max_lines=max_lines
        )
        if brace_res is not None:
            return brace_res

    is_ts_func = bool(_TS_FUNC_RE.match(stripped))
    is_rust_fn = bool(_RUST_FN_RE.match(stripped))
    is_cpp_target = file_ext in _CPP_EXTENSIONS and (
        bool(_CPP_GTEST_RE.match(stripped))
        or bool(_CPP_CLASS_RE.match(stripped))
        or bool(_CPP_FUNC_RE.match(stripped))
    )
    if (
        is_ts_func
        or is_rust_fn
        or is_cpp_target
        or _TS_CLASS_RE.match(stripped)
        or _TS_VAR_RE.match(stripped)
        or _RUST_STRUCT_RE.match(stripped)
    ):
        brace_res = _extract_brace_block(
            lines,
            target_idx,
            is_rust=(file_ext == ".rs"),
            require_params=(
                is_ts_func or is_rust_fn or (is_cpp_target and not _CPP_CLASS_RE.match(stripped))
            ),
            max_lines=max_lines,
        )
        if brace_res is not None:
            return brace_res

    # Non-block fallback: 2 lines above through 10 lines below.
    start = max(0, target_idx - 2)
    end = min(len(lines), target_idx + 11)
    return _finalize_snippet(lines, start, end, max_lines=max_lines)


def _normalize_pattern_path(raw: str) -> str:
    """Normalize backslashes and leading './' or '/' for POSIX path matching."""
    cleaned = raw.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def is_glob_pattern(raw: str) -> bool:
    """Return True if raw contains shell-style glob metacharacters."""
    return any(ch in raw for ch in ("*", "?", "["))


def matches_path_pattern(rel_posix: str, patterns: Sequence[str]) -> bool:
    """Match a repo-relative POSIX path against literal paths or glob patterns."""
    norm_path = _normalize_pattern_path(rel_posix)
    if not norm_path:
        return False
    path_obj = PurePosixPath(norm_path)
    for raw_pat in patterns:
        pat = _normalize_pattern_path(raw_pat)
        if not pat:
            continue
        if not is_glob_pattern(pat):
            trimmed = pat.rstrip("/")
            if trimmed in ("", "."):
                return True
            if norm_path == trimmed or norm_path.startswith(trimmed + "/"):
                return True
            continue
        if fnmatch.fnmatch(norm_path, pat) or path_obj.match(pat):
            return True
        if pat.startswith("**/"):
            stripped = pat[3:]
            if fnmatch.fnmatch(norm_path, stripped) or path_obj.match(stripped):
                return True
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if prefix and (norm_path == prefix or norm_path.startswith(prefix + "/")):
                return True
    return False


def _is_excluded(rel_posix: str, exclude_patterns: Sequence[str]) -> bool:
    """Return True if rel_posix matches built-in or configured exclusions."""
    parts = rel_posix.split("/")
    if any(part in DEFAULT_EXCLUDED_NAMES for part in parts):
        return True
    for raw_pat in exclude_patterns:
        pat = raw_pat.strip().strip("/")
        if not pat:
            continue
        if rel_posix == pat or rel_posix.startswith(pat + "/") or pat in parts:
            return True
    return False


def walk_workspace_files(
    workspace_root: Path | str,
    base_path: Path | str,
    exclude: Sequence[str],
    *,
    skip_hidden_dirs: bool = False,
) -> list[Path]:
    """Walk base_path using os.walk with in-place directory pruning for excluded trees."""
    root = Path(workspace_root).resolve()
    base = Path(base_path).resolve()
    if not base.exists() or not base.is_relative_to(root):
        return []

    if base.is_file():
        rel_posix = base.relative_to(root).as_posix()
        if _is_excluded(rel_posix, exclude):
            return []
        return [base]

    collected: list[Path] = []
    for current_dir, dirnames, filenames in os.walk(base):
        cur_path = Path(current_dir)
        # Prune excluded (and optionally hidden) directories in place so os.walk never descends.
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if skip_hidden_dirs and dname.startswith("."):
                continue
            child_dir = cur_path / dname
            try:
                rel_dir = child_dir.relative_to(root).as_posix()
            except ValueError:
                continue
            if _is_excluded(rel_dir, exclude):
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            file_path = (cur_path / fname).resolve()
            if not file_path.is_file() or not file_path.is_relative_to(root):
                continue
            rel_posix = file_path.relative_to(root).as_posix()
            if _is_excluded(rel_posix, exclude):
                continue
            collected.append(file_path)

    collected.sort(key=lambda p: p.relative_to(root).as_posix())
    return collected


def _glob_walk_prefix(root: Path, norm_pattern: str) -> Path:
    """Return the deepest concrete directory prefix before the first glob segment."""
    parts = [seg for seg in norm_pattern.split("/") if seg]
    prefix_parts: list[str] = []
    for seg in parts:
        if is_glob_pattern(seg):
            break
        prefix_parts.append(seg)
    return root.joinpath(*prefix_parts) if prefix_parts else root


def resolve_root_files(
    workspace_root: Path | str,
    raw_patterns: Sequence[str],
    exclude: Sequence[str],
    *,
    skip_hidden_glob_dirs: bool = True,
) -> list[Path]:
    """Resolve concrete paths or glob patterns into deduplicated, excluded-pruned file paths."""
    root = Path(workspace_root).resolve()
    resolved_map: dict[str, Path] = {}

    for raw_pattern in raw_patterns:
        if not isinstance(raw_pattern, str) or not raw_pattern.strip():
            continue
        norm = _normalize_pattern_path(raw_pattern)
        if not norm:
            continue
        if not is_glob_pattern(norm):
            candidate = Path(raw_pattern.strip())
            if not candidate.is_absolute():
                candidate = root / candidate
            candidate = candidate.resolve()
            for file_path in walk_workspace_files(root, candidate, exclude):
                rel_posix = file_path.relative_to(root).as_posix()
                resolved_map[rel_posix] = file_path
            continue

        walk_base = _glob_walk_prefix(root, norm)
        # Avoid walking hidden directories (e.g. .spurolabe, .git) unless pattern targets one.
        first_seg = norm.split("/", 1)[0]
        prune_hidden = skip_hidden_glob_dirs and not first_seg.startswith(".")
        for file_path in walk_workspace_files(
            root,
            walk_base,
            exclude,
            skip_hidden_dirs=prune_hidden,
        ):
            rel_posix = file_path.relative_to(root).as_posix()
            if matches_path_pattern(rel_posix, [norm]):
                resolved_map[rel_posix] = file_path

    return [resolved_map[key] for key in sorted(resolved_map.keys())]


def matches_configured_paths(
    workspace_root: Path | str,
    file_path: Path,
    raw_patterns: Sequence[str],
    *,
    skip_hidden_glob_dirs: bool = True,
) -> bool:
    """Return True if resolved file_path falls under any literal or glob pattern."""
    root = Path(workspace_root).resolve()
    candidate = file_path.resolve()
    if not candidate.is_relative_to(root):
        return False
    rel_posix = candidate.relative_to(root).as_posix()
    for raw_pattern in raw_patterns:
        if not isinstance(raw_pattern, str) or not raw_pattern.strip():
            continue
        norm = _normalize_pattern_path(raw_pattern)
        if not norm:
            continue
        if not is_glob_pattern(norm):
            allowed = Path(raw_pattern.strip())
            if not allowed.is_absolute():
                allowed = root / allowed
            allowed = allowed.resolve()
            if allowed.is_relative_to(root) and candidate.is_relative_to(allowed):
                return True
            continue
        first_seg = norm.split("/", 1)[0]
        if (
            skip_hidden_glob_dirs
            and not first_seg.startswith(".")
            and any(seg.startswith(".") for seg in rel_posix.split("/"))
        ):
            continue
        if matches_path_pattern(rel_posix, [norm]):
            return True
    return False


# Public wrappers so project_discoverer.py and attribution_engine.py reuse scanning rules.
def is_excluded_path(rel_posix: str, exclude_patterns: Sequence[str]) -> bool:
    """Public wrapper around _is_excluded for directory and file discovery."""
    return _is_excluded(rel_posix, exclude_patterns)


def extract_symbol_name(stripped: str) -> str | None:
    """Public wrapper around _extract_symbol to extract a function, class, or test name."""
    return _extract_symbol(stripped)


def is_comment_line(stripped: str) -> bool:
    """Public wrapper around _is_comment_line for single-line and block comment checks."""
    return _is_comment_line(stripped)


def python_comment_lines(raw_text: str) -> set[int] | None:
    """Public wrapper around _python_comment_lines using Python's tokenizer."""
    return _python_comment_lines(raw_text)


# @func FUNC-MOD-0002
class CommentCodeScanner:
    """Lightweight comment-line scanner for Python, TypeScript/JS, Rust, and C++ tags."""

    def scan(
        self,
        workspace_root: Path | str,
        *,
        src_paths: Sequence[str],
        test_paths: Sequence[str],
        exclude: Sequence[str],
        valid_func_ids: set[str],
        valid_req_ids: set[str],
        max_snippet_lines: int = MAX_SNIPPET_LINES,
    ) -> CodeScanResult:
        """Scan configured src_paths and test_paths (test_paths wins on overlap)."""
        root = Path(workspace_root).resolve()
        file_roles: dict[Path, Literal["impl", "test"]] = {}

        # Resolve concrete paths and globs via pruned os.walk; test_paths overrides src_paths.
        for role, raw_roots in (("impl", src_paths), ("test", test_paths)):
            for file_path in resolve_root_files(root, raw_roots, exclude):
                if file_path.suffix.lower() in IGNORED_EXTENSIONS:
                    continue
                if file_path not in file_roles or role == "test":
                    file_roles[file_path] = role  # type: ignore[assignment]

        impl_links: list[dict[str, Any]] = []
        scanned_tests: list[ScannedTest] = []
        orphan_code_links: list[dict[str, Any]] = []
        diagnostics: list[dict[str, Any]] = []
        scanned_files: list[dict[str, str]] = []
        used_test_ids: set[str] = set()

        ordered_files = sorted(
            file_roles.items(), key=lambda item: item[0].relative_to(root).as_posix()
        )
        for file_path, role in ordered_files:
            rel_posix = file_path.relative_to(root).as_posix()
            try:
                raw_text = file_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                # Skip unreadable or binary files safely without crashing scans.
                continue

            scanned_files.append({"path": rel_posix, "role": role})
            file_ext = file_path.suffix.lower()
            py_comment_lines = _python_comment_lines(raw_text) if file_ext == ".py" else None

            self._scan_single_file(
                rel_posix=rel_posix,
                file_ext=file_ext,
                role=role,
                lines=raw_text.splitlines(),
                py_comment_lines=py_comment_lines,
                valid_func_ids=valid_func_ids,
                valid_req_ids=valid_req_ids,
                impl_links=impl_links,
                scanned_tests=scanned_tests,
                orphan_code_links=orphan_code_links,
                diagnostics=diagnostics,
                used_test_ids=used_test_ids,
                max_snippet_lines=max_snippet_lines,
            )

        return CodeScanResult(
            impl_links=impl_links,
            scanned_tests=scanned_tests,
            orphan_code_links=orphan_code_links,
            diagnostics=diagnostics,
            scanned_files=scanned_files,
        )

    def _scan_single_file(
        self,
        *,
        rel_posix: str,
        file_ext: str,
        role: Literal["impl", "test"],
        lines: list[str],
        py_comment_lines: set[int] | None,
        valid_func_ids: set[str],
        valid_req_ids: set[str],
        impl_links: list[dict[str, Any]],
        scanned_tests: list[ScannedTest],
        orphan_code_links: list[dict[str, Any]],
        diagnostics: list[dict[str, Any]],
        used_test_ids: set[str],
        max_snippet_lines: int = MAX_SNIPPET_LINES,
    ) -> None:
        """Scan one UTF-8 source/test file and append extracted links and diagnostics."""
        pending_tags: list[tuple[str, str, int]] = []
        decorator_paren_depth = 0

        for idx, line in enumerate(lines):
            stripped = line.strip()

            if not stripped:
                # A blank line breaks association between earlier comments and later code.
                pending_tags.clear()
                decorator_paren_depth = 0
                continue

            if decorator_paren_depth > 0:
                decorator_paren_depth += line.count("(") - line.count(")")
                decorator_paren_depth = max(0, decorator_paren_depth)
                continue

            is_comment = _is_comment_line(stripped) and (
                py_comment_lines is None or (idx + 1) in py_comment_lines
            )
            if is_comment:
                for kind, tag_id in TAG_PATTERN.findall(stripped):
                    pending_tags.append((kind, tag_id, idx + 1))
                continue

            if not pending_tags:
                continue

            if _is_decorator_or_attr(stripped):
                # Carry pending tags across decorators/attributes onto the definition below.
                decorator_paren_depth = max(0, line.count("(") - line.count(")"))
                continue

            # Target definition reached: attach pending tags and reset pending buffer.
            target_line = idx + 1
            symbol = _extract_symbol(stripped)
            snippet, snippet_truncated = _extract_snippet(
                lines, idx, file_ext, max_lines=max_snippet_lines
            )
            tags_to_process = list(pending_tags)
            pending_tags.clear()

            valid_reqs_for_target: list[str] = []
            seen_funcs_for_target: set[str] = set()

            for tag_kind, tag_id, tag_line in tags_to_process:
                if role == "impl" and tag_kind == "req":
                    diagnostics.append(
                        {
                            "severity": "warning",
                            "source": "code_scanner",
                            "code": "MISPLACED_TAG_ROLE",
                            "message": (
                                f"Ignoring @req tag '{tag_id}' inside "
                                f"implementation file '{rel_posix}'."
                            ),
                            "location": {
                                "file": rel_posix,
                                "line": tag_line,
                                "column": None,
                                "end_line": None,
                                "end_column": None,
                            },
                        }
                    )
                    continue

                if role == "test" and tag_kind == "func":
                    diagnostics.append(
                        {
                            "severity": "warning",
                            "source": "code_scanner",
                            "code": "MISPLACED_TAG_ROLE",
                            "message": (
                                f"Ignoring @func tag '{tag_id}' inside test file '{rel_posix}'."
                            ),
                            "location": {
                                "file": rel_posix,
                                "line": tag_line,
                                "column": None,
                                "end_line": None,
                                "end_column": None,
                            },
                        }
                    )
                    continue

                if tag_kind == "func":
                    if tag_id not in valid_func_ids:
                        orphan_code_links.append(
                            {
                                "tag_kind": "func",
                                "tag_id": tag_id,
                                "role": "impl",
                                "file": rel_posix,
                                "line": target_line,
                                "symbol": symbol,
                            }
                        )
                    elif tag_id not in seen_funcs_for_target:
                        seen_funcs_for_target.add(tag_id)
                        impl_links.append(
                            {
                                "func_id": tag_id,
                                "file": rel_posix,
                                "line": target_line,
                                "symbol": symbol,
                                "snippet": snippet,
                                "snippet_truncated": snippet_truncated,
                            }
                        )
                else:
                    if tag_id not in valid_req_ids:
                        orphan_code_links.append(
                            {
                                "tag_kind": "req",
                                "tag_id": tag_id,
                                "role": "test",
                                "file": rel_posix,
                                "line": target_line,
                                "symbol": symbol,
                            }
                        )
                    elif tag_id not in valid_reqs_for_target:
                        valid_reqs_for_target.append(tag_id)

            if valid_reqs_for_target:
                resolved_symbol = symbol or f"line_{target_line}"
                candidate_test_id = f"{rel_posix}::{resolved_symbol}"
                if candidate_test_id in used_test_ids:
                    candidate_test_id = f"{candidate_test_id}@{target_line}"
                used_test_ids.add(candidate_test_id)

                scanned_tests.append(
                    ScannedTest(
                        test_id=candidate_test_id,
                        req_ids=sorted(valid_reqs_for_target),
                        file=rel_posix,
                        line=target_line,
                        symbol=resolved_symbol,
                        snippet=snippet,
                        snippet_truncated=snippet_truncated,
                    )
                )


def _normalize_source_path(raw_file: str) -> str:
    """Normalize backslashes and leading './' without stripping traversal segments."""
    cleaned = raw_file.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _truncate_utf8_lines(text: str, max_bytes: int) -> tuple[str, bool]:
    """Truncate text cleanly at line boundaries so encoded UTF-8 stays within max_bytes."""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, False

    kept: list[str] = []
    used_bytes = 0
    for idx, line in enumerate(text.splitlines()):
        piece = line if idx == 0 else f"\n{line}"
        piece_bytes = len(piece.encode("utf-8"))
        if used_bytes + piece_bytes > max_bytes:
            if not kept:
                # Guarantee at least a bounded prefix when a single line exceeds max_bytes.
                prefix = encoded[:max_bytes].decode("utf-8", errors="ignore")
                return prefix, True
            break
        kept.append(line)
        used_bytes += piece_bytes
    return "\n".join(kept), True


def read_source_block_preview(
    workspace_root: Path | str,
    raw_file: str,
    line: int,
    *,
    src_paths: Sequence[str],
    test_paths: Sequence[str],
    exclude: Sequence[str],
) -> tuple[SourceBlockPreview | None, int, str | None]:
    """Safely extract the full semantic code block at (raw_file, line) for GET /api/source.

    Returns (preview_or_none, http_status, error_message_or_none).
    """
    root = Path(workspace_root).resolve()
    normalized = _normalize_source_path(raw_file)

    if (
        not normalized
        or "\x00" in normalized
        or normalized.startswith("/")
        or bool(_WINDOWS_DRIVE_RE.match(normalized))
    ):
        return None, 403, f"Source path '{raw_file}' is outside allowed src_paths/test_paths."

    configured_patterns = [
        p.strip() for p in (*src_paths, *test_paths) if isinstance(p, str) and p.strip()
    ]
    if not configured_patterns:
        return None, 403, "No valid src_paths/test_paths are configured inside workspace_root."

    candidate = (root / normalized).resolve()
    if not candidate.is_relative_to(root) or not matches_configured_paths(
        root, candidate, configured_patterns
    ):
        return None, 403, f"Source path '{normalized}' is outside allowed src_paths/test_paths."

    rel_posix = candidate.relative_to(root).as_posix()
    if _is_excluded(rel_posix, exclude) or candidate.suffix.lower() in IGNORED_EXTENSIONS:
        return None, 403, f"Source path '{rel_posix}' is excluded from source previews."

    if not candidate.is_file():
        return None, 404, f"Source file '{rel_posix}' was not found."

    try:
        raw_text = candidate.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None, 415, f"Source file '{rel_posix}' is not valid UTF-8 text."
    except OSError as exc:
        return None, 404, f"Failed to read source file '{rel_posix}': {exc}"

    lines = raw_text.splitlines()
    if line < 1 or line > len(lines):
        return None, 400, f"Requested line {line} is out of range for '{rel_posix}'."

    full_block, _ = _extract_snippet(lines, line - 1, candidate.suffix.lower(), max_lines=None)
    content, byte_truncated = _truncate_utf8_lines(full_block, MAX_SOURCE_PREVIEW_BYTES)
    total_lines = len(content.splitlines()) if content else 0
    end_line = line + max(0, total_lines - 1)

    return (
        SourceBlockPreview(
            file=rel_posix,
            line=line,
            end_line=end_line,
            total_lines=total_lines,
            truncated=byte_truncated,
            content=content,
        ),
        200,
        None,
    )
