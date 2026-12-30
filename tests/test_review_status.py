"""Tests for [INFERRED] draft metadata parsing, semantic diffing, and CLI review notes."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.model import (
    OpenSysMLAdapter,
    build_ir,
    compute_semantic_diff,
    count_inferred_elements,
    parse_review_metadata,
    validate_ir,
)

runner = CliRunner()


# @req REQ-MOD-0005
def test_parse_review_metadata_extracts_status_source_and_clean_doc() -> None:
    """Verify [INFERRED] markers strip cleanly without altering confirmed docs."""
    assert parse_review_metadata(None) == ("confirmed", None, None)
    assert parse_review_metadata("Normal doc text.") == ("confirmed", None, "Normal doc text.")
    assert parse_review_metadata("[INFERRED] Draft description.") == (
        "inferred",
        None,
        "Draft description.",
    )
    assert parse_review_metadata("  [inferred: src/auth.py:12] Validates JWT expiry.") == (
        "inferred",
        "src/auth.py:12",
        "Validates JWT expiry.",
    )
    assert parse_review_metadata("[INFERRED]") == ("inferred", None, None)


# @req REQ-MOD-0005
def test_inferred_markers_populate_ir_diff_and_nonblocking_cli_note(tmp_path: Path) -> None:
    """Verify [INFERRED] tags flow through adapter, IR schema, semantic diff, and CLI check."""
    inferred_sysml = """
package DraftSystem {
    part def AuthDef {
        doc /* Handles token validation. */
        perform action <'FUNC-AUTH-0001'> verifyToken {
            doc /* [INFERRED: src/auth.py] Check token signature and expiry. */
        }
    }
    part <'FUNC-SYS-0001'> app : AuthDef {
        doc /* [INFERRED] Root app instance. */
    }
    requirement <'REQ-SYS-0001'> sysReqs {
        doc /* System requirements. */
        requirement <'REQ-AUTH-0001'> rejectExpiredToken {
            doc /* [INFERRED: src/auth.py] Expired tokens must be rejected. */
        }
    }
    allocate app.verifyToken to sysReqs.rejectExpiredToken;
}
"""
    model_dir = tmp_path / ".spurolabe" / "model"
    model_dir.mkdir(parents=True)
    model_file = model_dir / "system.sysml"
    model_file.write_text(inferred_sysml.strip() + "\n", encoding="utf-8")
    (tmp_path / ".spurolabe" / "config.toml").write_text(
        'model_paths = [".spurolabe/model"]\nstrict = false\n',
        encoding="utf-8",
    )

    extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    # Real doc text after [INFERRED...] must satisfy M3_MISSING_DOC with zero warnings.
    assert [d for d in extracted.diagnostics if d["code"] == "M3_MISSING_DOC"] == []

    inferred_ir = build_ir(extracted, tmp_path)
    assert validate_ir(inferred_ir) == []

    req_leaf = next(r for r in inferred_ir["requirements"] if r["req_id"] == "REQ-AUTH-0001")
    assert req_leaf["review_status"] == "inferred"
    assert req_leaf["inferred_source"] == "src/auth.py"
    assert req_leaf["description"] == "Expired tokens must be rejected."

    func_verify = next(f for f in inferred_ir["functions"] if f["func_id"] == "FUNC-AUTH-0001")
    assert func_verify["review_status"] == "inferred"
    assert func_verify["inferred_source"] == "src/auth.py"
    assert func_verify["description"] == "Check token signature and expiry."

    root_node = next(
        n for n in inferred_ir["architecture"]["nodes"] if n["func_id"] == "FUNC-SYS-0001"
    )
    assert root_node["review_status"] == "inferred"
    assert root_node["inferred_source"] is None
    assert root_node["description"] == "Root app instance."

    # Root part FUNC-SYS-0001 is counted as a component, not double-counted under functions.
    counts = count_inferred_elements(inferred_ir)
    assert counts == {
        "requirements": 1,
        "functions": 1,
        "components": 1,
        "use_cases": 0,
        "total": 3,
    }

    # `spurolabe check` exits 0 (non-blocking) and surfaces the AI-inferred review note.
    check_res = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert check_res.exit_code == 0, check_res.output
    assert (
        "Note: 3 AI-inferred item(s) awaiting human review (reqs=1, features=1, components=1)."
        in check_res.output
    )

    # Confirming REQ-AUTH-0001 by removing [INFERRED: ...] appears in semantic diff.
    confirmed_sysml = inferred_sysml.replace(
        "[INFERRED: src/auth.py] Expired tokens must be rejected.",
        "Expired tokens must be rejected.",
    )
    model_file.write_text(confirmed_sysml.strip() + "\n", encoding="utf-8")
    confirmed_extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    confirmed_ir = build_ir(confirmed_extracted, tmp_path)
    assert validate_ir(confirmed_ir) == []

    diff = compute_semantic_diff(inferred_ir, confirmed_ir)
    mod_entry = next(m for m in diff["requirements"]["modified"] if m["req_id"] == "REQ-AUTH-0001")
    assert set(mod_entry["changed_fields"]) == {"review_status", "inferred_source"}
