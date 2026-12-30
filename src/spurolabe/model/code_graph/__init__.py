"""Multi-language Tree-sitter symbol graph extraction and bottom-up code attribution."""

from spurolabe.model.code_graph.attribution_engine import (
    analyze_code_attribution,
    matches_ignore_pattern,
)
from spurolabe.model.code_graph.base import FallbackExtractor, LanguageExtractor
from spurolabe.model.code_graph.coverage_parser import CoverageParseResult, parse_coverage_reports
from spurolabe.model.code_graph.cpp_extractor import CppExtractor
from spurolabe.model.code_graph.python_extractor import PythonExtractor
from spurolabe.model.code_graph.rust_extractor import RustExtractor
from spurolabe.model.code_graph.ts_extractor import TypeScriptExtractor
from spurolabe.model.code_graph.types import (
    CodeAttributionResult,
    FileSymbolGraph,
    IgnoreDirective,
    ImportEdge,
    ReferenceEdge,
    SymbolNode,
)

__all__ = [
    "CodeAttributionResult",
    "CoverageParseResult",
    "CppExtractor",
    "FallbackExtractor",
    "FileSymbolGraph",
    "IgnoreDirective",
    "ImportEdge",
    "LanguageExtractor",
    "PythonExtractor",
    "ReferenceEdge",
    "RustExtractor",
    "SymbolNode",
    "TypeScriptExtractor",
    "analyze_code_attribution",
    "matches_ignore_pattern",
    "parse_coverage_reports",
]
