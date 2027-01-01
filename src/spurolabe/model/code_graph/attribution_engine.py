"""Language-agnostic bottom-up reachability attribution engine."""

from __future__ import annotations

import fnmatch
from collections import deque
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from spurolabe.config import CodeAttributionConfig
from spurolabe.model.code_graph.base import FallbackExtractor, LanguageExtractor, make_diagnostic
from spurolabe.model.code_graph.coverage_parser import parse_coverage_reports
from spurolabe.model.code_graph.cpp_extractor import CppExtractor
from spurolabe.model.code_graph.python_extractor import PythonExtractor
from spurolabe.model.code_graph.rust_extractor import RustExtractor
from spurolabe.model.code_graph.ts_extractor import TypeScriptExtractor
from spurolabe.model.code_graph.types import CodeAttributionResult, FileSymbolGraph, SymbolNode
from spurolabe.model.code_scanner import (
    IGNORED_EXTENSIONS,
    is_glob_pattern,
    resolve_root_files,
)
from spurolabe.model.project_discoverer import EXTENSION_TO_LANGUAGE

_TS_PROBE_EXTS: tuple[str, ...] = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs")
_FINDING_PRIORITY: dict[str, int] = {
    "U2_UNMODELED_ENTRYPOINT": 0,
    "U1_UNMODELED_FILE": 1,
    "U3_UNMODELED_FUNCTION": 2,
    "U4_UNCOVERED_BEHAVIOR": 3,
}
_CONSTRUCTOR_NAMES = frozenset({"__init__", "__post_init__", "constructor"})


def _build_extractor_registry() -> dict[str, LanguageExtractor]:
    """Instantiate one extractor per supported Tree-sitter language family."""
    registry: dict[str, LanguageExtractor] = {}
    for extractor in (
        PythonExtractor(),
        TypeScriptExtractor(),
        RustExtractor(),
        CppExtractor(),
    ):
        for ext in extractor.extensions:
            registry[ext] = extractor
    return registry


_EXTRACTORS = _build_extractor_registry()


def _matches_ignore_pattern(rel_posix: str, patterns: Sequence[str]) -> bool:
    """Match repo-relative POSIX path against glob patterns including leading `**/`."""
    path_obj = PurePosixPath(rel_posix)
    for raw_pat in patterns:
        pat = raw_pat.strip().replace("\\", "/")
        if not pat:
            continue
        if fnmatch.fnmatch(rel_posix, pat) or path_obj.match(pat):
            return True
        if pat.startswith("**/"):
            stripped = pat[3:]
            if fnmatch.fnmatch(rel_posix, stripped) or path_obj.match(stripped):
                return True
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
                return True
    return False


def matches_ignore_pattern(rel_posix: str, patterns: Sequence[str]) -> bool:
    """Public wrapper matching a repo-relative POSIX path against ignore globs."""
    return _matches_ignore_pattern(rel_posix, patterns)


def _resolve_import_target_files(
    source_file: str,
    language: str,
    specifier: str,
    all_files: set[str],
    src_roots_rel: list[str],
) -> list[str]:
    """Resolve an import/include/use specifier to one or more known workspace files."""
    if not specifier:
        return []
    src_parent = PurePosixPath(source_file).parent
    candidates: list[str] = []

    if language == "python":
        dots = len(specifier) - len(specifier.lstrip("."))
        mod_part = specifier[dots:].replace(".", "/")
        bases: list[PurePosixPath] = []
        if dots > 0:
            anchor = src_parent
            for _ in range(dots - 1):
                anchor = anchor.parent
            bases.append(anchor / mod_part if mod_part else anchor)
        else:
            bases.append(PurePosixPath(mod_part))
            for root_rel in src_roots_rel:
                root_p = PurePosixPath(root_rel)
                bases.append(root_p / mod_part)
                # When src_paths points directly at a package dir (e.g. "src/spurolabe"),
                # absolute imports like `spurolabe.config` resolve from its parent ("src").
                if root_p.name and root_p.parent != root_p:
                    bases.append(root_p.parent / mod_part)
        for base in bases:
            base_str = base.as_posix().lstrip("./")
            for cand in (f"{base_str}.py", f"{base_str}.pyi", f"{base_str}/__init__.py"):
                if cand in all_files and cand not in candidates:
                    candidates.append(cand)
        return candidates

    if language in ("typescript", "javascript"):
        if not specifier.startswith("."):
            return []
        joined = _normalize_relative_posix(src_parent, specifier)
        if joined in all_files:
            return [joined]
        # Handle TS NodeNext style imports referencing .js for .ts/.tsx source files.
        stem = joined
        for js_ext in (".js", ".jsx", ".mjs", ".cjs"):
            if joined.endswith(js_ext):
                stem = joined[: -len(js_ext)]
                break
        for ext in _TS_PROBE_EXTS:
            for cand in (f"{stem}{ext}", f"{joined}/index{ext}"):
                if cand in all_files and cand not in candidates:
                    candidates.append(cand)
        return candidates

    if language == "rust":
        cleaned = specifier.strip()
        if cleaned.startswith("crate::"):
            parts = cleaned[len("crate::") :].split("::")
            for root_rel in src_roots_rel:
                base = PurePosixPath(root_rel).joinpath(*parts).as_posix()
                for cand in (f"{base}.rs", f"{base}/mod.rs"):
                    if cand in all_files and cand not in candidates:
                        candidates.append(cand)
        elif cleaned.startswith("super::"):
            parts = cleaned[len("super::") :].split("::")
            base = _normalize_relative_posix(src_parent.parent, "/".join(parts))
            for cand in (f"{base}.rs", f"{base}/mod.rs"):
                if cand in all_files and cand not in candidates:
                    candidates.append(cand)
        elif cleaned.startswith("self::"):
            parts = cleaned[len("self::") :].split("::")
            base = _normalize_relative_posix(src_parent, "/".join(parts))
            for cand in (f"{base}.rs", f"{base}/mod.rs"):
                if cand in all_files and cand not in candidates:
                    candidates.append(cand)
        else:
            parts = cleaned.split("::")
            base_local = _normalize_relative_posix(src_parent, "/".join(parts))
            for cand in (f"{base_local}.rs", f"{base_local}/mod.rs"):
                if cand in all_files and cand not in candidates:
                    candidates.append(cand)
            if not candidates:
                for root_rel in src_roots_rel:
                    base = PurePosixPath(root_rel).joinpath(*parts).as_posix()
                    for cand in (f"{base}.rs", f"{base}/mod.rs"):
                        if cand in all_files and cand not in candidates:
                            candidates.append(cand)
        return candidates

    if language == "cpp":
        rel_cand = _normalize_relative_posix(src_parent, specifier)
        if rel_cand in all_files:
            candidates.append(rel_cand)
        for root_rel in src_roots_rel:
            root_cand = _normalize_relative_posix(PurePosixPath(root_rel), specifier)
            if root_cand in all_files and root_cand not in candidates:
                candidates.append(root_cand)
        return candidates

    return candidates


def _normalize_relative_posix(base_dir: PurePosixPath, rel_spec: str) -> str:
    """Resolve '.' and '..' segments purely lexically using POSIX separators."""
    combined = f"{base_dir.as_posix()}/{rel_spec}" if str(base_dir) not in ("", ".") else rel_spec
    parts: list[str] = []
    for part in combined.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)


def _is_ctor_or_dtor(sym: SymbolNode, class_name: str) -> bool:
    """Return True if sym is a constructor or destructor belonging to class_name."""
    if sym.name in _CONSTRUCTOR_NAMES:
        return True
    if sym.language == "cpp" and (sym.name == class_name or sym.name == f"~{class_name}"):
        return True
    return False


def _compute_symbol_line_coverage(
    sym: SymbolNode,
    file_line_hits: dict[int, int],
    child_spans: list[tuple[int, int]],
) -> tuple[int, int]:
    """Count (hit_lines, total_lines) for a symbol body, excluding nested child symbols.

    Uses body_start_line when strictly below sym.line so Python import-time hits on a
    `def` header line never mask an unexecuted function body.
    """
    start = (
        sym.body_start_line
        if (sym.body_start_line is not None and sym.body_start_line > sym.line)
        else sym.line
    )
    end = max(start, sym.end_line)
    total_lines = 0
    hit_lines = 0
    for line_no, hits in file_line_hits.items():
        if not (start <= line_no <= end):
            continue
        if any(c_start <= line_no <= c_end for c_start, c_end in child_spans):
            continue
        total_lines += 1
        if hits > 0:
            hit_lines += 1
    return hit_lines, total_lines


def _build_file_coverage_detail(file_line_hits: dict[int, int] | None) -> dict[str, Any]:
    """Aggregate dynamic coverage status across all instrumented lines in a file."""
    if file_line_hits is None:
        return {
            "status": "not_collected",
            "hit_lines": None,
            "total_lines": None,
            "reaching_func_ids": [],
            "linked_req_ids": [],
        }
    total_lines = len(file_line_hits)
    hit_lines = sum(1 for h in file_line_hits.values() if h > 0)
    status = "covered" if hit_lines > 0 else ("uncovered" if total_lines > 0 else "not_collected")
    return {
        "status": status,
        "hit_lines": hit_lines,
        "total_lines": total_lines,
        "reaching_func_ids": [],
        "linked_req_ids": [],
    }


def _build_symbol_coverage_detail(
    sym: SymbolNode,
    file_line_hits: dict[int, int] | None,
    child_spans: list[tuple[int, int]],
    *,
    reaching_func_ids: list[str] | None = None,
    linked_req_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Build DynamicCoverageDetail for a symbol using its body line range."""
    if file_line_hits is None:
        return {
            "status": "not_collected",
            "hit_lines": None,
            "total_lines": None,
            "reaching_func_ids": list(reaching_func_ids or ()),
            "linked_req_ids": list(linked_req_ids or ()),
        }
    hit_lines, total_lines = _compute_symbol_line_coverage(sym, file_line_hits, child_spans)
    status = "covered" if hit_lines > 0 else ("uncovered" if total_lines > 0 else "not_collected")
    return {
        "status": status,
        "hit_lines": hit_lines,
        "total_lines": total_lines,
        "reaching_func_ids": list(reaching_func_ids or ()),
        "linked_req_ids": list(linked_req_ids or ()),
    }


# @func FUNC-MOD-0012
def analyze_code_attribution(
    workspace_root: Path | str,
    *,
    src_paths: Sequence[str],
    test_paths: Sequence[str],
    exclude: Sequence[str],
    valid_func_ids: set[str],
    config: CodeAttributionConfig,
    git_changed_files: Sequence[str] = (),
    coverage_patterns: Sequence[str] | None = None,
    explicit_coverage_patterns: bool = False,
    func_to_req_ids: dict[str, list[str]] | None = None,
) -> CodeAttributionResult:
    """Build multi-language symbol graphs and evaluate bottom-up @func reachability attribution."""
    if config.mode == "off":
        return CodeAttributionResult(payload=None, diagnostics=[], file_func_map={})

    root = Path(workspace_root).resolve()

    # 1. Discover implementation files under src_paths (test_paths overrides src_paths on overlap).
    test_file_set = set(resolve_root_files(root, test_paths, exclude))
    src_roots_rel: list[str] = []
    for raw_root in src_paths:
        if not isinstance(raw_root, str) or not raw_root.strip() or is_glob_pattern(raw_root):
            continue
        candidate = Path(raw_root.strip())
        candidate = (root / candidate if not candidate.is_absolute() else candidate).resolve()
        if candidate.is_dir():
            try:
                rel_r = candidate.relative_to(root).as_posix()
                if rel_r not in src_roots_rel:
                    src_roots_rel.append(rel_r)
            except ValueError:
                pass

    impl_files: list[Path] = [
        fp
        for fp in resolve_root_files(root, src_paths, exclude)
        if fp.suffix.lower() not in IGNORED_EXTENSIONS and fp not in test_file_set
    ]

    # 2. Extract FileSymbolGraph for every implementation file.
    graphs: dict[str, FileSymbolGraph] = {}
    diagnostics: list[dict[str, Any]] = []
    for fp in impl_files:
        rel_posix = fp.relative_to(root).as_posix()
        try:
            raw_text = fp.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        ext = fp.suffix.lower()
        extractor: LanguageExtractor | None = _EXTRACTORS.get(ext)
        if extractor is None:
            fallback = FallbackExtractor()
            fallback.language = EXTENSION_TO_LANGUAGE.get(ext, "unknown")
            graph = fallback.extract_file(rel_posix, raw_text)
        else:
            graph = extractor.extract_file(rel_posix, raw_text)
        graphs[rel_posix] = graph
        diagnostics.extend(graph.diagnostics)

    all_files = set(graphs.keys())
    sym_by_id: dict[str, SymbolNode] = {}
    syms_by_file: dict[str, list[SymbolNode]] = {}
    syms_by_file_name: dict[tuple[str, str], list[SymbolNode]] = {}
    syms_by_impl_target: dict[tuple[str, str], list[SymbolNode]] = {}
    children_by_parent: dict[str, list[str]] = {}
    classes_by_name: dict[str, list[SymbolNode]] = {}

    for rel_posix, graph in graphs.items():
        syms_by_file[rel_posix] = graph.symbols
        for sym in graph.symbols:
            sym_by_id[sym.symbol_id] = sym
            syms_by_file_name.setdefault((rel_posix, sym.name), []).append(sym)
            if sym.impl_target:
                syms_by_impl_target.setdefault((rel_posix, sym.impl_target), []).append(sym)
                classes_by_name.setdefault(sym.impl_target, [])
            if sym.parent_symbol_id:
                children_by_parent.setdefault(sym.parent_symbol_id, []).append(sym.symbol_id)
            if sym.kind in ("class", "type_only"):
                classes_by_name.setdefault(sym.name, []).append(sym)

    # 3. Resolve cross-file imports & re-exports with cycle protection.
    # Maps file -> local_name -> list[SymbolNode]
    imported_env: dict[str, dict[str, list[SymbolNode]]] = {}
    # Maps file -> list[target_file] for wildcard imports / C++ includes / Rust mod files
    wildcard_files: dict[str, list[str]] = {}

    exports_cache: dict[str, dict[str, list[SymbolNode]]] = {}

    def resolve_exports(file_path: str, in_stack: set[str]) -> dict[str, list[SymbolNode]]:
        if file_path in exports_cache:
            return exports_cache[file_path]
        if file_path in in_stack:
            return {}
        graph = graphs.get(file_path)
        if graph is None:
            return {}
        in_stack.add(file_path)
        exported: dict[str, list[SymbolNode]] = {}
        for sym in graph.symbols:
            if sym.visibility == "public":
                exported.setdefault(sym.name, []).append(sym)
        for imp in graph.imports:
            if not imp.is_reexport:
                continue
            targets = _resolve_import_target_files(
                file_path, graph.language, imp.module_specifier, all_files, src_roots_rel
            )
            for tgt_file in targets:
                sub = resolve_exports(tgt_file, in_stack)
                if imp.is_wildcard:
                    for name, syms in sub.items():
                        exported.setdefault(name, []).extend(syms)
                elif imp.imported_name == "*":
                    # Re-exporting a submodule name itself.
                    for sym in graphs[tgt_file].symbols:
                        if sym.visibility == "public":
                            exported.setdefault(sym.name, []).append(sym)
                else:
                    for sym in sub.get(imp.imported_name, []):
                        exported.setdefault(imp.local_name, []).append(sym)
        in_stack.discard(file_path)
        exports_cache[file_path] = exported
        return exported

    for rel_posix, graph in graphs.items():
        env: dict[str, list[SymbolNode]] = {}
        w_files: list[str] = []
        for imp in graph.imports:
            targets = _resolve_import_target_files(
                rel_posix, graph.language, imp.module_specifier, all_files, src_roots_rel
            )
            for tgt_file in targets:
                if imp.is_wildcard:
                    if tgt_file not in w_files:
                        w_files.append(tgt_file)
                    tgt_exports = resolve_exports(tgt_file, set())
                    for name, syms in tgt_exports.items():
                        env.setdefault(name, []).extend(syms)
                elif imp.imported_name == "*":
                    # Module/namespace import (e.g. `import mod` or `mod foo;`).
                    if tgt_file not in w_files:
                        w_files.append(tgt_file)
                    for sym in graphs[tgt_file].symbols:
                        if sym.visibility == "public":
                            env.setdefault(f"{imp.local_name}.{sym.name}", []).append(sym)
                elif imp.imported_name == "default":
                    defaults = [s for s in graphs[tgt_file].symbols if s.is_entrypoint]
                    if not defaults:
                        defaults = [s for s in graphs[tgt_file].symbols if s.visibility == "public"]
                    env.setdefault(imp.local_name, []).extend(defaults)
                else:
                    # Direct symbol or re-exported symbol from tgt_file.
                    direct = syms_by_file_name.get((tgt_file, imp.imported_name), [])
                    if direct:
                        env.setdefault(imp.local_name, []).extend(direct)
                    else:
                        tgt_exports = resolve_exports(tgt_file, set())
                        env.setdefault(imp.local_name, []).extend(
                            tgt_exports.get(imp.imported_name, [])
                        )
        imported_env[rel_posix] = env
        wildcard_files[rel_posix] = w_files

    # Build resolved adjacency list: sym_id -> set[target_sym_id].
    outgoing: dict[str, set[str]] = {}
    # Track module-level top-level references per file (used when a file has attributed symbols).
    module_top_refs: dict[str, set[str]] = {}

    def _resolve_ref_targets(
        rel_posix: str,
        env: dict[str, list[SymbolNode]],
        w_files: list[str],
        target_name: str,
        receiver_name: str | None,
        ref_kind: str,
        from_sym_id: str | None,
    ) -> set[str]:
        targets_ids: set[str] = set()
        if receiver_name:
            for sym in env.get(f"{receiver_name}.{target_name}", []):
                targets_ids.add(sym.symbol_id)
            for sym in syms_by_impl_target.get((rel_posix, receiver_name), []):
                if sym.name == target_name:
                    targets_ids.add(sym.symbol_id)
            for recv_sym in env.get(receiver_name, []):
                for child_id in children_by_parent.get(recv_sym.symbol_id, []):
                    if sym_by_id[child_id].name == target_name:
                        targets_ids.add(child_id)
                for m_sym in syms_by_impl_target.get((recv_sym.file, recv_sym.name), []):
                    if m_sym.name == target_name:
                        targets_ids.add(m_sym.symbol_id)
            if from_sym_id is not None:
                from_sym = sym_by_id.get(from_sym_id)
                if from_sym is not None and receiver_name in ("self", "this", "cls"):
                    owner_id = from_sym.parent_symbol_id
                    if owner_id:
                        for sib_id in children_by_parent.get(owner_id, []):
                            if sym_by_id[sib_id].name == target_name:
                                targets_ids.add(sib_id)
                    if from_sym.impl_target:
                        for m_sym in syms_by_impl_target.get((rel_posix, from_sym.impl_target), []):
                            if m_sym.name == target_name:
                                targets_ids.add(m_sym.symbol_id)
            if not targets_ids and ref_kind == "call":
                for sym in syms_by_file_name.get((rel_posix, target_name), []):
                    if sym.kind == "method":
                        targets_ids.add(sym.symbol_id)
                for w_file in w_files:
                    for sym in syms_by_file_name.get((w_file, target_name), []):
                        if sym.kind == "method":
                            targets_ids.add(sym.symbol_id)
        else:
            local_matches = syms_by_file_name.get((rel_posix, target_name), [])
            for sym in local_matches:
                targets_ids.add(sym.symbol_id)
            env_matches = env.get(target_name, [])
            for sym in env_matches:
                targets_ids.add(sym.symbol_id)
            if not local_matches and not env_matches:
                for w_file in w_files:
                    for sym in syms_by_file_name.get((w_file, target_name), []):
                        targets_ids.add(sym.symbol_id)
        return targets_ids

    for rel_posix, graph in graphs.items():
        env = imported_env[rel_posix]
        w_files = wildcard_files[rel_posix]
        bindings = graph.module_bindings
        for ref in graph.references:
            if ref.from_symbol_id is None:
                top_targets = _resolve_ref_targets(
                    rel_posix, env, w_files, ref.target_name, ref.receiver_name, ref.ref_kind, None
                )
                if top_targets:
                    module_top_refs.setdefault(rel_posix, set()).update(top_targets)
                continue

            targets_ids = _resolve_ref_targets(
                rel_posix,
                env,
                w_files,
                ref.target_name,
                ref.receiver_name,
                ref.ref_kind,
                ref.from_symbol_id,
            )
            # Follow module-level variable bindings (e.g. `_EXTRACTORS = _build_extractor_registry`
            # or React Flow `const nodeTypes = { component: ComponentNode }`).
            if not ref.receiver_name and ref.target_name in bindings:
                seen_vars: set[str] = {ref.target_name}
                var_queue: deque[str] = deque(bindings[ref.target_name])
                while var_queue:
                    bound_name = var_queue.popleft()
                    targets_ids.update(
                        _resolve_ref_targets(
                            rel_posix,
                            env,
                            w_files,
                            bound_name,
                            None,
                            "value_ref",
                            ref.from_symbol_id,
                        )
                    )
                    if bound_name in bindings and bound_name not in seen_vars:
                        seen_vars.add(bound_name)
                        var_queue.extend(bindings[bound_name])

            if targets_ids:
                outgoing.setdefault(ref.from_symbol_id, set()).update(targets_ids)

    # 4. Attribution closure: direct -> lexical/owner -> transitive BFS + upward class ownership.
    reaching_funcs: dict[str, set[str]] = {}
    status_by_sym: dict[str, str] = {}
    queue: deque[str] = deque()

    def grant(sym_id: str, funcs: set[str], new_status: str) -> bool:
        if not funcs:
            return False
        existing = reaching_funcs.get(sym_id)
        if existing is None:
            reaching_funcs[sym_id] = set(funcs)
            status_by_sym[sym_id] = new_status
            queue.append(sym_id)
            return True
        before = len(existing)
        existing.update(funcs)
        if len(existing) > before:
            queue.append(sym_id)
            return True
        return False

    # Seed direct @func tags matching valid_func_ids.
    for sym_id, sym in sym_by_id.items():
        valid_tags = {fid for fid in sym.func_tags if fid in valid_func_ids}
        if valid_tags:
            grant(sym_id, valid_tags, "direct")

    # Propagate lexical ownership, Rust/C++ impl ownership, upward class/ctor, and call edges.
    while queue:
        cur_id = queue.popleft()
        cur_sym = sym_by_id[cur_id]
        cur_funcs = reaching_funcs[cur_id]

        # Downward lexical children (class -> methods, outer fn -> nested fn).
        for child_id in children_by_parent.get(cur_id, []):
            grant(child_id, cur_funcs, "lexical")

        # Cross-file/same-file impl owner propagation (Rust `impl Struct` & C++ `Class::method`).
        if cur_sym.kind in ("class", "type_only"):
            for m_sym in syms_by_file_name.get((cur_sym.file, cur_sym.name), []):
                if m_sym.symbol_id != cur_id and m_sym.parent_symbol_id == cur_id:
                    grant(m_sym.symbol_id, cur_funcs, "lexical")
            for m_sym in syms_by_impl_target.get((cur_sym.file, cur_sym.name), []):
                grant(m_sym.symbol_id, cur_funcs, "lexical")
            # Propagate from headers (.hpp) to implementation files (.cpp) that include them.
            for other_file, w_files in wildcard_files.items():
                if cur_sym.file in w_files:
                    for m_sym in syms_by_impl_target.get((other_file, cur_sym.name), []):
                        grant(m_sym.symbol_id, cur_funcs, "lexical")
            # Propagate within same directory for Rust/C++ impl blocks referencing same type.
            cur_dir = PurePosixPath(cur_sym.file).parent
            for other_file, graph in graphs.items():
                if (
                    PurePosixPath(other_file).parent == cur_dir
                    and graph.language == cur_sym.language
                ):
                    for m_sym in syms_by_impl_target.get((other_file, cur_sym.name), []):
                        grant(m_sym.symbol_id, cur_funcs, "lexical")

        # Upward class container & constructor attribution when any method is attributed.
        if cur_sym.kind == "method":
            owner_classes: list[SymbolNode] = []
            if cur_sym.parent_symbol_id and cur_sym.parent_symbol_id in sym_by_id:
                owner_classes.append(sym_by_id[cur_sym.parent_symbol_id])
            elif cur_sym.impl_target:
                for cls_sym in classes_by_name.get(cur_sym.impl_target, []):
                    if cls_sym.file == cur_sym.file or cls_sym.file in wildcard_files.get(
                        cur_sym.file, []
                    ):
                        owner_classes.append(cls_sym)
            for cls_sym in owner_classes:
                grant(cls_sym.symbol_id, cur_funcs, "lexical")
                for sib_id in children_by_parent.get(cls_sym.symbol_id, []):
                    sib = sym_by_id[sib_id]
                    if _is_ctor_or_dtor(sib, cls_sym.name):
                        grant(sib_id, cur_funcs, "lexical")
                if cls_sym.language == "cpp":
                    for m_sym in syms_by_impl_target.get((cur_sym.file, cls_sym.name), []):
                        if _is_ctor_or_dtor(m_sym, cls_sym.name):
                            grant(m_sym.symbol_id, cur_funcs, "lexical")

        # Transitive call / JSX / value_ref edges.
        for tgt_id in outgoing.get(cur_id, set()):
            grant(tgt_id, cur_funcs, "transitive")

        # Propagate module-level initialization registrations (e.g. hljs.registerLanguage(...))
        # once at least one symbol in the file is attributed.
        for tgt_id in module_top_refs.get(cur_sym.file, set()):
            if sym_by_id[tgt_id].file == cur_sym.file and not sym_by_id[tgt_id].is_entrypoint:
                grant(tgt_id, cur_funcs, "transitive")

    # 5. Parse optional Cobertura XML / LCOV dynamic coverage reports.
    effective_cov_patterns = (
        config.coverage_reports if coverage_patterns is None else coverage_patterns
    )
    cov_result = parse_coverage_reports(
        root,
        effective_cov_patterns,
        known_files=all_files,
        src_paths=src_paths,
        explicit_patterns=explicit_coverage_patterns,
    )
    diagnostics.extend(cov_result.diagnostics)
    cov_enabled = bool(cov_result.report_paths)
    req_map = func_to_req_ids or {}

    def _child_spans_for(sym_id: str) -> list[tuple[int, int]]:
        return [
            (sym_by_id[cid].line, sym_by_id[cid].end_line)
            for cid in children_by_parent.get(sym_id, [])
            if cid in sym_by_id
        ]

    # 6. Evaluate ignore overrides, metrics, findings, and file_func_map.
    changed_set = set(git_changed_files)
    ignored_entries: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    file_func_map: dict[str, list[str]] = {}
    non_executable_files: list[str] = []
    all_symbols_ignored_files: list[str] = []

    total_files = 0
    modeled_files = 0
    unmodeled_files = 0
    ignored_files = 0
    total_exec = 0
    direct_count = 0
    lexical_count = 0
    transitive_count = 0
    ignored_sym_count = 0
    unmodeled_sym_count = 0
    unmodeled_entry_count = 0
    uncovered_attributed_count = 0

    for rel_posix in sorted(graphs.keys()):
        graph = graphs[rel_posix]
        exec_syms = [s for s in graph.symbols if s.is_executable]
        if not exec_syms:
            if graph.file_ignore_reason is not None:
                ignored_entries.append(
                    {
                        "file": rel_posix,
                        "line": graph.file_ignore_line or 1,
                        "symbol": None,
                        "scope": "file",
                        "reason": graph.file_ignore_reason,
                    }
                )
            non_executable_files.append(rel_posix)
            continue
        total_files += 1

        is_config_ignored = _matches_ignore_pattern(rel_posix, config.ignore)
        file_ignore_reason = graph.file_ignore_reason
        if file_ignore_reason is not None:
            ignored_entries.append(
                {
                    "file": rel_posix,
                    "line": graph.file_ignore_line or 1,
                    "symbol": None,
                    "scope": "file",
                    "reason": file_ignore_reason,
                }
            )

        file_funcs: set[str] = set()
        file_has_attributed = False
        file_unmodeled_syms: list[SymbolNode] = []
        file_line_hits = cov_result.file_lines.get(rel_posix) if cov_enabled else None
        is_ignored_file = is_config_ignored or file_ignore_reason is not None
        in_scope = config.scope == "all" or rel_posix in changed_set
        is_changed = rel_posix in changed_set

        for sym in exec_syms:
            total_exec += 1
            sym_funcs = reaching_funcs.get(sym.symbol_id)
            if sym_funcs:
                file_has_attributed = True
                file_funcs.update(sym_funcs)
                st = status_by_sym.get(sym.symbol_id, "transitive")
                if st == "direct":
                    direct_count += 1
                elif st == "lexical":
                    lexical_count += 1
                else:
                    transitive_count += 1

                # Detect attributed executable behaviors with 0 hit lines in collected files.
                if (
                    cov_enabled
                    and not is_ignored_file
                    and file_line_hits is not None
                    and sym.kind in ("function", "method", "component")
                ):
                    c_spans = _child_spans_for(sym.symbol_id)
                    hit_lines, total_lines = _compute_symbol_line_coverage(
                        sym, file_line_hits, c_spans
                    )
                    if total_lines > 0 and hit_lines == 0:
                        uncovered_attributed_count += 1
                        if in_scope:
                            sorted_funcs = sorted(sym_funcs)
                            linked_reqs = sorted(
                                {rid for fid in sorted_funcs for rid in req_map.get(fid, [])}
                            )
                            findings.append(
                                {
                                    "finding_id": f"{sym.symbol_id}::uncovered",
                                    "code": "U4_UNCOVERED_BEHAVIOR",
                                    "kind": "uncovered_behavior",
                                    "file": rel_posix,
                                    "line": sym.line,
                                    "end_line": sym.end_line,
                                    "symbol": sym.qualified_name,
                                    "visibility": sym.visibility,
                                    "language": sym.language,
                                    "is_changed_in_git": is_changed,
                                    "dynamic_coverage": {
                                        "status": "uncovered",
                                        "hit_lines": 0,
                                        "total_lines": total_lines,
                                        "reaching_func_ids": sorted_funcs,
                                        "linked_req_ids": linked_reqs,
                                    },
                                }
                            )
                continue

            if sym.ignore_reason is not None:
                ignored_sym_count += 1
                ignored_entries.append(
                    {
                        "file": rel_posix,
                        "line": sym.line,
                        "symbol": sym.qualified_name,
                        "scope": "symbol",
                        "reason": sym.ignore_reason,
                    }
                )
                continue

            if is_ignored_file:
                ignored_sym_count += 1
                continue

            unmodeled_sym_count += 1
            if sym.is_entrypoint:
                unmodeled_entry_count += 1
            file_unmodeled_syms.append(sym)

        if file_funcs:
            file_func_map[rel_posix] = sorted(file_funcs)

        all_symbols_ignored = (
            (not is_ignored_file) and (not file_has_attributed) and (not file_unmodeled_syms)
        )
        if is_ignored_file or all_symbols_ignored:
            ignored_files += 1
            if all_symbols_ignored:
                all_symbols_ignored_files.append(rel_posix)
            continue

        if file_has_attributed:
            modeled_files += 1
        else:
            unmodeled_files += 1

        if not in_scope:
            continue

        file_cov_detail = _build_file_coverage_detail(file_line_hits) if cov_enabled else None

        if config.mode == "file":
            if not file_has_attributed:
                findings.append(
                    {
                        "finding_id": f"{rel_posix}::<file>",
                        "code": "U1_UNMODELED_FILE",
                        "kind": "file",
                        "file": rel_posix,
                        "line": exec_syms[0].line,
                        "end_line": exec_syms[-1].end_line,
                        "symbol": None,
                        "visibility": "public",
                        "language": graph.language,
                        "is_changed_in_git": is_changed,
                        "dynamic_coverage": file_cov_detail,
                    }
                )
            continue

        # reachability mode
        if not file_has_attributed:
            findings.append(
                {
                    "finding_id": f"{rel_posix}::<file>",
                    "code": "U1_UNMODELED_FILE",
                    "kind": "file",
                    "file": rel_posix,
                    "line": exec_syms[0].line,
                    "end_line": exec_syms[-1].end_line,
                    "symbol": None,
                    "visibility": "public",
                    "language": graph.language,
                    "is_changed_in_git": is_changed,
                    "dynamic_coverage": file_cov_detail,
                }
            )
            # Still highlight explicit entrypoints in an unmodeled file.
            for sym in file_unmodeled_syms:
                if sym.is_entrypoint:
                    sym_cov = (
                        _build_symbol_coverage_detail(
                            sym, file_line_hits, _child_spans_for(sym.symbol_id)
                        )
                        if cov_enabled
                        else None
                    )
                    findings.append(
                        {
                            "finding_id": sym.symbol_id,
                            "code": "U2_UNMODELED_ENTRYPOINT",
                            "kind": "entrypoint",
                            "file": rel_posix,
                            "line": sym.line,
                            "end_line": sym.end_line,
                            "symbol": sym.qualified_name,
                            "visibility": sym.visibility,
                            "language": sym.language,
                            "is_changed_in_git": is_changed,
                            "dynamic_coverage": sym_cov,
                        }
                    )
        else:
            for sym in file_unmodeled_syms:
                code = "U2_UNMODELED_ENTRYPOINT" if sym.is_entrypoint else "U3_UNMODELED_FUNCTION"
                kind = "entrypoint" if sym.is_entrypoint else "function"
                sym_cov = (
                    _build_symbol_coverage_detail(
                        sym, file_line_hits, _child_spans_for(sym.symbol_id)
                    )
                    if cov_enabled
                    else None
                )
                findings.append(
                    {
                        "finding_id": sym.symbol_id,
                        "code": code,
                        "kind": kind,
                        "file": rel_posix,
                        "line": sym.line,
                        "end_line": sym.end_line,
                        "symbol": sym.qualified_name,
                        "visibility": sym.visibility,
                        "language": sym.language,
                        "is_changed_in_git": is_changed,
                        "dynamic_coverage": sym_cov,
                    }
                )

    findings.sort(
        key=lambda item: (
            _FINDING_PRIORITY.get(item["code"], 9),
            item["file"],
            item["line"],
            item["finding_id"],
        )
    )
    ignored_entries.sort(key=lambda item: (item["file"], item["line"], item["symbol"] or ""))

    unmodeled_severity = "error" if config.enforcement == "fail" else "warning"
    cov_severity = "error" if config.coverage_enforcement == "fail" else "warning"
    for item in findings:
        label = item["symbol"] or item["file"]
        if item["code"] == "U4_UNCOVERED_BEHAVIOR":
            dc = item.get("dynamic_coverage") or {}
            total_l = dc.get("total_lines", 0)
            diagnostics.append(
                make_diagnostic(
                    code=item["code"],
                    message=f"Attributed behavior '{label}' has 0/{total_l} covered lines.",
                    rel_posix=item["file"],
                    line=item["line"],
                    severity=cov_severity,
                )
            )
        else:
            diagnostics.append(
                make_diagnostic(
                    code=item["code"],
                    message=f"Unmodeled {item['kind']} '{label}' has no @func attribution.",
                    rel_posix=item["file"],
                    line=item["line"],
                    severity=unmodeled_severity,
                )
            )

    cov_summary: dict[str, Any] | None = None
    if cov_enabled:
        summary_files = [f for f in sorted(cov_result.file_lines.keys()) if f in graphs]
        if not summary_files:
            summary_files = sorted(cov_result.file_lines.keys())
        lines_total = sum(len(cov_result.file_lines[f]) for f in summary_files)
        lines_covered = sum(
            1 for f in summary_files for h in cov_result.file_lines[f].values() if h > 0
        )
        line_rate = round(lines_covered / lines_total, 4) if lines_total > 0 else 1.0
        cov_summary = {
            "lines_total": lines_total,
            "lines_covered": lines_covered,
            "line_rate": line_rate,
            "uncovered_attributed_symbols": uncovered_attributed_count,
        }

    accounted = direct_count + lexical_count + transitive_count + ignored_sym_count
    if total_exec > 0:
        ratio_bps = (accounted * 10000) // total_exec
        if unmodeled_sym_count > 0 and ratio_bps >= 10000:
            ratio_bps = 9999
        attribution_ratio = ratio_bps / 10000
    else:
        attribution_ratio = 1.0

    payload: dict[str, Any] = {
        "policy": {
            "mode": config.mode,
            "scope": config.scope,
            "enforcement": config.enforcement,
            "coverage_enforcement": config.coverage_enforcement,
        },
        "metrics": {
            "total_files": total_files,
            "modeled_files": modeled_files,
            "unmodeled_files": unmodeled_files,
            "ignored_files": ignored_files,
            "total_executable_symbols": total_exec,
            "direct_symbols": direct_count,
            "lexical_symbols": lexical_count,
            "transitive_symbols": transitive_count,
            "ignored_symbols": ignored_sym_count,
            "unmodeled_symbols": unmodeled_sym_count,
            "unmodeled_entrypoints": unmodeled_entry_count,
            "attribution_ratio": attribution_ratio,
        },
        "findings": findings,
        "ignored": ignored_entries,
        "file_func_map": file_func_map,
        "dynamic_coverage": {
            "enabled": cov_enabled,
            "report_paths": list(cov_result.report_paths),
            "summary": cov_summary,
        },
    }

    return CodeAttributionResult(
        payload=payload,
        diagnostics=diagnostics,
        file_func_map=file_func_map,
        non_executable_files=sorted(non_executable_files),
        all_symbols_ignored_files=sorted(all_symbols_ignored_files),
    )
