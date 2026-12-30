"""Tree-sitter Rust extractor producing normalized FileSymbolGraph objects."""

from __future__ import annotations

from typing import Any

import tree_sitter_rust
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

_RS_LANGUAGE = Language(tree_sitter_rust.language())
_RS_PARSER = Parser(_RS_LANGUAGE)

_ROUTE_ATTRS = frozenset(
    {"get", "post", "put", "delete", "patch", "head", "options", "route", "main"}
)
_RUST_NOISE = frozenset(
    {
        "self",
        "Self",
        "super",
        "crate",
        "true",
        "false",
        "Some",
        "None",
        "Ok",
        "Err",
        "Vec",
        "String",
        "Option",
        "Result",
        "Box",
        "Arc",
        "Rc",
        "HashMap",
        "HashSet",
        "BTreeMap",
        "BTreeSet",
        "str",
        "bool",
        "usize",
        "isize",
        "i8",
        "i16",
        "i32",
        "i64",
        "i128",
        "u8",
        "u16",
        "u32",
        "u64",
        "u128",
        "f32",
        "f64",
    }
)


def _has_pub_visibility(node: Any) -> bool:
    """Return True if a Rust item carries a visibility_modifier (`pub` / `pub(...)`)."""
    return any(child.type == "visibility_modifier" for child in node.children)


def _normalize_rust_type_name(raw_type: str) -> str:
    """Strip generics, references, and module prefixes to obtain the base type name."""
    cleaned = raw_type.strip().lstrip("&").strip()
    if "<" in cleaned:
        cleaned = cleaned.split("<", 1)[0].strip()
    return cleaned.rsplit("::", 1)[-1].strip()


def _collect_preceding_attributes(
    siblings: list[Any], idx: int, src: bytes
) -> tuple[list[str], int]:
    """Collect adjacent attribute_item nodes immediately preceding siblings[idx]."""
    attrs: list[str] = []
    earliest_line = siblings[idx].start_point[0] + 1
    pos = idx - 1
    while pos >= 0 and siblings[pos].type == "attribute_item":
        attrs.append(node_text(src, siblings[pos]))
        earliest_line = siblings[pos].start_point[0] + 1
        pos -= 1
    attrs.reverse()
    return attrs, earliest_line


def _is_route_or_main_attr(attr_text: str) -> bool:
    """Return True for #[tokio::main], #[get(...)], etc."""
    stripped = attr_text.strip()
    if not stripped.startswith("#["):
        return False
    inner = stripped[2:].rstrip("]").strip()
    head = inner.split("(", 1)[0].strip()
    leaf = head.rsplit("::", 1)[-1]
    return leaf in _ROUTE_ATTRS


def _expand_use_tree(node: Any, prefix: str, src: bytes, *, is_reexport: bool) -> list[ImportEdge]:
    """Flatten nested Rust `use a::{b, c as d, e::*}` trees into ImportEdge records."""
    ntype = node.type
    if ntype == "use_wildcard":
        path_n = node.child_by_field_name("argument") or next(iter(node.named_children), None)
        if path_n is not None:
            full = node_text(src, path_n).strip()
            mod_spec = f"{prefix}::{full}" if prefix else full
        else:
            mod_spec = prefix
        return [ImportEdge("*", mod_spec, "*", is_reexport=is_reexport, is_wildcard=True)]

    if ntype == "use_as_clause":
        path_n = node.child_by_field_name("path")
        alias_n = node.child_by_field_name("alias")
        if path_n is None or alias_n is None:
            return []
        raw_path = node_text(src, path_n).strip()
        full = f"{prefix}::{raw_path}" if prefix else raw_path
        alias = node_text(src, alias_n).strip()
        if "::" in full:
            mod_spec, imported = full.rsplit("::", 1)
        else:
            mod_spec, imported = full, full
        return [ImportEdge(alias, mod_spec, imported, is_reexport=is_reexport)]

    if ntype == "scoped_use_list":
        path_n = node.child_by_field_name("path")
        list_n = node.child_by_field_name("list")
        next_prefix = prefix
        if path_n is not None:
            seg = node_text(src, path_n).strip()
            next_prefix = f"{prefix}::{seg}" if prefix else seg
        edges: list[ImportEdge] = []
        if list_n is not None:
            for item in list_n.named_children:
                edges.extend(_expand_use_tree(item, next_prefix, src, is_reexport=is_reexport))
        return edges

    if ntype == "use_list":
        edges = []
        for item in node.named_children:
            edges.extend(_expand_use_tree(item, prefix, src, is_reexport=is_reexport))
        return edges

    if ntype in ("scoped_identifier", "identifier"):
        raw = node_text(src, node).strip()
        if raw == "self":
            mod_spec = prefix
            local = prefix.rsplit("::", 1)[-1]
            return [ImportEdge(local, mod_spec, "*", is_reexport=is_reexport)]
        full = f"{prefix}::{raw}" if prefix else raw
        if "::" in full:
            mod_spec, imported = full.rsplit("::", 1)
        else:
            mod_spec, imported = full, full
        return [ImportEdge(imported, mod_spec, imported, is_reexport=is_reexport)]

    return []


class RustExtractor:
    """Tree-sitter extractor for .rs files."""

    extensions: frozenset[str] = frozenset({".rs"})
    language: str = "rust"

    def extract_file(self, rel_posix: str, raw_text: str) -> FileSymbolGraph:
        """Parse Rust source into normalized symbols, imports, and references."""
        source_bytes = raw_text.encode("utf-8")
        lines = raw_text.splitlines()
        tree = _RS_PARSER.parse(source_bytes)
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

                if cur is not node and ntype in ("function_item", "impl_item"):
                    continue
                if ntype in ("type_parameters", "where_clause", "generic_type"):
                    continue

                if ntype == "call_expression":
                    fn = cur.child_by_field_name("function")
                    if fn is not None:
                        if fn.type == "identifier":
                            tname = node_text(source_bytes, fn)
                            if tname not in _RUST_NOISE:
                                references.append(ReferenceEdge(owner_sym_id, tname, None, "call"))
                        elif fn.type == "scoped_identifier":
                            name_n = fn.child_by_field_name("name")
                            path_n = fn.child_by_field_name("path")
                            if name_n is not None:
                                recv = (
                                    node_text(source_bytes, path_n).rsplit("::", 1)[-1]
                                    if path_n is not None
                                    else None
                                )
                                references.append(
                                    ReferenceEdge(
                                        owner_sym_id,
                                        node_text(source_bytes, name_n),
                                        recv,
                                        "call",
                                    )
                                )
                        elif fn.type == "field_expression":
                            val_n = fn.child_by_field_name("value")
                            fld_n = fn.child_by_field_name("field")
                            if fld_n is not None:
                                recv = (
                                    node_text(source_bytes, val_n).rsplit(".", 1)[-1]
                                    if val_n is not None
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
                            if val_n is not None:
                                stack.append(val_n)
                    args = cur.child_by_field_name("arguments")
                    if args is not None:
                        stack.append(args)
                    continue

                if ntype == "scoped_identifier":
                    name_n = cur.child_by_field_name("name")
                    path_n = cur.child_by_field_name("path")
                    if name_n is not None:
                        recv = (
                            node_text(source_bytes, path_n).rsplit("::", 1)[-1]
                            if path_n is not None
                            else None
                        )
                        tname = node_text(source_bytes, name_n)
                        if tname not in _RUST_NOISE:
                            references.append(ReferenceEdge(owner_sym_id, tname, recv, "value_ref"))
                    continue

                if ntype == "identifier":
                    parent = cur.parent
                    if parent is not None and parent.type in ("parameter", "let_declaration"):
                        if parent.child_by_field_name("pattern") == cur:
                            continue
                    if parent is not None and parent.type == "field_expression":
                        if parent.child_by_field_name("field") == cur:
                            continue
                    tname = node_text(source_bytes, cur)
                    if tname and tname not in _RUST_NOISE:
                        references.append(ReferenceEdge(owner_sym_id, tname, None, "value_ref"))
                    continue

                stack.extend(cur.named_children)

        def visit_items(container: Any, *, impl_target: str | None = None) -> None:
            children = list(container.named_children)
            for idx, item in enumerate(children):
                itype = item.type
                if itype == "attribute_item":
                    continue

                attrs, directive_line = _collect_preceding_attributes(children, idx, source_bytes)

                if itype == "use_declaration":
                    is_reexport = _has_pub_visibility(item)
                    arg = item.child_by_field_name("argument")
                    if arg is not None:
                        imports.extend(
                            _expand_use_tree(arg, "", source_bytes, is_reexport=is_reexport)
                        )
                    continue

                if itype == "mod_item":
                    name_n = item.child_by_field_name("name")
                    body = item.child_by_field_name("body")
                    if name_n is not None:
                        mod_name = node_text(source_bytes, name_n)
                        if body is None:
                            imports.append(
                                ImportEdge(
                                    local_name=mod_name,
                                    module_specifier=mod_name,
                                    imported_name="*",
                                    is_reexport=_has_pub_visibility(item),
                                )
                            )
                        else:
                            # Skip inline #[cfg(test)] mod tests { ... } blocks.
                            if any("test" in a and "cfg" in a for a in attrs):
                                continue
                            visit_items(body, impl_target=None)
                    continue

                if itype in ("struct_item", "enum_item"):
                    name_n = item.child_by_field_name("name")
                    if name_n is None:
                        continue
                    name = node_text(source_bytes, name_n)
                    func_tags, ignore_reason = collect_leading_directives(
                        lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                    )
                    symbols.append(
                        SymbolNode(
                            symbol_id=f"{rel_posix}::{name}",
                            kind="type_only",
                            name=name,
                            qualified_name=name,
                            file=rel_posix,
                            line=item.start_point[0] + 1,
                            end_line=item.end_point[0] + 1,
                            is_executable=False,
                            visibility="public" if _has_pub_visibility(item) else "private",
                            func_tags=func_tags,
                            ignore_reason=ignore_reason,
                            language=self.language,
                        )
                    )
                    continue

                if itype == "impl_item":
                    type_n = item.child_by_field_name("type")
                    body = item.child_by_field_name("body")
                    target_name = (
                        _normalize_rust_type_name(node_text(source_bytes, type_n))
                        if type_n is not None
                        else None
                    )
                    if body is not None:
                        visit_items(body, impl_target=target_name)
                    continue

                if itype == "function_item":
                    # Skip unit test functions inside src/.
                    if any("#[test]" in a or "::test]" in a for a in attrs):
                        continue
                    name_n = item.child_by_field_name("name")
                    if name_n is None:
                        continue
                    name = node_text(source_bytes, name_n)
                    qname = f"{impl_target}.{name}" if impl_target else name
                    sym_id = f"{rel_posix}::{qname}"
                    func_tags, ignore_reason = collect_leading_directives(
                        lines, directive_line, rel_posix=rel_posix, diagnostics=diagnostics
                    )
                    is_entry = (impl_target is None and name == "main") or any(
                        _is_route_or_main_attr(a) for a in attrs
                    )
                    body = item.child_by_field_name("body")
                    body_start_line = body.start_point[0] + 1 if body is not None else None
                    symbols.append(
                        SymbolNode(
                            symbol_id=sym_id,
                            kind="method" if impl_target else "function",
                            name=name,
                            qualified_name=qname,
                            file=rel_posix,
                            line=item.start_point[0] + 1,
                            end_line=item.end_point[0] + 1,
                            is_executable=True,
                            visibility="public" if _has_pub_visibility(item) else "private",
                            body_start_line=body_start_line,
                            is_entrypoint=is_entry,
                            impl_target=impl_target,
                            func_tags=func_tags,
                            ignore_reason=ignore_reason,
                            language=self.language,
                        )
                    )
                    if body is not None:
                        collect_references(body, sym_id)

        visit_items(root, impl_target=None)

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
