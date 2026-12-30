"""Tree-sitter Python extractor producing normalized FileSymbolGraph objects."""

from __future__ import annotations

from typing import Any

import tree_sitter_python
from tree_sitter import Language, Parser

from spurolabe.model.code_graph.base import (
    collect_leading_directives,
    extract_file_ignore_directive,
    node_text,
)
from spurolabe.model.code_graph.types import (
    FileSymbolGraph,
    ImportEdge,
    ReferenceEdge,
    SymbolNode,
)
from spurolabe.model.code_scanner import python_comment_lines

_PY_LANGUAGE = Language(tree_sitter_python.language())
_PY_PARSER = Parser(_PY_LANGUAGE)

_NON_EXEC_BASES = frozenset(
    {
        "Protocol",
        "TypedDict",
        "Enum",
        "IntEnum",
        "StrEnum",
        "Flag",
        "IntFlag",
        "NamedTuple",
    }
)
_EXCEPTION_BASES = frozenset(
    {
        "Exception",
        "BaseException",
        "ValueError",
        "RuntimeError",
        "TypeError",
        "KeyError",
        "LookupError",
        "OSError",
        "FileNotFoundError",
        "PermissionError",
    }
)
_ROUTE_DECORATOR_ATTRS = frozenset(
    {
        "command",
        "callback",
        "get",
        "post",
        "put",
        "delete",
        "patch",
        "options",
        "head",
        "route",
        "websocket",
        "api_route",
    }
)
_TOP_LEVEL_EXEC_STMT_TYPES = frozenset(
    {
        "if_statement",
        "for_statement",
        "while_statement",
        "with_statement",
        "try_statement",
        "match_statement",
        "raise_statement",
        "assert_statement",
        "delete_statement",
    }
)
_NON_EXEC_EXPR_TYPES = frozenset(
    {
        "string",
        "assignment",
        "augmented_assignment",
        "type_alias_statement",
    }
)
_BUILTIN_NOISE = frozenset(
    {
        "self",
        "cls",
        "True",
        "False",
        "None",
        "str",
        "int",
        "float",
        "bool",
        "bytes",
        "list",
        "dict",
        "set",
        "tuple",
        "frozenset",
        "object",
        "type",
        "len",
        "range",
        "min",
        "max",
        "sum",
        "any",
        "all",
        "sorted",
        "enumerate",
        "zip",
        "isinstance",
        "issubclass",
        "getattr",
        "setattr",
        "hasattr",
        "super",
        "print",
        "repr",
        "next",
        "iter",
        "Exception",
        "ValueError",
        "TypeError",
        "KeyError",
        "OSError",
        "RuntimeError",
        "FileNotFoundError",
    }
)


def _python_visibility(name: str, *, is_method: bool) -> str:
    """Map Python naming conventions to normalized public/private visibility."""
    if is_method and name.startswith("__") and name.endswith("__"):
        return "public"
    return "private" if name.startswith("_") else "public"


def _decorator_name_parts(dec_node: Any, src: bytes) -> tuple[str, str]:
    """Return (full_text_without_args, leaf_name) for a Python decorator node."""
    inner = dec_node.child_by_field_name("value") or next(
        (c for c in dec_node.named_children if c.type != "comment"), None
    )
    if inner is None:
        return "", ""
    if inner.type == "call":
        fn = inner.child_by_field_name("function")
        if fn is not None:
            inner = fn
    full = node_text(src, inner).strip()
    leaf = full.rsplit(".", 1)[-1]
    return full, leaf


def _extract_class_base_names(class_node: Any, src: bytes) -> list[str]:
    """Extract base class leaf names from a Python class_definition."""
    bases: list[str] = []
    arg_list = class_node.child_by_field_name("superclasses")
    if arg_list is None:
        return bases
    for child in arg_list.named_children:
        if child.type == "keyword_argument":
            continue
        target = child
        if target.type == "subscript":
            val = target.child_by_field_name("value")
            if val is not None:
                target = val
        raw = node_text(src, target).strip()
        if raw:
            bases.append(raw.rsplit(".", 1)[-1])
    return bases


def _has_custom_methods(class_node: Any) -> bool:
    """Return True if class_definition body defines at least one function/method."""
    body = class_node.child_by_field_name("body")
    if body is None:
        return False
    for child in body.named_children:
        target = child
        if target.type == "decorated_definition":
            target = target.child_by_field_name("definition") or target
        if target.type == "function_definition":
            return True
    return False


def _collect_main_guard_calls(root: Any, src: bytes) -> set[str]:
    """Collect function names invoked directly inside `if __name__ == '__main__':`."""
    called: set[str] = set()
    for stmt in root.named_children:
        if stmt.type != "if_statement":
            continue
        cond = stmt.child_by_field_name("condition")
        if cond is None:
            continue
        cond_text = node_text(src, cond).replace("'", '"').replace(" ", "")
        if '__name__=="__main__"' not in cond_text:
            continue
        consequence = stmt.child_by_field_name("consequence")
        if consequence is None:
            continue
        stack = [consequence]
        while stack:
            cur = stack.pop()
            if cur.type == "call":
                fn = cur.child_by_field_name("function")
                if fn is not None and fn.type == "identifier":
                    called.add(node_text(src, fn))
            stack.extend(cur.named_children)
    return called


def _collect_all_exports(root: Any, src: bytes) -> set[str]:
    """Collect string symbol names listed in module-level `__all__ = [...]`."""
    exported: set[str] = set()
    for stmt in root.named_children:
        target = stmt
        if target.type == "expression_statement" and target.named_children:
            target = target.named_children[0]
        if target.type != "assignment":
            continue
        left = target.child_by_field_name("left")
        right = target.child_by_field_name("right")
        if left is None or right is None or node_text(src, left).strip() != "__all__":
            continue
        for item in right.named_children:
            if item.type == "string":
                text = node_text(src, item).strip().strip("\"'")
                if text:
                    exported.add(text)
    return exported


class PythonExtractor:
    """Tree-sitter extractor for .py and .pyi files."""

    extensions: frozenset[str] = frozenset({".py", ".pyi"})
    language: str = "python"

    def extract_file(self, rel_posix: str, raw_text: str) -> FileSymbolGraph:
        """Parse Python source into normalized symbols, imports, and references."""
        source_bytes = raw_text.encode("utf-8")
        lines = raw_text.splitlines()
        py_comments = python_comment_lines(raw_text)
        tree = _PY_PARSER.parse(source_bytes)
        root = tree.root_node

        diagnostics: list[dict[str, Any]] = []
        file_ignore_reason, file_ignore_line = extract_file_ignore_directive(
            lines,
            rel_posix=rel_posix,
            is_python=True,
            py_comments=py_comments,
            diagnostics=diagnostics,
        )

        symbols: list[SymbolNode] = []
        imports: list[ImportEdge] = []
        references: list[ReferenceEdge] = []
        module_bindings: dict[str, list[str]] = {}
        top_level_exec_nodes: list[Any] = []
        all_exports = _collect_all_exports(root, source_bytes)
        main_calls = _collect_main_guard_calls(root, source_bytes)

        # 1. Collect module-level imports (and mark __all__ entries as re-exports).
        for stmt in root.named_children:
            if stmt.type == "import_statement":
                for child in stmt.named_children:
                    if child.type == "dotted_name":
                        mod = node_text(source_bytes, child).strip()
                        local = mod.split(".", 1)[0]
                        imports.append(
                            ImportEdge(
                                local_name=local,
                                module_specifier=mod,
                                imported_name="*",
                                is_reexport=(local in all_exports),
                                is_wildcard=False,
                            )
                        )
                    elif child.type == "aliased_import":
                        name_n = child.child_by_field_name("name")
                        alias_n = child.child_by_field_name("alias")
                        if name_n and alias_n:
                            mod = node_text(source_bytes, name_n).strip()
                            local = node_text(source_bytes, alias_n).strip()
                            imports.append(
                                ImportEdge(
                                    local_name=local,
                                    module_specifier=mod,
                                    imported_name="*",
                                    is_reexport=(local in all_exports),
                                )
                            )
            elif stmt.type == "import_from_statement":
                mod_node = stmt.child_by_field_name("module_name")
                mod_spec = node_text(source_bytes, mod_node).strip() if mod_node else ""
                # Preserve leading relative dots for `from . import foo` where module_name is None.
                if not mod_spec:
                    for ch in stmt.children:
                        if ch.type == "relative_import":
                            mod_spec = node_text(source_bytes, ch).strip()
                            break
                for child in stmt.named_children:
                    if child is mod_node:
                        continue
                    if child.type == "wildcard_import":
                        imports.append(
                            ImportEdge(
                                local_name="*",
                                module_specifier=mod_spec,
                                imported_name="*",
                                is_reexport=bool(all_exports),
                                is_wildcard=True,
                            )
                        )
                    elif child.type == "dotted_name":
                        imported = node_text(source_bytes, child).strip()
                        imports.append(
                            ImportEdge(
                                local_name=imported,
                                module_specifier=mod_spec,
                                imported_name=imported,
                                is_reexport=(imported in all_exports),
                            )
                        )
                    elif child.type == "aliased_import":
                        name_n = child.child_by_field_name("name")
                        alias_n = child.child_by_field_name("alias")
                        if name_n and alias_n:
                            imported = node_text(source_bytes, name_n).strip()
                            local = node_text(source_bytes, alias_n).strip()
                            imports.append(
                                ImportEdge(
                                    local_name=local,
                                    module_specifier=mod_spec,
                                    imported_name=imported,
                                    is_reexport=(local in all_exports),
                                )
                            )

        def collect_references(node: Any, owner_sym_id: str | None) -> None:
            """Walk a subtree collecting calls, attributes, decorators, and value refs."""
            stack: list[tuple[Any, bool]] = [(node, False)]
            while stack:
                cur, is_callee_or_type = stack.pop()
                ntype = cur.type

                # Do not leak references from nested definitions into the outer symbol.
                if cur is not node and ntype in ("function_definition", "class_definition"):
                    continue
                if cur is not node and ntype == "decorated_definition":
                    continue

                if ntype == "call":
                    fn = cur.child_by_field_name("function")
                    if fn is not None:
                        if fn.type == "identifier":
                            tname = node_text(source_bytes, fn)
                            if tname not in _BUILTIN_NOISE:
                                references.append(ReferenceEdge(owner_sym_id, tname, None, "call"))
                        elif fn.type == "attribute":
                            obj = fn.child_by_field_name("object")
                            attr = fn.child_by_field_name("attribute")
                            if attr is not None:
                                recv = (
                                    node_text(source_bytes, obj).rsplit(".", 1)[-1]
                                    if obj is not None
                                    else None
                                )
                                references.append(
                                    ReferenceEdge(
                                        owner_sym_id,
                                        node_text(source_bytes, attr),
                                        recv,
                                        "call",
                                    )
                                )
                    args = cur.child_by_field_name("arguments")
                    if args is not None:
                        stack.append((args, False))
                    if fn is not None and fn.type == "attribute":
                        obj = fn.child_by_field_name("object")
                        if obj is not None:
                            stack.append((obj, False))
                    continue

                if ntype == "identifier" and not is_callee_or_type:
                    parent = cur.parent
                    if parent is not None and parent.type in (
                        "parameter",
                        "typed_parameter",
                        "default_parameter",
                        "keyword_argument",
                    ):
                        # Only traverse values/defaults, skip parameter names.
                        if parent.child_by_field_name("name") == cur:
                            continue
                    if parent is not None and parent.type == "attribute":
                        if parent.child_by_field_name("attribute") == cur:
                            continue
                    name = node_text(source_bytes, cur)
                    if name and name not in _BUILTIN_NOISE:
                        references.append(ReferenceEdge(owner_sym_id, name, None, "value_ref"))
                    continue

                if ntype == "attribute":
                    obj = cur.child_by_field_name("object")
                    attr = cur.child_by_field_name("attribute")
                    if attr is not None:
                        recv = (
                            node_text(source_bytes, obj).rsplit(".", 1)[-1]
                            if obj is not None
                            else None
                        )
                        references.append(
                            ReferenceEdge(
                                owner_sym_id,
                                node_text(source_bytes, attr),
                                recv,
                                "value_ref",
                            )
                        )
                    if obj is not None:
                        stack.append((obj, False))
                    continue

                # Skip type annotations on parameters/returns when walking value references.
                if ntype == "type":
                    continue

                for child in reversed(cur.named_children):
                    stack.append((child, False))

        def visit_block(
            container: Any,
            *,
            parent_sym_id: str | None,
            parent_qname: str | None,
            inside_class: bool,
            inside_protocol: bool = False,
        ) -> None:
            for stmt in container.named_children:
                decorators: list[Any] = []
                def_node = stmt
                directive_line = stmt.start_point[0] + 1
                if stmt.type == "decorated_definition":
                    decorators = [c for c in stmt.named_children if c.type == "decorator"]
                    inner_def = stmt.child_by_field_name("definition")
                    if inner_def is None:
                        continue
                    def_node = inner_def

                if def_node.type == "function_definition":
                    name_node = def_node.child_by_field_name("name")
                    if name_node is None:
                        continue
                    name = node_text(source_bytes, name_node)
                    qname = f"{parent_qname}.{name}" if parent_qname else name
                    sym_id = f"{rel_posix}::{qname}"
                    line_no = def_node.start_point[0] + 1
                    end_line = def_node.end_point[0] + 1

                    func_tags, ignore_reason = collect_leading_directives(
                        lines,
                        directive_line,
                        rel_posix=rel_posix,
                        is_python=True,
                        py_comments=py_comments,
                        diagnostics=diagnostics,
                    )

                    is_entrypoint = name in main_calls and parent_sym_id is None
                    for dec in decorators:
                        _, dec_leaf = _decorator_name_parts(dec, source_bytes)
                        if dec_leaf in _ROUTE_DECORATOR_ATTRS:
                            is_entrypoint = True

                    vis = _python_visibility(name, is_method=inside_class)
                    body = def_node.child_by_field_name("body")
                    body_start_line = body.start_point[0] + 1 if body is not None else None
                    symbols.append(
                        SymbolNode(
                            symbol_id=sym_id,
                            kind="type_only"
                            if inside_protocol
                            else ("method" if inside_class else "function"),
                            name=name,
                            qualified_name=qname,
                            file=rel_posix,
                            line=line_no,
                            end_line=end_line,
                            is_executable=not inside_protocol,
                            visibility=vis,  # type: ignore[arg-type]
                            body_start_line=body_start_line,
                            is_entrypoint=is_entrypoint,
                            parent_symbol_id=parent_sym_id,
                            func_tags=func_tags,
                            ignore_reason=ignore_reason,
                            language=self.language,
                        )
                    )

                    for dec in decorators:
                        collect_references(dec, sym_id)
                    if body is not None:
                        collect_references(body, sym_id)
                        visit_block(
                            body,
                            parent_sym_id=sym_id,
                            parent_qname=qname,
                            inside_class=False,
                        )
                    continue

                if def_node.type == "class_definition":
                    name_node = def_node.child_by_field_name("name")
                    if name_node is None:
                        continue
                    name = node_text(source_bytes, name_node)
                    qname = f"{parent_qname}.{name}" if parent_qname else name
                    sym_id = f"{rel_posix}::{qname}"
                    line_no = def_node.start_point[0] + 1
                    end_line = def_node.end_point[0] + 1

                    func_tags, ignore_reason = collect_leading_directives(
                        lines,
                        directive_line,
                        rel_posix=rel_posix,
                        is_python=True,
                        py_comments=py_comments,
                        diagnostics=diagnostics,
                    )

                    base_names = _extract_class_base_names(def_node, source_bytes)
                    dec_leaves = {_decorator_name_parts(d, source_bytes)[1] for d in decorators}
                    has_methods = _has_custom_methods(def_node)
                    is_protocol = "Protocol" in base_names
                    is_empty_exception = (
                        any(b in _EXCEPTION_BASES or b.endswith("Error") for b in base_names)
                        and not has_methods
                    )
                    is_pure_schema = (
                        is_protocol
                        or is_empty_exception
                        or (
                            (
                                any(b in _NON_EXEC_BASES for b in base_names)
                                or "dataclass" in dec_leaves
                                or "BaseModel" in base_names
                            )
                            and not has_methods
                        )
                    )
                    is_executable = not is_pure_schema

                    symbols.append(
                        SymbolNode(
                            symbol_id=sym_id,
                            kind="type_only" if not is_executable else "class",
                            name=name,
                            qualified_name=qname,
                            file=rel_posix,
                            line=line_no,
                            end_line=end_line,
                            is_executable=is_executable,
                            visibility=_python_visibility(name, is_method=False),  # type: ignore[arg-type]
                            is_entrypoint=False,
                            parent_symbol_id=parent_sym_id,
                            func_tags=func_tags,
                            ignore_reason=ignore_reason,
                            language=self.language,
                        )
                    )
                    for base_name in base_names:
                        if base_name not in _BUILTIN_NOISE and base_name not in _NON_EXEC_BASES:
                            references.append(ReferenceEdge(sym_id, base_name, None, "value_ref"))
                    for dec in decorators:
                        collect_references(dec, sym_id)

                    body = def_node.child_by_field_name("body")
                    if body is not None:
                        visit_block(
                            body,
                            parent_sym_id=sym_id,
                            parent_qname=qname,
                            inside_class=True,
                            inside_protocol=is_protocol,
                        )
                    continue

                if parent_sym_id is None and stmt.type not in (
                    "import_statement",
                    "import_from_statement",
                    "comment",
                ):
                    assign_target = (
                        stmt.named_children[0]
                        if stmt.type == "expression_statement" and stmt.named_children
                        else stmt
                    )
                    if assign_target.type == "assignment":
                        left_n = assign_target.child_by_field_name("left")
                        right_n = assign_target.child_by_field_name("right")
                        if (
                            left_n is not None
                            and left_n.type == "identifier"
                            and right_n is not None
                        ):
                            var_name = node_text(source_bytes, left_n).strip()
                            before_len = len(references)
                            collect_references(right_n, None)
                            bound_targets = [
                                r.target_name for r in references[before_len:] if r.target_name
                            ]
                            if bound_targets:
                                module_bindings.setdefault(var_name, []).extend(bound_targets)
                            continue
                    if stmt.type in _TOP_LEVEL_EXEC_STMT_TYPES or (
                        stmt.type == "expression_statement"
                        and stmt.named_children
                        and stmt.named_children[0].type not in _NON_EXEC_EXPR_TYPES
                    ):
                        top_level_exec_nodes.append(stmt)
                        continue
                    collect_references(stmt, None)

        visit_block(root, parent_sym_id=None, parent_qname=None, inside_class=False)

        # Emit a synthetic <module> entrypoint when a file runs top-level statements without
        # defining any executable function/class (pure schemas/type aliases remain non-exec).
        if top_level_exec_nodes:
            if not any(sym.is_executable for sym in symbols):
                first_stmt = top_level_exec_nodes[0]
                last_stmt = top_level_exec_nodes[-1]
                first_line = first_stmt.start_point[0] + 1
                last_line = last_stmt.end_point[0] + 1
                func_tags, ignore_reason = collect_leading_directives(
                    lines,
                    first_line,
                    rel_posix=rel_posix,
                    is_python=True,
                    py_comments=py_comments,
                    diagnostics=diagnostics,
                )
                module_sym_id = f"{rel_posix}::<module>"
                symbols.append(
                    SymbolNode(
                        symbol_id=module_sym_id,
                        kind="module",
                        name="<module>",
                        qualified_name="<module>",
                        file=rel_posix,
                        line=first_line,
                        end_line=max(first_line, last_line),
                        is_executable=True,
                        visibility="public",
                        body_start_line=first_line,
                        is_entrypoint=True,
                        func_tags=func_tags,
                        ignore_reason=ignore_reason,
                        language=self.language,
                    )
                )
                for exec_node in top_level_exec_nodes:
                    collect_references(exec_node, module_sym_id)
            else:
                for exec_node in top_level_exec_nodes:
                    collect_references(exec_node, None)

        return FileSymbolGraph(
            file=rel_posix,
            language=self.language,
            symbols=symbols,
            imports=imports,
            references=references,
            module_bindings=module_bindings,
            file_ignore_reason=file_ignore_reason,
            file_ignore_line=file_ignore_line,
            diagnostics=diagnostics,
        )
