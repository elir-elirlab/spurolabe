"""Tree-sitter C++ extractor supporting header/source split and conservative matching."""

from __future__ import annotations

from typing import Any

import tree_sitter_cpp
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

_CPP_LANGUAGE = Language(tree_sitter_cpp.language())
_CPP_PARSER = Parser(_CPP_LANGUAGE)

_CPP_NOISE = frozenset(
    {
        "this",
        "true",
        "false",
        "nullptr",
        "std",
        "size_t",
        "int",
        "char",
        "bool",
        "void",
        "float",
        "double",
        "auto",
        "const",
        "string",
        "vector",
        "map",
        "unordered_map",
        "set",
        "unique_ptr",
        "shared_ptr",
        "make_unique",
        "make_shared",
        "move",
        "forward",
        "optional",
        "cout",
        "cerr",
        "endl",
    }
)


def _strip_quotes(raw: str) -> str:
    """Strip surrounding quotes from a local #include "..." path."""
    return raw.strip().strip('"')


def _unwrap_declarator_name(decl: Any, src: bytes) -> tuple[str | None, str | None]:
    """Extract (impl_target_class_or_ns, leaf_name) from a C++ function declarator.

    For `void Foo::Bar::run()` returns ("Bar", "run"). For `int main()` returns (None, "main").
    """
    cur = decl
    while cur is not None:
        ntype = cur.type
        if ntype == "function_declarator":
            inner = cur.child_by_field_name("declarator")
            if inner is not None:
                cur = inner
                continue
        if ntype in ("pointer_declarator", "reference_declarator", "parenthesized_declarator"):
            inner = cur.child_by_field_name("declarator") or next(
                (c for c in cur.named_children if "declarator" in c.type), None
            )
            if inner is not None:
                cur = inner
                continue
        if ntype == "qualified_identifier":
            scope = cur.child_by_field_name("scope")
            name_n = cur.child_by_field_name("name")
            leaf = node_text(src, name_n).strip() if name_n is not None else ""
            scope_text = node_text(src, scope).strip() if scope is not None else ""
            # Take innermost qualifier as the owning class/namespace name.
            target = scope_text.rsplit("::", 1)[-1].split("<", 1)[0].strip() if scope_text else None
            return target or None, leaf or None
        if ntype in ("identifier", "field_identifier", "destructor_name", "operator_name"):
            return None, node_text(src, cur).strip()
        break
    return None, None


def _has_static_storage(node: Any, src: bytes) -> bool:
    """Return True if a C++ declaration/definition carries the `static` specifier."""
    return any(
        child.type == "storage_class_specifier" and node_text(src, child).strip() == "static"
        for child in node.children
    )


def _extract_class_base_name(class_node: Any, src: bytes) -> str | None:
    """Extract the base name from a C++ class_specifier or struct_specifier."""
    name_n = class_node.child_by_field_name("name")
    if name_n is None:
        return None
    raw = node_text(src, name_n).strip()
    return raw.rsplit("::", 1)[-1].split("<", 1)[0].strip() or None


def _has_inline_method_definition(class_node: Any) -> bool:
    """Return True if a C++ class/struct body defines any function_definition inline."""
    body = class_node.child_by_field_name("body")
    if body is None:
        return False
    return any(child.type == "function_definition" for child in body.named_children)


class CppExtractor:
    """Tree-sitter extractor for C++ source and header files."""

    extensions: frozenset[str] = frozenset(
        {".cpp", ".cc", ".cxx", ".c++", ".hpp", ".hh", ".hxx", ".h++", ".h"}
    )
    language: str = "cpp"

    def extract_file(self, rel_posix: str, raw_text: str) -> FileSymbolGraph:
        """Parse C++ source/header into normalized symbols, local includes, and references."""
        source_bytes = raw_text.encode("utf-8")
        lines = raw_text.splitlines()
        tree = _CPP_PARSER.parse(source_bytes)
        root = tree.root_node

        diagnostics: list[dict[str, Any]] = []
        file_ignore_reason, file_ignore_line = extract_file_ignore_directive(
            lines,
            rel_posix=rel_posix,
            diagnostics=diagnostics,
        )

        symbols: list[SymbolNode] = []
        imports: list[ImportEdge] = []
        references: list[ReferenceEdge] = []

        def collect_references(node: Any, owner_sym_id: str | None) -> None:
            stack = [node]
            while stack:
                cur = stack.pop()
                ntype = cur.type

                if cur is not node and ntype in (
                    "function_definition",
                    "class_specifier",
                    "struct_specifier",
                ):
                    continue
                if ntype in ("type_descriptor", "template_parameter_list", "parameter_list"):
                    continue

                if ntype == "call_expression":
                    fn = cur.child_by_field_name("function")
                    if fn is not None:
                        if fn.type == "identifier":
                            tname = node_text(source_bytes, fn)
                            if tname not in _CPP_NOISE:
                                references.append(ReferenceEdge(owner_sym_id, tname, None, "call"))
                        elif fn.type == "qualified_identifier":
                            scope, leaf = _unwrap_declarator_name(fn, source_bytes)
                            if leaf and leaf not in _CPP_NOISE:
                                references.append(ReferenceEdge(owner_sym_id, leaf, scope, "call"))
                        elif fn.type == "field_expression":
                            arg_n = fn.child_by_field_name("argument")
                            fld_n = fn.child_by_field_name("field")
                            if fld_n is not None:
                                recv = (
                                    node_text(source_bytes, arg_n)
                                    .rsplit(".", 1)[-1]
                                    .rsplit("->", 1)[-1]
                                    if arg_n is not None
                                    else None
                                )
                                references.append(
                                    ReferenceEdge(
                                        owner_sym_id,
                                        node_text(source_bytes, fld_n),
                                        recv,
                                        "call",
                                    )
                                )
                            if arg_n is not None:
                                stack.append(arg_n)
                    args = cur.child_by_field_name("arguments")
                    if args is not None:
                        stack.append(args)
                    continue

                if ntype == "qualified_identifier":
                    scope, leaf = _unwrap_declarator_name(cur, source_bytes)
                    if leaf and leaf not in _CPP_NOISE:
                        references.append(ReferenceEdge(owner_sym_id, leaf, scope, "value_ref"))
                    continue

                if ntype == "identifier":
                    parent = cur.parent
                    if parent is not None and parent.type == "field_expression":
                        if parent.child_by_field_name("field") == cur:
                            continue
                    tname = node_text(source_bytes, cur)
                    if tname and tname not in _CPP_NOISE:
                        references.append(ReferenceEdge(owner_sym_id, tname, None, "value_ref"))
                    continue

                stack.extend(cur.named_children)

        def visit_container(
            container: Any,
            *,
            namespace_prefix: str | None = None,
            is_anon_ns: bool = False,
            enclosing_class_id: str | None = None,
            enclosing_class_name: str | None = None,
            default_visibility: str = "public",
        ) -> None:
            current_vis = default_visibility
            for child in container.named_children:
                ctype = child.type

                if ctype == "access_specifier":
                    spec_text = node_text(source_bytes, child).strip().rstrip(":")
                    if spec_text in ("public", "private", "protected"):
                        current_vis = "public" if spec_text == "public" else "private"
                    continue

                if ctype == "preproc_include":
                    path_n = child.child_by_field_name("path")
                    if path_n is not None and path_n.type == "string_literal":
                        inc_path = _strip_quotes(node_text(source_bytes, path_n))
                        if inc_path:
                            imports.append(
                                ImportEdge(
                                    local_name="*",
                                    module_specifier=inc_path,
                                    imported_name="*",
                                    is_reexport=False,
                                    is_wildcard=True,
                                )
                            )
                    continue

                if ctype == "template_declaration":
                    # Recurse into template inner class/function while keeping outer directive line.
                    inner = next(
                        (
                            c
                            for c in child.named_children
                            if c.type
                            in ("function_definition", "class_specifier", "struct_specifier")
                        ),
                        None,
                    )
                    if inner is not None:
                        _handle_entity(
                            inner,
                            directive_line=child.start_point[0] + 1,
                            namespace_prefix=namespace_prefix,
                            is_anon_ns=is_anon_ns,
                            enclosing_class_id=enclosing_class_id,
                            enclosing_class_name=enclosing_class_name,
                            current_vis=current_vis,
                        )
                    continue

                if ctype == "namespace_definition":
                    name_n = child.child_by_field_name("name")
                    body = child.child_by_field_name("body")
                    if body is not None:
                        if name_n is None:
                            visit_container(
                                body,
                                namespace_prefix=namespace_prefix,
                                is_anon_ns=True,
                                enclosing_class_id=None,
                                enclosing_class_name=None,
                                default_visibility="private",
                            )
                        else:
                            ns_name = node_text(source_bytes, name_n).strip()
                            next_ns = (
                                f"{namespace_prefix}::{ns_name}" if namespace_prefix else ns_name
                            )
                            visit_container(
                                body,
                                namespace_prefix=next_ns,
                                is_anon_ns=is_anon_ns,
                                enclosing_class_id=None,
                                enclosing_class_name=None,
                                default_visibility="private" if is_anon_ns else "public",
                            )
                    continue

                if ctype in ("function_definition", "class_specifier", "struct_specifier"):
                    _handle_entity(
                        child,
                        directive_line=child.start_point[0] + 1,
                        namespace_prefix=namespace_prefix,
                        is_anon_ns=is_anon_ns,
                        enclosing_class_id=enclosing_class_id,
                        enclosing_class_name=enclosing_class_name,
                        current_vis=current_vis,
                    )

        def _handle_entity(
            node: Any,
            *,
            directive_line: int,
            namespace_prefix: str | None,
            is_anon_ns: bool,
            enclosing_class_id: str | None,
            enclosing_class_name: str | None,
            current_vis: str,
        ) -> None:
            ctype = node.type
            if ctype in ("class_specifier", "struct_specifier"):
                name = _extract_class_base_name(node, source_bytes)
                body = node.child_by_field_name("body")
                # Skip forward declarations without a body.
                if name is None or body is None:
                    return
                qname = f"{namespace_prefix}::{name}" if namespace_prefix else name
                sym_id = f"{rel_posix}::{qname}"
                func_tags, ignore_reason = collect_leading_directives(
                    lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                )
                has_methods = _has_inline_method_definition(node)
                symbols.append(
                    SymbolNode(
                        symbol_id=sym_id,
                        kind="class" if has_methods else "type_only",
                        name=name,
                        qualified_name=qname,
                        file=rel_posix,
                        line=node.start_point[0] + 1,
                        end_line=node.end_point[0] + 1,
                        is_executable=has_methods,
                        visibility="private" if is_anon_ns else "public",
                        parent_symbol_id=enclosing_class_id,
                        func_tags=func_tags,
                        ignore_reason=ignore_reason,
                        language=self.language,
                    )
                )
                default_member_vis = "public" if ctype == "struct_specifier" else "private"
                visit_container(
                    body,
                    namespace_prefix=qname,
                    is_anon_ns=is_anon_ns,
                    enclosing_class_id=sym_id,
                    enclosing_class_name=name,
                    default_visibility=default_member_vis,
                )
                return

            if ctype == "function_definition":
                decl = node.child_by_field_name("declarator")
                if decl is None:
                    return
                qual_target, leaf_name = _unwrap_declarator_name(decl, source_bytes)
                if not leaf_name:
                    return

                impl_target = enclosing_class_name or qual_target
                if enclosing_class_name:
                    qname = (
                        f"{namespace_prefix}::{leaf_name}"
                        if namespace_prefix
                        else f"{enclosing_class_name}::{leaf_name}"
                    )
                elif qual_target:
                    qname = f"{qual_target}::{leaf_name}"
                elif namespace_prefix:
                    qname = f"{namespace_prefix}::{leaf_name}"
                else:
                    qname = leaf_name

                sym_id = f"{rel_posix}::{qname}"
                func_tags, ignore_reason = collect_leading_directives(
                    lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                )
                is_static = _has_static_storage(node, source_bytes)
                vis = (
                    "private" if (is_static or is_anon_ns or current_vis == "private") else "public"
                )
                is_entry = impl_target is None and leaf_name == "main"

                body = node.child_by_field_name("body")
                body_start_line = body.start_point[0] + 1 if body is not None else None
                symbols.append(
                    SymbolNode(
                        symbol_id=sym_id,
                        kind="method" if impl_target else "function",
                        name=leaf_name,
                        qualified_name=qname,
                        file=rel_posix,
                        line=node.start_point[0] + 1,
                        end_line=node.end_point[0] + 1,
                        is_executable=True,
                        visibility=vis,  # type: ignore[arg-type]
                        body_start_line=body_start_line,
                        is_entrypoint=is_entry,
                        parent_symbol_id=enclosing_class_id,
                        impl_target=impl_target,
                        func_tags=func_tags,
                        ignore_reason=ignore_reason,
                        language=self.language,
                    )
                )
                if body is not None:
                    collect_references(body, sym_id)

        visit_container(root)

        return FileSymbolGraph(
            file=rel_posix,
            language=self.language,
            symbols=symbols,
            imports=imports,
            references=references,
            file_ignore_reason=file_ignore_reason,
            file_ignore_line=file_ignore_line,
            diagnostics=diagnostics,
        )
