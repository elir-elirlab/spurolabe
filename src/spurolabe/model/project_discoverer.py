"""Lightweight repository discovery and layout detection for Spurolabe onboarding."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from spurolabe.config import DEFAULT_EXCLUDES, SpurolabeConfig, load_config
from spurolabe.model.code_scanner import (
    DEFAULT_TEST_PATH_GLOBS,
    IGNORED_EXTENSIONS,
    TAG_PATTERN,
    extract_symbol_name,
    is_comment_line,
    is_excluded_path,
    matches_path_pattern,
    python_comment_lines,
    resolve_root_files,
    walk_workspace_files,
)

DISCOVER_SCHEMA_VERSION = "discover-0.1"

MAX_DOC_ENTRIES = 50
MAX_SYMBOLS_PER_FILE = 30
MAX_TESTS_PER_FILE = 40

# Recognized programming languages mapped by lowercase file suffix.
EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".rs": "rust",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c++": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",
    ".h++": "cpp",
    ".h": "cpp",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".cs": "csharp",
}

# Standard directory names checked in priority order when auto-detecting project roots.
_PREFERRED_SRC_DIRS: tuple[str, ...] = (
    "src",
    "app",
    "lib",
    "backend/src",
    "backend",
    "frontend/src",
    "server",
    "client/src",
    "pkg",
    "cmd",
)
_PREFERRED_TEST_DIRS: tuple[str, ...] = (
    "tests",
    "test",
    "__tests__",
    "spec",
    "e2e",
    "backend/tests",
    "frontend/tests",
    "frontend/__tests__",
)
_DOC_DIR_NAMES = frozenset({"docs", "doc"})
_TEST_DIR_NAMES = frozenset({"tests", "test", "__tests__", "spec", "e2e"})

# Root-level build/tooling config files should not force "." into src_paths on their own.
_ROOT_CONFIG_FILENAMES = frozenset(
    {
        "setup.py",
        "noxfile.py",
        "fabfile.py",
        "vite.config.js",
        "vite.config.ts",
        "vitest.config.js",
        "vitest.config.ts",
        "jest.config.js",
        "jest.config.ts",
        "eslint.config.js",
        "eslint.config.mjs",
        "postcss.config.js",
        "tailwind.config.js",
        "tailwind.config.ts",
        "next.config.js",
        "next.config.mjs",
        "next.config.ts",
    }
)

_ENTRYPOINT_FILENAMES = frozenset(
    {
        "main.py",
        "cli.py",
        "app.py",
        "server.py",
        "__main__.py",
        "index.ts",
        "index.tsx",
        "main.ts",
        "main.tsx",
        "app.ts",
        "app.tsx",
        "server.ts",
        "main.rs",
        "lib.rs",
        "main.go",
    }
)
_ENTRYPOINT_MARKERS = (
    "@app.command",
    'if __name__ == "__main__"',
    "if __name__ == '__main__'",
    "FastAPI(",
    "APIRouter(",
    "typer.Typer(",
    "express(",
    "fn main(",
    "func main(",
)

_SYSML_SHORT_NAME_ID_RE = re.compile(r"<'((?:FUNC|REQ)-[A-Z][A-Z0-9]{1,7}-\d{4,})'>")
_GO_FUNC_RE = re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\b")
_JVM_CS_TYPE_RE = re.compile(
    r"^(?:public|private|protected|internal|sealed|abstract|final|\s)*\b(?:class|interface|object|record)\s+([A-Za-z_]\w*)\b"
)
_PY_TEST_NAME_RE = re.compile(r"^(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\b")
_MARKDOWN_HEADING_RE = re.compile(r"^\s*#\s+(.+?)\s*$")


@dataclass(slots=True)
class ProjectLayout:
    """Auto-detected source roots, test roots, and suggested test runners."""

    src_paths: list[str] = field(default_factory=list)
    test_paths: list[str] = field(default_factory=list)
    test_runners: list[dict[str, str]] = field(default_factory=list)


def _has_hidden_segment(rel_posix: str) -> bool:
    """Return True if any path segment starts with a dot (e.g. .git, .spurolabe)."""
    return any(part.startswith(".") for part in rel_posix.split("/") if part)


def _is_recognized_code_file(file_path: Path) -> bool:
    """Return True when file_path is a non-ignored file with a recognized language suffix."""
    suffix = file_path.suffix.lower()
    return suffix not in IGNORED_EXTENSIONS and suffix in EXTENSION_TO_LANGUAGE


def _dir_contains_code(dir_path: Path, root: Path, exclude: Sequence[str]) -> bool:
    """Return True if dir_path contains at least one non-excluded recognized code file."""
    if not dir_path.is_dir():
        return False
    for child in walk_workspace_files(root, dir_path, exclude, skip_hidden_dirs=True):
        if _is_recognized_code_file(child):
            return True
    return False


def _is_nested_or_parent(candidate: str, existing: Sequence[str]) -> bool:
    """Return True if candidate overlaps hierarchically with any path already in existing."""
    for item in existing:
        if candidate == item:
            return True
        if candidate.startswith(item + "/") or item.startswith(candidate + "/"):
            return True
    return False


def _detect_test_runners(root: Path, exclude: Sequence[str]) -> list[dict[str, str]]:
    """Inspect workspace manifests to suggest JUnit XML test commands."""
    runners: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str]] = set()

    # Detect Python pytest projects via pyproject.toml, pytest.ini, or conftest.py.
    pyproject = root / "pyproject.toml"
    has_pytest_marker = (root / "pytest.ini").is_file() or (root / "conftest.py").is_file()
    if pyproject.is_file():
        try:
            text = pyproject.read_text(encoding="utf-8")
            if "pytest" in text:
                has_pytest_marker = True
        except OSError:
            pass
    if has_pytest_marker:
        seen_keys.add(("pytest", "."))
        runners.append(
            {
                "name": "pytest",
                "directory": ".",
                "junit_command": "pytest --junitxml=.spurolabe/reports/junit/pytest.xml",
            }
        )

    # Detect JS/TS runners (Vitest / Jest) at root and one-level subprojects (e.g. frontend/).
    pkg_candidates = [root / "package.json"] + sorted(root.glob("*/package.json"))
    for pkg_path in pkg_candidates:
        if not pkg_path.is_file():
            continue
        rel_dir = pkg_path.parent.relative_to(root).as_posix()
        if rel_dir != "." and (_has_hidden_segment(rel_dir) or is_excluded_path(rel_dir, exclude)):
            continue
        try:
            pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(pkg_data, dict):
            continue

        deps: dict[str, Any] = {}
        for section in ("dependencies", "devDependencies"):
            sec_val = pkg_data.get(section)
            if isinstance(sec_val, dict):
                deps.update(sec_val)
        scripts = pkg_data.get("scripts")
        test_script = scripts.get("test", "") if isinstance(scripts, dict) else ""
        combined_text = f"{' '.join(deps.keys())} {test_script}".lower()

        if "vitest" in combined_text and ("vitest", rel_dir) not in seen_keys:
            seen_keys.add(("vitest", rel_dir))
            if rel_dir == ".":
                cmd = "vitest run --reporter=junit --outputFile=.spurolabe/reports/junit/vitest.xml"
            else:
                cmd = (
                    f"npm --prefix {rel_dir} run test -- --reporter=default "
                    "--reporter=junit --outputFile=../.spurolabe/reports/junit/vitest.xml"
                )
            runners.append({"name": "vitest", "directory": rel_dir, "junit_command": cmd})
        elif "jest" in combined_text and ("jest", rel_dir) not in seen_keys:
            seen_keys.add(("jest", rel_dir))
            prefix = "" if rel_dir == "." else f"npm --prefix {rel_dir} run test -- "
            cmd = (
                f"{prefix}--reporters=default --reporters=jest-junit"
                if prefix
                else (
                    "JEST_JUNIT_OUTPUT_DIR=.spurolabe/reports/junit "
                    "jest --reporters=default --reporters=jest-junit"
                )
            )
            runners.append({"name": "jest", "directory": rel_dir, "junit_command": cmd})

    # Detect Rust Cargo workspace.
    if (root / "Cargo.toml").is_file():
        runners.append(
            {
                "name": "cargo-test",
                "directory": ".",
                "junit_command": (
                    "cargo nextest run --profile ci (or cargo test with junit2html/cargo2junit)"
                ),
            }
        )

    return runners


def detect_project_layout(
    workspace_root: Path | str,
    *,
    exclude: Sequence[str] = DEFAULT_EXCLUDES,
) -> ProjectLayout:
    """Auto-detect source directories, test directories, and test runners in a workspace."""
    root = Path(workspace_root).resolve()
    if not root.exists():
        return ProjectLayout(src_paths=["src"], test_paths=["tests"], test_runners=[])

    # 1. Detect test roots using standard directory candidates first.
    detected_tests: list[str] = []
    for candidate in _PREFERRED_TEST_DIRS:
        if _is_nested_or_parent(candidate, detected_tests):
            continue
        if _dir_contains_code(root / candidate, root, exclude):
            detected_tests.append(candidate)

    # Also check one-level subprojects for tests (e.g. packages/api/tests).
    for pkg_tests in sorted(root.glob("*/tests")) + sorted(root.glob("*/*/tests")):
        rel_posix = pkg_tests.relative_to(root).as_posix()
        if _has_hidden_segment(rel_posix) or is_excluded_path(rel_posix, exclude):
            continue
        if not _is_nested_or_parent(rel_posix, detected_tests) and _dir_contains_code(
            pkg_tests, root, exclude
        ):
            detected_tests.append(rel_posix)

    # 2. Detect source roots using preferred directories, monorepo packages, and top-level packages.
    detected_src: list[str] = []
    for candidate in _PREFERRED_SRC_DIRS:
        if _is_nested_or_parent(candidate, detected_src):
            continue
        if candidate in detected_tests:
            continue
        if _dir_contains_code(root / candidate, root, exclude):
            detected_src.append(candidate)

    for pkg_src in sorted(root.glob("packages/*/src")):
        rel_posix = pkg_src.relative_to(root).as_posix()
        if _has_hidden_segment(rel_posix) or is_excluded_path(rel_posix, exclude):
            continue
        if not _is_nested_or_parent(rel_posix, detected_src) and _dir_contains_code(
            pkg_src, root, exclude
        ):
            detected_src.append(rel_posix)

    # Check top-level non-hidden directories (e.g. my_package/) not yet covered by preferred roots.
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        name = entry.name
        if name.startswith(".") or name in _DOC_DIR_NAMES or name in _TEST_DIR_NAMES:
            continue
        if is_excluded_path(name, exclude):
            continue
        if _is_nested_or_parent(name, detected_src) or _is_nested_or_parent(name, detected_tests):
            continue
        # Skip container dirs when a specific subdir (e.g. frontend/src) was already selected.
        if any(sel.startswith(name + "/") for sel in detected_src + detected_tests):
            continue
        if _dir_contains_code(entry, root, exclude):
            detected_src.append(name)

    # Fall back to "." only if no source directory exists and root has non-config source files.
    if not detected_src:
        has_root_code = any(
            entry.is_file()
            and _is_recognized_code_file(entry)
            and entry.name not in _ROOT_CONFIG_FILENAMES
            and not is_excluded_path(entry.name, exclude)
            for entry in root.iterdir()
        )
        if has_root_code:
            detected_src.append(".")

    # Keep starter defaults when empty, and always append standard test glob patterns.
    final_src = detected_src if detected_src else ["src"]
    base_tests = detected_tests if detected_tests else ["tests"]
    final_tests: list[str] = []
    for entry_pat in (*base_tests, *DEFAULT_TEST_PATH_GLOBS):
        if entry_pat not in final_tests:
            final_tests.append(entry_pat)
    runners = _detect_test_runners(root, exclude)

    return ProjectLayout(src_paths=final_src, test_paths=final_tests, test_runners=runners)


def _extract_markdown_title(text: str) -> str | None:
    """Return the first H1 heading from a Markdown document if present."""
    for line in text.splitlines()[:30]:
        match = _MARKDOWN_HEADING_RE.match(line)
        if match:
            return match.group(1).strip()
    return None


def _collect_docs(root: Path, exclude: Sequence[str]) -> list[dict[str, Any]]:
    """Discover likely specification, README, OpenAPI, and ADR files without reading source code."""
    candidates: dict[Path, str] = {}

    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        lower_name = entry.name.lower()
        if lower_name.startswith("readme"):
            candidates[entry] = "readme"
        elif lower_name in (
            "openapi.yaml",
            "openapi.yml",
            "openapi.json",
            "swagger.yaml",
            "swagger.yml",
            "swagger.json",
        ):
            candidates[entry] = "openapi"
        elif lower_name.endswith(".md") and any(
            kw in lower_name
            for kw in ("spec", "design", "arch", "requirement", "contributing", "changelog")
        ):
            candidates[entry] = "markdown"

    for doc_dir_name in ("docs", "doc"):
        doc_dir = root / doc_dir_name
        if doc_dir.is_dir():
            for md_file in sorted(doc_dir.rglob("*.md")):
                if md_file.is_file():
                    candidates.setdefault(md_file, "markdown")
            for api_file in sorted(doc_dir.rglob("openapi.*")) + sorted(doc_dir.rglob("swagger.*")):
                if api_file.is_file() and api_file.suffix.lower() in (".yaml", ".yml", ".json"):
                    candidates.setdefault(api_file, "openapi")

    adr_dir = root / ".spurolabe" / "docs" / "decisions"
    if adr_dir.is_dir():
        for adr_file in sorted(adr_dir.glob("*.md")):
            if adr_file.is_file():
                candidates[adr_file] = "adr"

    docs: list[dict[str, Any]] = []
    for doc_path, kind in sorted(
        candidates.items(), key=lambda item: item[0].relative_to(root).as_posix()
    ):
        rel_posix = doc_path.relative_to(root).as_posix()
        if is_excluded_path(rel_posix, exclude):
            continue
        try:
            text = doc_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        lines = len(text.splitlines())
        title = _extract_markdown_title(text) if doc_path.suffix.lower() == ".md" else None
        docs.append(
            {
                "path": rel_posix,
                "kind": kind,
                "title": title,
                "lines": lines,
            }
        )
        if len(docs) >= MAX_DOC_ENTRIES:
            break
    return docs


def _collect_existing_spurolabe_state(
    root: Path,
    config: SpurolabeConfig,
    has_config: bool,
) -> dict[str, Any]:
    """Read existing .sysml model files and defined IDs without launching sysml-grpc."""
    model_files: list[str] = []
    func_ids: set[str] = set()
    req_ids: set[str] = set()

    for raw_model_path in config.model_paths:
        candidate = Path(raw_model_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        if not candidate.exists():
            continue
        sysml_paths = [candidate] if candidate.is_file() else sorted(candidate.rglob("*.sysml"))
        for sysml_file in sysml_paths:
            if not sysml_file.is_file():
                continue
            try:
                rel_posix = sysml_file.relative_to(root).as_posix()
            except ValueError:
                continue
            model_files.append(rel_posix)
            try:
                content = sysml_file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for found_id in _SYSML_SHORT_NAME_ID_RE.findall(content):
                if found_id.startswith("FUNC-"):
                    func_ids.add(found_id)
                elif found_id.startswith("REQ-"):
                    req_ids.add(found_id)

    return {
        "has_config": has_config,
        "model_files": sorted(set(model_files)),
        "existing_func_ids": sorted(func_ids),
        "existing_req_ids": sorted(req_ids),
        "code_func_tags": [],
        "code_req_tags": [],
    }


def _resolve_scopes(root: Path, scopes: Sequence[str]) -> list[Path]:
    """Resolve and validate user-provided --scope paths inside workspace_root."""
    resolved: list[Path] = []
    for raw_scope in scopes:
        text = raw_scope.strip()
        if not text:
            raise ValueError("Scope path must not be empty.")
        candidate = Path(text)
        if not candidate.is_absolute():
            candidate = root / candidate
        target = candidate.resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError(
                f"Scope path '{raw_scope}' must reside inside workspace '{root}'."
            ) from exc
        if not target.exists():
            raise ValueError(f"Scope path does not exist: '{raw_scope}'.")
        resolved.append(target)
    return resolved


def _is_within_scopes(file_path: Path, resolved_scopes: Sequence[Path]) -> bool:
    """Return True if resolved_scopes is empty or file_path equals/lies beneath any scope."""
    if not resolved_scopes:
        return True
    for scope_path in resolved_scopes:
        if file_path == scope_path or scope_path in file_path.parents:
            return True
    return False


def _extract_extended_symbol(stripped: str) -> str | None:
    """Extract a symbol name using CodeScanner patterns plus Go/Java/C# fallbacks."""
    symbol = extract_symbol_name(stripped)
    if symbol is not None:
        return symbol
    for pattern in (_GO_FUNC_RE, _JVM_CS_TYPE_RE):
        match = pattern.match(stripped)
        if match:
            return match.group(1)
    return None


def _inspect_code_file(
    file_path: Path,
    rel_posix: str,
    role: Literal["impl", "test"],
) -> tuple[dict[str, Any], list[str], list[str]] | None:
    """Extract lightweight symbols, test names, and existing @func/@req tags for one file."""
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    file_ext = file_path.suffix.lower()
    language = EXTENSION_TO_LANGUAGE.get(file_ext, "unknown")
    lines = raw_text.splitlines()
    py_comments = python_comment_lines(raw_text) if file_ext == ".py" else None

    symbols: list[str] = []
    seen_symbols: set[str] = set()
    test_names: list[str] = []
    seen_tests: set[str] = set()
    func_tags: list[str] = []
    req_tags: list[str] = []
    saw_rust_test_attr = False

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue

        is_comment = is_comment_line(stripped) and (py_comments is None or (idx + 1) in py_comments)
        if is_comment:
            for kind, tag_id in TAG_PATTERN.findall(stripped):
                if kind == "func" and tag_id not in func_tags:
                    func_tags.append(tag_id)
                elif kind == "req" and tag_id not in req_tags:
                    req_tags.append(tag_id)
            continue

        if role == "impl":
            symbol = _extract_extended_symbol(stripped)
            if symbol and symbol not in seen_symbols and len(symbols) < MAX_SYMBOLS_PER_FILE:
                seen_symbols.add(symbol)
                symbols.append(symbol)
        else:
            if file_ext == ".py":
                py_test = _PY_TEST_NAME_RE.match(stripped)
                if py_test:
                    tname = py_test.group(1)
                    if tname not in seen_tests and len(test_names) < MAX_TESTS_PER_FILE:
                        seen_tests.add(tname)
                        test_names.append(tname)
            elif file_ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
                js_test = extract_symbol_name(stripped)
                if js_test and any(
                    stripped.startswith(prefix) for prefix in ("it(", "it.", "test(", "test.")
                ):
                    if js_test not in seen_tests and len(test_names) < MAX_TESTS_PER_FILE:
                        seen_tests.add(js_test)
                        test_names.append(js_test)
            elif file_ext == ".rs":
                if stripped.startswith("#[") and "test" in stripped:
                    saw_rust_test_attr = True
                    continue
                if saw_rust_test_attr:
                    rust_fn = extract_symbol_name(stripped)
                    if (
                        rust_fn
                        and rust_fn not in seen_tests
                        and len(test_names) < MAX_TESTS_PER_FILE
                    ):
                        seen_tests.add(rust_fn)
                        test_names.append(rust_fn)
                    saw_rust_test_attr = False

    if role == "impl":
        is_entrypoint = file_path.name in _ENTRYPOINT_FILENAMES or any(
            marker in raw_text for marker in _ENTRYPOINT_MARKERS
        )
        entry = {
            "path": rel_posix,
            "directory": Path(rel_posix).parent.as_posix(),
            "language": language,
            "lines": len(lines),
            "symbols": symbols,
            "existing_func_tags": func_tags,
            "is_entrypoint_candidate": is_entrypoint,
        }
    else:
        entry = {
            "path": rel_posix,
            "language": language,
            "lines": len(lines),
            "test_names": test_names,
            "existing_req_tags": req_tags,
        }
    return entry, func_tags, req_tags


# @func FUNC-MOD-0008
def discover_project(
    workspace_root: Path | str,
    *,
    scopes: Sequence[str] = (),
    max_files: int = 200,
) -> dict[str, Any]:
    """Produce a deterministic structural inventory of an existing codebase for onboarding."""
    if max_files < 1:
        raise ValueError("max_files must be at least 1.")

    root = Path(workspace_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Workspace directory does not exist: {root}")

    resolved_scopes = _resolve_scopes(root, scopes)
    has_config = (root / ".spurolabe" / "config.toml").is_file()
    config = load_config(root) if has_config else load_config(root, require_file=False)

    detected_layout = detect_project_layout(root, exclude=config.exclude)
    configured_src = config.src_paths if has_config else detected_layout.src_paths
    configured_tests = config.test_paths if has_config else detected_layout.test_paths

    # Collect matching code and test files using configured src/test rules (test_paths wins).
    file_roles: dict[Path, Literal["impl", "test"]] = {}
    for role, raw_roots in (("impl", configured_src), ("test", configured_tests)):
        for file_path in resolve_root_files(root, raw_roots, config.exclude):
            if not _is_recognized_code_file(file_path):
                continue
            if not _is_within_scopes(file_path, resolved_scopes):
                continue
            if file_path not in file_roles or role == "test":
                file_roles[file_path] = role  # type: ignore[assignment]

    # When --scope points outside configured src/test roots, scan inside the scope directly.
    if resolved_scopes and not file_roles:
        for scope_path in resolved_scopes:
            for file_path in walk_workspace_files(root, scope_path, config.exclude):
                if not _is_recognized_code_file(file_path):
                    continue
                rel_posix = file_path.relative_to(root).as_posix()
                resolved_role: Literal["impl", "test"] = (
                    "test" if matches_path_pattern(rel_posix, configured_tests) else "impl"
                )
                file_roles[file_path] = resolved_role

    impl_paths = sorted(
        (fp for fp, r in file_roles.items() if r == "impl"),
        key=lambda p: p.relative_to(root).as_posix(),
    )
    test_paths = sorted(
        (fp for fp, r in file_roles.items() if r == "test"),
        key=lambda p: p.relative_to(root).as_posix(),
    )

    language_counts: dict[str, int] = {}
    for fp in impl_paths + test_paths:
        lang = EXTENSION_TO_LANGUAGE.get(fp.suffix.lower(), "unknown")
        language_counts[lang] = language_counts.get(lang, 0) + 1

    total_discovered = len(impl_paths) + len(test_paths)
    files_truncated = total_discovered > max_files
    if files_truncated:
        # Reserve up to one-third of the budget for tests so test specs are still visible.
        test_budget = min(len(test_paths), max(1, max_files // 3))
        impl_budget = min(len(impl_paths), max_files - test_budget)
        if impl_budget + test_budget < max_files and len(test_paths) > test_budget:
            test_budget = min(len(test_paths), max_files - impl_budget)
        selected_impl = impl_paths[:impl_budget]
        selected_tests = test_paths[:test_budget]
    else:
        selected_impl = impl_paths
        selected_tests = test_paths

    modules: list[dict[str, Any]] = []
    tests: list[dict[str, Any]] = []
    code_func_tags: set[str] = set()
    code_req_tags: set[str] = set()

    for fp in selected_impl:
        rel_posix = fp.relative_to(root).as_posix()
        inspected = _inspect_code_file(fp, rel_posix, "impl")
        if inspected is None:
            continue
        entry, f_tags, _ = inspected
        modules.append(entry)
        code_func_tags.update(f_tags)

    for fp in selected_tests:
        rel_posix = fp.relative_to(root).as_posix()
        inspected = _inspect_code_file(fp, rel_posix, "test")
        if inspected is None:
            continue
        entry, _, r_tags = inspected
        tests.append(entry)
        code_req_tags.update(r_tags)

    docs = _collect_docs(root, config.exclude)
    existing = _collect_existing_spurolabe_state(root, config, has_config)
    existing["code_func_tags"] = sorted(code_func_tags)
    existing["code_req_tags"] = sorted(code_req_tags)

    return {
        "schema_version": DISCOVER_SCHEMA_VERSION,
        "workspace_root": str(root),
        "has_config": has_config,
        "configured_layout": {
            "src_paths": list(configured_src),
            "test_paths": list(configured_tests),
            "model_language": config.model_language,
        },
        "detected_layout": {
            "src_paths": detected_layout.src_paths,
            "test_paths": detected_layout.test_paths,
            "test_runners": detected_layout.test_runners,
        },
        "scopes": [p.relative_to(root).as_posix() for p in resolved_scopes],
        "scale": {
            "source_files": len(impl_paths),
            "test_files": len(test_paths),
            "doc_files": len(docs),
            "recommended_strategy": "full" if len(impl_paths) <= 30 else "incremental",
        },
        "languages": dict(sorted(language_counts.items())),
        "existing_spurolabe": existing,
        "docs": docs,
        "modules": modules,
        "tests": tests,
        "truncated": {
            "files_truncated": files_truncated,
            "total_discovered_files": total_discovered,
            "max_files": max_files,
        },
    }


def format_discovery_summary(payload: dict[str, Any]) -> str:
    """Format a discover_project payload into a concise human-readable terminal summary."""
    scale = payload["scale"]
    detected = payload["detected_layout"]
    configured = payload["configured_layout"]
    existing = payload["existing_spurolabe"]
    langs = payload["languages"]
    lang_str = ", ".join(f"{k}={v}" for k, v in langs.items()) if langs else "none"

    lines = [
        f"Workspace: {payload['workspace_root']}",
        (
            f"Scale: source={scale['source_files']}, tests={scale['test_files']}, "
            f"docs={scale['doc_files']} -> recommended_strategy={scale['recommended_strategy']}"
        ),
        f"Languages: {lang_str}",
        f"Configured Paths: src={configured['src_paths']}, tests={configured['test_paths']}",
        f"Detected Paths:   src={detected['src_paths']}, tests={detected['test_paths']}",
        (
            f"Existing Spurolabe: config={existing['has_config']}, "
            f"models={len(existing['model_files'])}, "
            f"model_ids(FUNC={len(existing['existing_func_ids'])}, "
            f"REQ={len(existing['existing_req_ids'])}), "
            f"code_tags(@func={len(existing['code_func_tags'])}, "
            f"@req={len(existing['code_req_tags'])})"
        ),
    ]
    if detected["test_runners"]:
        runners_str = ", ".join(
            f"{runner['name']} ({runner['junit_command']})" for runner in detected["test_runners"]
        )
        lines.append(f"Test Runners: {runners_str}")
    if payload["docs"]:
        doc_paths = ", ".join(doc["path"] for doc in payload["docs"][:6])
        more = f" (+{len(payload['docs']) - 6} more)" if len(payload["docs"]) > 6 else ""
        lines.append(f"Docs: {doc_paths}{more}")
    if payload["truncated"]["files_truncated"]:
        lines.append(
            f"Note: output truncated at max_files={payload['truncated']['max_files']} "
            f"(total discovered={payload['truncated']['total_discovered_files']})."
        )
    return "\n".join(lines)
