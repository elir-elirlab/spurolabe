"""Tests for DesignDecision (ADR) Markdown scanner and run_analysis integration."""

from __future__ import annotations

from pathlib import Path

from spurolabe.config import load_config
from spurolabe.model import scan_decisions, validate_ir
from spurolabe.service import run_analysis


# @req REQ-MOD-0012
def test_scan_decisions_parses_yaml_sections_and_filename_fallback(tmp_path: Path) -> None:
    """Parse YAML frontmatter, normalize dates, infer ADR IDs, and extract EN/JA sections."""
    decisions_dir = tmp_path / ".spurolabe" / "docs" / "decisions"
    decisions_dir.mkdir(parents=True)

    (decisions_dir / "0001-use-yaml.md").write_text(
        """
---
id: ADR-0001
status: accepted
date: 2026-12-13
superseded_by: null
links:
  - REQ-SYS-0001
  - FUNC-MOD-0007
---

# Use YAML Frontmatter for ADRs

## Context
Sessions lose design rationale without structured ADRs.

## Decision
Store ADRs as Markdown with YAML frontmatter.

## Consequences
Easy to diff and parse deterministically.
""".lstrip(),
        encoding="utf-8",
    )

    # Omit 'id' and 'title' in frontmatter to exercise filename prefix + Japanese H2 extraction.
    (decisions_dir / "0002-ja-headings.md").write_text(
        """
---
status: proposed
links: REQ-MOD-0001
---

# 日本語見出しのADR

## 背景・課題
既存の課題背景。

## 決定内容
採用した方針。

## 結果・トレードオフ
想定される影響。
""".lstrip(),
        encoding="utf-8",
    )

    result = scan_decisions(
        tmp_path,
        decision_paths=[".spurolabe/docs/decisions"],
        valid_req_ids={"REQ-SYS-0001", "REQ-MOD-0001"},
        valid_func_ids={"FUNC-MOD-0007"},
    )
    assert result.diagnostics == []
    assert [d["adr_id"] for d in result.decisions] == ["ADR-0001", "ADR-0002"]

    adr1, adr2 = result.decisions
    assert adr1["title"] == "Use YAML Frontmatter for ADRs"
    assert adr1["status"] == "accepted"
    assert adr1["date"] == "2026-12-13"
    assert adr1["linked_req_ids"] == ["REQ-SYS-0001"]
    assert adr1["linked_func_ids"] == ["FUNC-MOD-0007"]
    assert adr1["context"] == "Sessions lose design rationale without structured ADRs."
    assert adr1["decision"] == "Store ADRs as Markdown with YAML frontmatter."
    assert adr1["consequences"] == "Easy to diff and parse deterministically."
    assert adr1["file"] == ".spurolabe/docs/decisions/0001-use-yaml.md"

    assert adr2["adr_id"] == "ADR-0002"
    assert adr2["title"] == "日本語見出しのADR"
    assert adr2["status"] == "proposed"
    assert adr2["context"] == "既存の課題背景。"
    assert adr2["decision"] == "採用した方針。"
    assert adr2["consequences"] == "想定される影響。"


# @req REQ-MOD-0012
def test_scan_decisions_diagnostics_and_immutable_history_rule(tmp_path: Path) -> None:
    """Active ADRs warn on broken links; deprecated/superseded history stays warning-free."""
    decisions_dir = tmp_path / ".spurolabe" / "docs" / "decisions"
    decisions_dir.mkdir(parents=True)

    # Active accepted ADR with unknown REQ and missing superseded_by -> ADR_BROKEN_LINK warnings.
    (decisions_dir / "0001-active-broken.md").write_text(
        """
---
id: ADR-0001
status: accepted
superseded_by: ADR-9999
links:
  - REQ-GONE-0001
  - NOT-AN-ID
---

# Active ADR with Broken Links
""".lstrip(),
        encoding="utf-8",
    )

    # Deprecated/superseded ADRs pointing to deleted IDs must emit zero broken-link warnings.
    (decisions_dir / "0002-historical-deprecated.md").write_text(
        """
---
id: ADR-0002
status: deprecated
links:
  - REQ-DELETED-0001
  - FUNC-DELETED-0001
---

# Old Deprecated Decision
""".lstrip(),
        encoding="utf-8",
    )
    (decisions_dir / "0003-historical-superseded.md").write_text(
        """
---
id: ADR-0003
status: superseded
superseded_by: ADR-0001
links:
  - REQ-OLD-0001
---

# Old Superseded Decision
""".lstrip(),
        encoding="utf-8",
    )

    # Duplicate ID, invalid status, and malformed YAML frontmatter emit warnings and skip cleanly.
    (decisions_dir / "0004-dup.md").write_text(
        "---\nid: ADR-0001\nstatus: accepted\n---\n# Duplicate\n",
        encoding="utf-8",
    )
    (decisions_dir / "0005-bad-status.md").write_text(
        "---\nid: ADR-0005\nstatus: unknown_state\n---\n# Bad Status\n",
        encoding="utf-8",
    )
    (decisions_dir / "0006-bad-yaml.md").write_text(
        "---\nid: ADR-0006\nlinks: [unclosed\n---\n# Bad YAML\n",
        encoding="utf-8",
    )

    result = scan_decisions(
        tmp_path,
        decision_paths=[".spurolabe/docs/decisions"],
        valid_req_ids=set(),
        valid_func_ids=set(),
    )

    assert [d["adr_id"] for d in result.decisions] == ["ADR-0001", "ADR-0002", "ADR-0003"]
    diag_codes = [d["code"] for d in result.diagnostics]
    assert diag_codes.count("ADR_BROKEN_LINK") == 3
    assert "ADR_DUPLICATE_ID" in diag_codes
    assert "ADR_INVALID_STATUS" in diag_codes
    assert "ADR_INVALID_FRONTMATTER" in diag_codes
    assert all(
        d["severity"] == "warning" and d["source"] == "decision_scanner" for d in result.diagnostics
    )
    # Ensure historical ADRs produced no diagnostics.
    assert not any(
        "ADR-0002" in d["message"] or "ADR-0003" in d["message"] for d in result.diagnostics
    )


def test_scan_decisions_handles_missing_directory_and_e2e_run_analysis(tmp_path: Path) -> None:
    """Missing decision dir returns empty list; run_analysis validates IR decisions."""
    missing_res = scan_decisions(tmp_path, decision_paths=[".spurolabe/docs/decisions"])
    assert missing_res.decisions == []
    assert missing_res.diagnostics == []

    # Build minimal workspace to exercise run_analysis + config decision_paths end-to-end.
    (tmp_path / ".spurolabe" / "model").mkdir(parents=True)
    (tmp_path / ".spurolabe" / "config.toml").write_text(
        """
model_paths = [".spurolabe/model"]
decision_paths = [".spurolabe/docs/decisions"]
src_paths = ["src"]
test_paths = ["tests"]
strict = false
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / ".spurolabe" / "model" / "system.sysml").write_text(
        """
package MiniApp {
    part def CoreDef {
        doc /* Core subsystem. */
        perform action <'FUNC-COR-0001'> runCore {
            doc /* Run core logic. */
        }
    }
    part <'FUNC-SYS-0001'> app : CoreDef {
        doc /* Root instance. */
    }
    requirement <'REQ-SYS-0001'> sysReq {
        doc /* Top requirement. */
        requirement <'REQ-COR-0001'> coreReq {
            doc /* Core requirement. */
        }
    }
    allocate app.runCore to sysReq.coreReq;
}
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / ".spurolabe" / "docs" / "decisions").mkdir(parents=True)
    (tmp_path / ".spurolabe" / "docs" / "decisions" / "0001-core-choice.md").write_text(
        """
---
status: accepted
date: 2026-12-13
links:
  - REQ-COR-0001
  - FUNC-COR-0001
---

# Choose Simple Core Architecture

## Context
Need minimal core boundary.

## Decision
Keep a single CoreDef component.
""".lstrip(),
        encoding="utf-8",
    )

    cfg = load_config(tmp_path)
    assert cfg.decision_paths == [".spurolabe/docs/decisions"]
    analysis = run_analysis(tmp_path, cfg)
    assert validate_ir(analysis.ir) == []
    assert analysis.ir["summary"]["ci_gate"]["passed"] is True
    assert len(analysis.ir["decisions"]) == 1
    assert analysis.ir["decisions"][0]["adr_id"] == "ADR-0001"
    assert analysis.ir["decisions"][0]["linked_req_ids"] == ["REQ-COR-0001"]
    assert analysis.ir["decisions"][0]["linked_func_ids"] == ["FUNC-COR-0001"]
