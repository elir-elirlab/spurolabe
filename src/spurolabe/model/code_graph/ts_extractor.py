"""Tree-sitter TypeScript, TSX, JavaScript, and JSX extractor."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import tree_sitter_javascript
import tree_sitter_typescript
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

_TS_LANGUAGE = Language(tree_sitter_typescript.language_typescript())
_TSX_LANGUAGE = Language(tree_sitter_typescript.language_tsx())
_JS_LANGUAGE = Language(tree_sitter_javascript.language())

_TS_PARSER = Parser(_TS_LANGUAGE)
_TSX_PARSER = Parser(_TSX_LANGUAGE)
_JS_PARSER = Parser(_JS_LANGUAGE)

_ROUTE_METHODS = frozenset({"get", "post", "put", "delete", "patch", "use", "all"})
_REACT_WRAPPERS = frozenset({"memo", "forwardRef"})
_TOP_LEVEL_EXEC_STMT_TYPES = frozenset(
    {
        "if_statement",
        "for_statement",
        "for_in_statement",
        "while_statement",
        "do_statement",
        "switch_statement",
        "try_statement",
        "throw_statement",
        "with_statement",
    }
)
_JS_NOISE = frozenset(
    {
        "undefined",
        "null",
        "true",
        "false",
        "console",
        "window",
        "document",
        "Object",
        "Array",
        "String",
        "Number",
        "Boolean",
        "Map",
        "Set",
        "Promise",
        "Error",
        "Math",
        "JSON",
        "Date",
        "RegExp",
        "Symbol",
        "URL",
        "URLSearchParams",
        "localStorage",
        "sessionStorage",
        "fetch",
        "setTimeout",
        "clearTimeout",
        "setInterval",
        "clearInterval",
        "requestAnimationFrame",
        "cancelAnimationFrame",
        "encodeURIComponent",
        "decodeURIComponent",
    }
)


def _strip_quotes(raw: str) -> str:
    """Strip surrounding single, double, or backtick quotes from a string literal."""
    return raw.strip().strip("\"'`")


def _select_parser(ext: str) -> tuple[Parser, str]:
    """Choose the matching Tree-sitter parser and language label by file suffix."""
    if ext == ".tsx":
        return _TSX_PARSER, "typescript"
    if ext in (".ts", ".mts", ".cts"):
        return _TS_PARSER, "typescript"
    return _JS_PARSER, "javascript"


def _is_callable_initializer(init_node: Any, src: bytes) -> bool:
    """Return True if a variable initializer defines a function or React wrapper component."""
    if init_node is None:
        return False
    if init_node.type in ("arrow_function", "function_expression", "function"):
        return True
    if init_node.type == "call_expression":
        fn = init_node.child_by_field_name("function")
        if fn is not None:
            fn_text = node_text(src, fn).strip()
            leaf = fn_text.rsplit(".", 1)[-1]
            if leaf in _REACT_WRAPPERS:
                return True
    return False


def _has_jsx_element(node: Any) -> bool:
    """Return True if a function subtree contains any JSX element."""
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur.type in ("jsx_element", "jsx_self_closing_element", "jsx_fragment"):
            return True
        stack.extend(cur.named_children)
    return False


def _is_default_export(export_node: Any) -> bool:
    """Return True if an export_statement contains the `default` keyword."""
    return any(child.type == "default" for child in export_node.children)


def _extract_route_handler_names(root: Any, src: bytes) -> set[str]:
    """Find identifier handlers passed to Express/Fastify/Hono/React-root registrations."""
    handlers: set[str] = set()
    stack = [root]
    while stack:
        cur = stack.pop()
        if cur.type == "call_expression":
            fn = cur.child_by_field_name("function")
            args = cur.child_by_field_name("arguments")
            if fn is not None and fn.type == "member_expression" and args is not None:
                prop = fn.child_by_field_name("property")
                prop_name = node_text(src, prop) if prop is not None else ""
                if prop_name in _ROUTE_METHODS:
                    for arg in args.named_children:
                        if arg.type == "identifier":
                            handlers.add(node_text(src, arg))
                elif prop_name == "render":
                    # createRoot(...).render(<App />) marks App as an entrypoint.
                    for arg in args.named_children:
                        sub_stack = [arg]
                        while sub_stack:
                            sc = sub_stack.pop()
                            if sc.type in ("jsx_opening_element", "jsx_self_closing_element"):
                                name_n = sc.child_by_field_name("name")
                                if name_n is not None:
                                    t = node_text(src, name_n).split(".", 1)[0]
                                    if t and t[0].isupper():
                                        handlers.add(t)
                            sub_stack.extend(sc.named_children)
        stack.extend(cur.named_children)
    return handlers


class TypeScriptExtractor:
    """Tree-sitter extractor for .ts, .tsx, .js, .jsx, .mjs, and .cjs files."""

    extensions: frozenset[str] = frozenset(
        {".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"}
    )
    language: str = "typescript"

    def extract_file(self, rel_posix: str, raw_text: str) -> FileSymbolGraph:
        """Parse TS/TSX/JS/JSX source into normalized symbols, imports, and references."""
        ext = Path(rel_posix).suffix.lower()
        parser, lang_label = _select_parser(ext)
        source_bytes = raw_text.encode("utf-8")
        lines = raw_text.splitlines()
        tree = parser.parse(source_bytes)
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
        module_bindings: dict[str, list[str]] = {}
        top_level_exec_nodes: list[Any] = []
        route_handlers = _extract_route_handler_names(root, source_bytes)

        def collect_references(node: Any, owner_sym_id: str | None) -> None:
            stack = [node]
            while stack:
                cur = stack.pop()
                ntype = cur.type

                # Avoid leaking references from nested declarations into outer owner.
                if cur is not node and ntype in (
                    "function_declaration",
                    "class_declaration",
                    "method_definition",
                ):
                    continue

                if ntype in (
                    "type_annotation",
                    "type_arguments",
                    "type_parameters",
                    "interface_declaration",
                    "type_alias_declaration",
                ):
                    continue

                if ntype == "call_expression":
                    fn = cur.child_by_field_name("function")
                    if fn is not None:
                        if fn.type == "identifier":
                            tname = node_text(source_bytes, fn)
                            if tname not in _JS_NOISE:
                                references.append(ReferenceEdge(owner_sym_id, tname, None, "call"))
                        elif fn.type == "member_expression":
                            obj = fn.child_by_field_name("object")
                            prop = fn.child_by_field_name("property")
                            if prop is not None:
                                recv = (
                                    node_text(source_bytes, obj).rsplit(".", 1)[-1]
                                    if obj is not None
                                    else None
                                )
                                references.append(
                                    ReferenceEdge(
                                        owner_sym_id,
                                        node_text(source_bytes, prop),
                                        recv,
                                        "call",
                                    )
                                )
                            if obj is not None:
                                stack.append(obj)
                    args = cur.child_by_field_name("arguments")
                    if args is not None:
                        stack.append(args)
                    continue

                if ntype == "new_expression":
                    ctor = cur.child_by_field_name("constructor")
                    if ctor is not None and ctor.type == "identifier":
                        tname = node_text(source_bytes, ctor)
                        if tname not in _JS_NOISE:
                            references.append(ReferenceEdge(owner_sym_id, tname, None, "call"))
                    args = cur.child_by_field_name("arguments")
                    if args is not None:
                        stack.append(args)
                    continue

                if ntype in ("jsx_opening_element", "jsx_self_closing_element"):
                    name_n = cur.child_by_field_name("name")
                    if name_n is not None:
                        raw_name = node_text(source_bytes, name_n).strip()
                        if raw_name and raw_name[0].isupper():
                            parts = raw_name.split(".")
                            if len(parts) == 1:
                                references.append(
                                    ReferenceEdge(owner_sym_id, parts[0], None, "jsx")
                                )
                            else:
                                references.append(
                                    ReferenceEdge(owner_sym_id, parts[-1], parts[0], "jsx")
                                )
                    for child in cur.named_children:
                        if child.type == "jsx_attribute":
                            stack.append(child)
                    continue

                if ntype == "identifier":
                    parent = cur.parent
                    if parent is not None and parent.type in (
                        "member_expression",
                        "property_identifier",
                    ):
                        if parent.child_by_field_name("property") == cur:
                            continue
                    if parent is not None and parent.type == "pair":
                        if parent.child_by_field_name("key") == cur:
                            continue
                    if parent is not None and parent.type in (
                        "required_parameter",
                        "optional_parameter",
                        "variable_declarator",
                    ):
                        if parent.child_by_field_name("name") == cur:
                            continue
                    if parent is not None and parent.type == "formal_parameters":
                        continue
                    tname = node_text(source_bytes, cur)
                    if tname and tname not in _JS_NOISE:
                        references.append(ReferenceEdge(owner_sym_id, tname, None, "value_ref"))
                    continue

                if ntype == "member_expression":
                    obj = cur.child_by_field_name("object")
                    prop = cur.child_by_field_name("property")
                    if prop is not None:
                        recv = (
                            node_text(source_bytes, obj).rsplit(".", 1)[-1]
                            if obj is not None
                            else None
                        )
                        references.append(
                            ReferenceEdge(
                                owner_sym_id,
                                node_text(source_bytes, prop),
                                recv,
                                "value_ref",
                            )
                        )
                    if obj is not None:
                        stack.append(obj)
                    continue

                stack.extend(cur.named_children)

        def parse_import_statement(stmt: Any) -> None:
            src_node = stmt.child_by_field_name("source")
            if src_node is None:
                return
            mod_spec = _strip_quotes(node_text(source_bytes, src_node))
            # Skip pure `import type` statements.
            if any(c.type == "type" for c in stmt.children):
                return
            for child in stmt.named_children:
                if child.type == "import_clause":
                    for clause_item in child.named_children:
                        if clause_item.type == "identifier":
                            local = node_text(source_bytes, clause_item)
                            imports.append(
                                ImportEdge(local, mod_spec, "default", is_reexport=False)
                            )
                        elif clause_item.type == "namespace_import":
                            alias_n = next(
                                (c for c in clause_item.named_children if c.type == "identifier"),
                                None,
                            )
                            if alias_n is not None:
                                imports.append(
                                    ImportEdge(
                                        node_text(source_bytes, alias_n),
                                        mod_spec,
                                        "*",
                                        is_reexport=False,
                                        is_wildcard=True,
                                    )
                                )
                        elif clause_item.type == "named_imports":
                            for spec in clause_item.named_children:
                                if spec.type != "import_specifier":
                                    continue
                                if any(c.type == "type" for c in spec.children):
                                    continue
                                name_n = spec.child_by_field_name("name")
                                alias_n = spec.child_by_field_name("alias")
                                if name_n is not None:
                                    imported = node_text(source_bytes, name_n)
                                    local = (
                                        node_text(source_bytes, alias_n)
                                        if alias_n is not None
                                        else imported
                                    )
                                    imports.append(
                                        ImportEdge(local, mod_spec, imported, is_reexport=False)
                                    )

        def register_declaration(
            decl: Any,
            *,
            exported: bool,
            is_default: bool,
            directive_line: int,
            parent_sym_id: str | None = None,
            parent_qname: str | None = None,
        ) -> None:
            dtype = decl.type
            if dtype in ("interface_declaration", "type_alias_declaration", "ambient_declaration"):
                name_n = decl.child_by_field_name("name")
                if name_n is not None:
                    name = node_text(source_bytes, name_n)
                    symbols.append(
                        SymbolNode(
                            symbol_id=f"{rel_posix}::{name}",
                            kind="type_only",
                            name=name,
                            qualified_name=name,
                            file=rel_posix,
                            line=decl.start_point[0] + 1,
                            end_line=decl.end_point[0] + 1,
                            is_executable=False,
                            visibility="public" if exported else "private",
                            language=lang_label,
                        )
                    )
                return

            if dtype == "function_declaration":
                name_n = decl.child_by_field_name("name")
                if name_n is None:
                    return
                name = node_text(source_bytes, name_n)
                qname = f"{parent_qname}.{name}" if parent_qname else name
                sym_id = f"{rel_posix}::{qname}"
                func_tags, ignore_reason = collect_leading_directives(
                    lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                )
                is_comp = bool(name and name[0].isupper() and _has_jsx_element(decl))
                body = decl.child_by_field_name("body")
                body_start_line = body.start_point[0] + 1 if body is not None else None
                symbols.append(
                    SymbolNode(
                        symbol_id=sym_id,
                        kind="component" if is_comp else "function",
                        name=name,
                        qualified_name=qname,
                        file=rel_posix,
                        line=decl.start_point[0] + 1,
                        end_line=decl.end_point[0] + 1,
                        is_executable=True,
                        visibility="public" if exported else "private",
                        body_start_line=body_start_line,
                        is_entrypoint=(is_default or name in route_handlers),
                        parent_symbol_id=parent_sym_id,
                        func_tags=func_tags,
                        ignore_reason=ignore_reason,
                        language=lang_label,
                    )
                )
                if body is not None:
                    collect_references(body, sym_id)
                return

            if dtype == "class_declaration":
                name_n = decl.child_by_field_name("name")
                if name_n is None:
                    return
                name = node_text(source_bytes, name_n)
                qname = f"{parent_qname}.{name}" if parent_qname else name
                sym_id = f"{rel_posix}::{qname}"
                func_tags, ignore_reason = collect_leading_directives(
                    lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                )
                symbols.append(
                    SymbolNode(
                        symbol_id=sym_id,
                        kind="class",
                        name=name,
                        qualified_name=qname,
                        file=rel_posix,
                        line=decl.start_point[0] + 1,
                        end_line=decl.end_point[0] + 1,
                        is_executable=True,
                        visibility="public" if exported else "private",
                        is_entrypoint=is_default,
                        parent_symbol_id=parent_sym_id,
                        func_tags=func_tags,
                        ignore_reason=ignore_reason,
                        language=lang_label,
                    )
                )
                body = decl.child_by_field_name("body")
                if body is not None:
                    for member in body.named_children:
                        if member.type == "method_definition":
                            mname_n = member.child_by_field_name("name")
                            if mname_n is None:
                                continue
                            mname = node_text(source_bytes, mname_n)
                            mqname = f"{qname}.{mname}"
                            msym_id = f"{rel_posix}::{mqname}"
                            m_tags, m_ign = collect_leading_directives(
                                lines,
                                member.start_point[0] + 1,
                                rel_posix=rel_posix,
                                diagnostics=diagnostics,
                            )
                            is_priv = mname.startswith("_") or any(
                                c.type == "accessibility_modifier"
                                and node_text(source_bytes, c).strip() == "private"
                                for c in member.children
                            )
                            mbody = member.child_by_field_name("body")
                            mbody_start = mbody.start_point[0] + 1 if mbody is not None else None
                            symbols.append(
                                SymbolNode(
                                    symbol_id=msym_id,
                                    kind="method",
                                    name=mname,
                                    qualified_name=mqname,
                                    file=rel_posix,
                                    line=member.start_point[0] + 1,
                                    end_line=member.end_point[0] + 1,
                                    is_executable=True,
                                    visibility="private" if is_priv else "public",
                                    body_start_line=mbody_start,
                                    parent_symbol_id=sym_id,
                                    func_tags=m_tags,
                                    ignore_reason=m_ign,
                                    language=lang_label,
                                )
                            )
                            if mbody is not None:
                                collect_references(mbody, msym_id)
                return

            if dtype in ("lexical_declaration", "variable_declaration"):
                for declarator in decl.named_children:
                    if declarator.type != "variable_declarator":
                        continue
                    name_n = declarator.child_by_field_name("name")
                    val_n = declarator.child_by_field_name("value")
                    if name_n is None or name_n.type != "identifier":
                        continue
                    name = node_text(source_bytes, name_n)
                    if _is_callable_initializer(val_n, source_bytes):
                        qname = f"{parent_qname}.{name}" if parent_qname else name
                        sym_id = f"{rel_posix}::{qname}"
                        func_tags, ignore_reason = collect_leading_directives(
                            lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                        )
                        is_comp = bool(name and name[0].isupper() and _has_jsx_element(val_n))
                        vbody = val_n.child_by_field_name("body") if val_n is not None else None
                        vbody_start = vbody.start_point[0] + 1 if vbody is not None else None
                        symbols.append(
                            SymbolNode(
                                symbol_id=sym_id,
                                kind="component" if is_comp else "function",
                                name=name,
                                qualified_name=qname,
                                file=rel_posix,
                                line=decl.start_point[0] + 1,
                                end_line=decl.end_point[0] + 1,
                                is_executable=True,
                                visibility="public" if exported else "private",
                                body_start_line=vbody_start,
                                is_entrypoint=(is_default or name in route_handlers),
                                parent_symbol_id=parent_sym_id,
                                func_tags=func_tags,
                                ignore_reason=ignore_reason,
                                language=lang_label,
                            )
                        )
                        collect_references(val_n, sym_id)
                    elif val_n is not None:
                        before_len = len(references)
                        collect_references(val_n, None)
                        if parent_sym_id is None:
                            bound_targets = [
                                r.target_name for r in references[before_len:] if r.target_name
                            ]
                            if bound_targets:
                                module_bindings.setdefault(name, []).extend(bound_targets)

        for stmt in root.named_children:
            stype = stmt.type
            if stype == "import_statement":
                parse_import_statement(stmt)
                continue

            if stype == "export_statement":
                is_default = _is_default_export(stmt)
                src_node = stmt.child_by_field_name("source")
                decl_node = stmt.child_by_field_name("declaration")
                if src_node is not None:
                    # Barrel re-export: export { a, b as c } from './x' or export * from './x'.
                    mod_spec = _strip_quotes(node_text(source_bytes, src_node))
                    if any(c.type == "type" for c in stmt.children):
                        continue
                    has_clause = False
                    for child in stmt.named_children:
                        if child.type == "export_clause":
                            has_clause = True
                            for spec in child.named_children:
                                if spec.type != "export_specifier":
                                    continue
                                if any(c.type == "type" for c in spec.children):
                                    continue
                                name_n = spec.child_by_field_name("name")
                                alias_n = spec.child_by_field_name("alias")
                                if name_n is not None:
                                    imported = node_text(source_bytes, name_n)
                                    local = (
                                        node_text(source_bytes, alias_n)
                                        if alias_n is not None
                                        else imported
                                    )
                                    imports.append(
                                        ImportEdge(local, mod_spec, imported, is_reexport=True)
                                    )
                    if not has_clause:
                        imports.append(
                            ImportEdge("*", mod_spec, "*", is_reexport=True, is_wildcard=True)
                        )
                    continue

                if decl_node is not None:
                    register_declaration(
                        decl_node,
                        exported=True,
                        is_default=is_default,
                        directive_line=stmt.start_point[0] + 1,
                    )
                    continue

                # Handle `export default Foo;` or `export { Foo }`.
                val_node = stmt.child_by_field_name("value")
                if val_node is not None:
                    if val_node.type == "identifier":
                        target_name = node_text(source_bytes, val_node)
                        for sym in symbols:
                            if sym.name == target_name:
                                sym.visibility = "public"
                                if is_default:
                                    sym.is_entrypoint = True
                    else:
                        collect_references(val_node, None)
                continue

            if stype in (
                "function_declaration",
                "class_declaration",
                "lexical_declaration",
                "variable_declaration",
                "interface_declaration",
                "type_alias_declaration",
                "ambient_declaration",
            ):
                register_declaration(
                    stmt,
                    exported=False,
                    is_default=False,
                    directive_line=stmt.start_point[0] + 1,
                )
                continue

            if stype == "expression_statement":
                # Skip directive prologues such as "use strict";
                is_directive = (
                    len(stmt.named_children) == 1 and stmt.named_children[0].type == "string"
                )
                if not is_directive:
                    top_level_exec_nodes.append(stmt)
                continue

            if stype in _TOP_LEVEL_EXEC_STMT_TYPES:
                top_level_exec_nodes.append(stmt)
                continue

        # Emit a synthetic <module> entrypoint when a file has top-level executable statements
        # but no function/class/component declarations (e.g. React DOM bootstrap main.tsx).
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
                        language=lang_label,
                    )
                )
                for exec_node in top_level_exec_nodes:
                    collect_references(exec_node, module_sym_id)
            else:
                for exec_node in top_level_exec_nodes:
                    collect_references(exec_node, None)

        return FileSymbolGraph(
            file=rel_posix,
            language=lang_label,
            symbols=symbols,
            imports=imports,
            references=references,
            module_bindings=module_bindings,
            file_ignore_reason=file_ignore_reason,
            file_ignore_line=file_ignore_line,
            diagnostics=diagnostics,
        )
