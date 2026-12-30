"""Tests for Common IR workspace_files inventory collection and schema validation."""

from __future__ import annotations

from pathlib import Path

from spurolabe.config import CodeAttributionConfig, SpurolabeConfig
from spurolabe.model import validate_ir
from spurolabe.model.code_scanner import CommentCodeScanner
from spurolabe.model.ir_builder import build_ir
from spurolabe.model.opensysml_adapter import ModelExtractResult
from spurolabe.service import collect_workspace_files


def _minimal_extract() -> ModelExtractResult:
    """Create a minimal ModelExtractResult for schema and inventory tests."""
    return ModelExtractResult(
        model_valid=True,
        opensysml_version="0.14.0",
        model_files=[".spurolabe/model/system.sysml"],
        requirements=[],
        functions=[],
        architecture={"nodes": [], "connections": [], "mermaid": None},
        behaviors=[],
        activities=[],
        diagnostics=[],
        structural_errors=0,
    )


# @req REQ-UI-0003
def test_workspace_files_collects_untagged_and_marks_ignored(tmp_path: Path) -> None:
    """Inventory includes untagged impl/test/ADR/attachment files and marks ignored impl files."""
    # Model file
    model_file = tmp_path / ".spurolabe" / "model" / "system.sysml"
    model_file.parent.mkdir(parents=True)
    model_file.write_text("package Demo {}\n", encoding="utf-8")

    # Impl files: tagged, untagged, config-ignored (__init__.py), inline-ignored, excluded,
    # non-executable schema, non-code asset, and binary cache.
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "tagged.py").write_text(
        "# @func FUNC-API-0001\ndef run():\n    return 1\n", encoding="utf-8"
    )
    (tmp_path / "src" / "untagged.py").write_text("def orphan():\n    return 2\n", encoding="utf-8")
    (tmp_path / "src" / "gen.py").write_text(
        "# @spurolabe-ignore-file: generated stub\ndef auto():\n    return 3\n", encoding="utf-8"
    )
    (tmp_path / "src" / "types.py").write_text(
        "from dataclasses import dataclass\n@dataclass\nclass Item:\n    id: int\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "styles.css").write_text("body { margin: 0; }\n", encoding="utf-8")
    (tmp_path / "src" / "cache.pyc").write_bytes(b"\x00\x00")
    (tmp_path / "src" / "skip_dir").mkdir()
    (tmp_path / "src" / "skip_dir" / "ignored_by_exclude.py").write_text(
        "def nope():\n    return 0\n", encoding="utf-8"
    )

    # Test files: tagged, untagged, config-ignored helper, and inline-ignored helper.
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_tagged.py").write_text(
        "# @req REQ-API-0001\ndef test_ok():\n    assert True\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_untagged.py").write_text(
        "def test_plain():\n    assert True\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "conftest.py").write_text("# shared fixture helper\n", encoding="utf-8")
    (tmp_path / "tests" / "setup_inline.py").write_text(
        "# @spurolabe-ignore-file: test bootstrap helper\n", encoding="utf-8"
    )

    # ADR file (unlinked) and attachment file
    adr_file = tmp_path / ".spurolabe" / "docs" / "decisions" / "0001-note.md"
    adr_file.parent.mkdir(parents=True)
    adr_file.write_text("# Note\n", encoding="utf-8")

    att_file = tmp_path / ".spurolabe" / "attachments" / "diagram.png"
    att_file.parent.mkdir(parents=True)
    att_file.write_bytes(b"\x89PNG")

    scanner = CommentCodeScanner()
    cfg = SpurolabeConfig(
        exclude=[".git", "src/skip_dir"],
        code_attribution=CodeAttributionConfig(ignore=["**/__init__.py", "**/conftest.py"]),
    )
    scan_result = scanner.scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=cfg.exclude,
        valid_func_ids={"FUNC-API-0001"},
        valid_req_ids={"REQ-API-0001"},
    )

    workspace_files = collect_workspace_files(
        tmp_path,
        model_files=[".spurolabe/model/system.sysml"],
        decision_paths=[".spurolabe/docs/decisions"],
        attachment_paths=[".spurolabe/attachments"],
        exclude=cfg.exclude,
        scanned_files=scan_result.scanned_files,
        impl_links=scan_result.impl_links,
        test_cases=[],
        decisions=[],
        attachments_by_req={},
        orphan_code_links=scan_result.orphan_code_links,
        code_attribution={
            "ignored": [
                {
                    "file": "src/gen.py",
                    "line": 1,
                    "symbol": None,
                    "scope": "file",
                    "reason": "generated stub",
                }
            ]
        },
        ignore_patterns=cfg.code_attribution.ignore,
        src_paths=["src"],
        non_executable_files=["src/types.py"],
    )

    by_path = {entry["path"]: entry for entry in workspace_files}
    assert "src/skip_dir/ignored_by_exclude.py" not in by_path
    assert "src/cache.pyc" not in by_path
    assert by_path[".spurolabe/model/system.sysml"] == {
        "path": ".spurolabe/model/system.sysml",
        "role": "model",
        "ignore_reason": None,
    }
    assert by_path[".spurolabe/docs/decisions/0001-note.md"] == {
        "path": ".spurolabe/docs/decisions/0001-note.md",
        "role": "decision",
        "ignore_reason": None,
    }
    assert by_path[".spurolabe/attachments/diagram.png"] == {
        "path": ".spurolabe/attachments/diagram.png",
        "role": "attachment",
        "ignore_reason": None,
    }
    assert by_path["src/styles.css"] == {
        "path": "src/styles.css",
        "role": "asset",
        "ignore_reason": None,
    }
    assert by_path["src/tagged.py"] == {
        "path": "src/tagged.py",
        "role": "impl",
        "ignore_reason": None,
    }
    assert by_path["src/untagged.py"] == {
        "path": "src/untagged.py",
        "role": "impl",
        "ignore_reason": None,
    }
    assert by_path["src/__init__.py"] == {
        "path": "src/__init__.py",
        "role": "impl",
        "ignore_reason": "config",
    }
    assert by_path["src/gen.py"] == {
        "path": "src/gen.py",
        "role": "impl",
        "ignore_reason": "inline",
    }
    assert by_path["src/types.py"] == {
        "path": "src/types.py",
        "role": "impl",
        "ignore_reason": "no_executable_symbols",
    }
    assert by_path["tests/test_tagged.py"] == {
        "path": "tests/test_tagged.py",
        "role": "test",
        "ignore_reason": None,
    }
    assert by_path["tests/test_untagged.py"] == {
        "path": "tests/test_untagged.py",
        "role": "test",
        "ignore_reason": None,
    }
    assert by_path["tests/conftest.py"] == {
        "path": "tests/conftest.py",
        "role": "test",
        "ignore_reason": "config",
    }
    assert by_path["tests/setup_inline.py"] == {
        "path": "tests/setup_inline.py",
        "role": "test",
        "ignore_reason": "inline",
    }

    # Validate IR schema both with and without workspace_files (backward compatibility).
    ir_with = build_ir(_minimal_extract(), tmp_path, workspace_files=workspace_files)
    assert "workspace_files" in ir_with
    assert validate_ir(ir_with) == []

    ir_without = build_ir(_minimal_extract(), tmp_path)
    assert "workspace_files" not in ir_without
    assert validate_ir(ir_without) == []
