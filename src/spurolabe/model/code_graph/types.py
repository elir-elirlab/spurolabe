"""Language-agnostic symbol graph data types for bottom-up code attribution."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

SymbolKind = Literal["function", "method", "class", "component", "type_only", "module"]
Visibility = Literal["public", "private"]
RefKind = Literal["call", "jsx", "value_ref", "decorator", "impl"]
IgnoreScope = Literal["symbol", "file"]


@dataclass(slots=True)
class SymbolNode:
    """Normalized executable or structural symbol extracted from one source file."""

    symbol_id: str
    kind: SymbolKind
    name: str
    qualified_name: str
    file: str
    line: int
    end_line: int
    is_executable: bool
    visibility: Visibility
    body_start_line: int | None = None
    is_entrypoint: bool = False
    parent_symbol_id: str | None = None
    impl_target: str | None = None
    func_tags: list[str] = field(default_factory=list)
    ignore_reason: str | None = None
    language: str = "unknown"


@dataclass(slots=True)
class ImportEdge:
    """Normalized import, include, or re-export edge declared in a source file."""

    local_name: str
    module_specifier: str
    imported_name: str
    is_reexport: bool = False
    is_wildcard: bool = False


@dataclass(slots=True)
class ReferenceEdge:
    """Normalized reference edge from one symbol (or module top-level) to a target."""

    from_symbol_id: str | None
    target_name: str
    receiver_name: str | None = None
    ref_kind: RefKind = "call"


@dataclass(slots=True)
class IgnoreDirective:
    """Audited inline ignore directive extracted from source comments."""

    file: str
    line: int
    symbol: str | None
    scope: IgnoreScope
    reason: str


@dataclass(slots=True)
class FileSymbolGraph:
    """Language-agnostic extraction result for a single implementation file."""

    file: str
    language: str
    symbols: list[SymbolNode] = field(default_factory=list)
    imports: list[ImportEdge] = field(default_factory=list)
    references: list[ReferenceEdge] = field(default_factory=list)
    # Tracks module-level variable initializers (`const nodeTypes = { component: ComponentNode }`,
    # `_EXTRACTORS = _build_extractor_registry()`) so attributed callers resolve through them.
    module_bindings: dict[str, list[str]] = field(default_factory=dict)
    file_ignore_reason: str | None = None
    file_ignore_line: int | None = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class CodeAttributionResult:
    """Result returned by analyze_code_attribution for Common IR and diagnostics."""

    payload: dict[str, Any] | None = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    file_func_map: dict[str, list[str]] = field(default_factory=dict)
    non_executable_files: list[str] = field(default_factory=list)
    all_symbols_ignored_files: list[str] = field(default_factory=list)
