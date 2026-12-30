"""Tests for sidecar model localization scanning, staleness detection, and CLI workflows."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import ConfigValidationError, load_config
from spurolabe.model import (
    ModelExtractResult,
    build_ir,
    compute_decision_source_hash,
    compute_semantic_diff,
    compute_source_hash,
    scan_model_locales,
    sync_locale_files,
    validate_ir,
)

runner = CliRunner()


def _sample_extract() -> ModelExtractResult:
    """Build a minimal synthetic ModelExtractResult covering all 5 core model sections."""
    return ModelExtractResult(
        opensysml_version="0.14.0",
        model_files=[".spurolabe/model/system.sysml"],
        model_valid=True,
        structural_errors=0,
        requirements=[
            {
                "req_id": "REQ-SYS-0001",
                "parent_req_id": None,
                "children_req_ids": ["REQ-API-0001", "REQ-UI-0001"],
                "is_leaf": False,
                "qname": "Sample::systemReqs",
                "def_qname": None,
                "title": "systemReqs",
                "description": "Top-level requirements.",
                "review_status": "confirmed",
                "inferred_source": None,
                "constraints": [],
                "location": {
                    "file": ".spurolabe/model/system.sysml",
                    "line": 10,
                    "column": None,
                    "end_line": None,
                    "end_column": None,
                },
                "satisfied_by": [],
                "allocated_functions": [],
                "model_verifications": [],
                "model_check_status": "not_applicable",
                "impl_links": [],
                "test_case_ids": [],
                "warning_reasons": [],
                "overall_status": "unlinked",
            },
            {
                "req_id": "REQ-API-0001",
                "parent_req_id": "REQ-SYS-0001",
                "children_req_ids": [],
                "is_leaf": True,
                "qname": "Sample::systemReqs::apiEndpoint",
                "def_qname": None,
                "title": "apiEndpoint",
                "description": "Updated API requirement text.",
                "review_status": "confirmed",
                "inferred_source": None,
                "constraints": [],
                "location": {
                    "file": ".spurolabe/model/system.sysml",
                    "line": 12,
                    "column": None,
                    "end_line": None,
                    "end_column": None,
                },
                "satisfied_by": [],
                "allocated_functions": ["FUNC-API-0001"],
                "model_verifications": [],
                "model_check_status": "not_applicable",
                "impl_links": [],
                "test_case_ids": [],
                "warning_reasons": [],
                "overall_status": "unlinked",
            },
            {
                "req_id": "REQ-UI-0001",
                "parent_req_id": "REQ-SYS-0001",
                "children_req_ids": [],
                "is_leaf": True,
                "qname": "Sample::systemReqs::dashboardView",
                "def_qname": None,
                "title": "dashboardView",
                "description": "Render dashboard overview.",
                "review_status": "confirmed",
                "inferred_source": None,
                "constraints": [],
                "location": {
                    "file": ".spurolabe/model/system.sysml",
                    "line": 15,
                    "column": None,
                    "end_line": None,
                    "end_column": None,
                },
                "satisfied_by": [],
                "allocated_functions": [],
                "model_verifications": [],
                "model_check_status": "not_applicable",
                "impl_links": [],
                "test_case_ids": [],
                "warning_reasons": [],
                "overall_status": "unlinked",
            },
        ],
        functions=[
            {
                "func_id": "FUNC-API-0001",
                "qname": "Sample::ApiDef::serveApi",
                "title": "serveApi",
                "description": "Serve JSON API.",
                "review_status": "confirmed",
                "inferred_source": None,
                "kind": "perform action",
                "owner_component_id": "Sample::app::api",
                "allocated_req_ids": ["REQ-API-0001"],
                "impl_links": [],
                "overall_status": "none",
                "location": {
                    "file": ".spurolabe/model/system.sysml",
                    "line": 5,
                    "column": None,
                    "end_line": None,
                    "end_column": None,
                },
            }
        ],
        architecture={
            "nodes": [
                {
                    "id": "Sample::app::api",
                    "qname": "Sample::app::api",
                    "name": "api",
                    "description": "API server component.",
                    "review_status": "confirmed",
                    "inferred_source": None,
                    "kind": "part",
                    "def_qname": "Sample::ApiDef",
                    "func_id": None,
                    "owned_func_ids": ["FUNC-API-0001"],
                    "parent_id": None,
                    "children_ids": [],
                    "ports": [],
                    "allocated_req_ids": [],
                    "status": "none",
                    "location": {
                        "file": ".spurolabe/model/system.sysml",
                        "line": 3,
                        "column": None,
                        "end_line": None,
                        "end_column": None,
                    },
                }
            ],
            "connections": [],
            "mermaid": None,
        },
        activities=[
            {
                "id": "Sample::RequestFlow",
                "qname": "Sample::RequestFlow",
                "name": "RequestFlow",
                "description": "Handle HTTP request.",
                "review_status": "confirmed",
                "inferred_source": None,
                "owner_component_id": None,
                "nodes": [],
                "edges": [],
                "mermaid": None,
                "location": None,
            }
        ],
        behaviors=[
            {
                "id": "Sample::JobState",
                "qname": "Sample::JobState",
                "kind": "state def",
                "func_id": None,
                "owner_component_id": "Sample::app::api",
                "states": [
                    {
                        "id": "Sample::JobState::idle",
                        "qname": "Sample::JobState::idle",
                        "name": "idle",
                        "func_id": None,
                        "is_initial": True,
                        "parent_id": None,
                        "allocated_req_ids": [],
                        "status": "none",
                        "location": {
                            "file": ".spurolabe/model/system.sysml",
                            "line": 20,
                            "column": None,
                            "end_line": None,
                            "end_column": None,
                        },
                    }
                ],
                "transitions": [],
                "mermaid": None,
            }
        ],
    )


# @req REQ-MOD-0016
def test_single_language_mode_skips_localization_and_validates_codes(tmp_path: Path) -> None:
    """Default `model_locales = []` yields localization=None and invalid codes raise error."""
    extracted = _sample_extract()
    result = scan_model_locales(
        tmp_path,
        extracted,
        base_language="en",
        model_locales=[],
    )
    assert result.localization is None
    assert result.diagnostics == []

    cfg_dir = tmp_path / ".spurolabe"
    cfg_dir.mkdir()
    (cfg_dir / "config.toml").write_text(
        'model_locales = ["../evil"]\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigValidationError):
        load_config(tmp_path)


# @req REQ-MOD-0016
def test_scan_model_locales_detects_missing_orphan_stale_and_invalid(tmp_path: Path) -> None:
    """Scanner classifies L1/L2/L3 as info and L4 as warning without failing IR schema."""
    extracted = _sample_extract()
    locales_dir = tmp_path / ".spurolabe" / "locales"
    locales_dir.mkdir(parents=True)

    ja_data = {
        "locale": "ja",
        "base_language": "en",
        "requirements": {
            "REQ-SYS-0001": {
                "source_hash": compute_source_hash("systemReqs", "Top-level requirements."),
                "title": "システム要求",
                "description": "最上位の要求。",
            },
            "REQ-API-0001": {
                "source_hash": "deadbeef",  # intentional mismatch -> L3_STALE_TRANSLATION
                "title": "APIエンドポイント",
                "description": "古い説明。",
            },
            # REQ-UI-0001 intentionally omitted -> L1_MISSING_TRANSLATION
            "REQ-OLD-9999": {
                "source_hash": "12345678",
                "title": "削除された要求",
            },
        },
        "functions": {
            "FUNC-API-0001": {
                "source_hash": compute_source_hash("serveApi", "Serve JSON API."),
                "title": "API配信",
                "description": "JSON API を配信する。",
            }
        },
        "components": {
            "Sample::app::api": {
                "source_hash": compute_source_hash("api", "API server component."),
                "name": "APIサーバー",
                "description": "API コンポーネント。",
            }
        },
        "activities": {
            "Sample::RequestFlow": {
                "source_hash": compute_source_hash("RequestFlow", "Handle HTTP request."),
                "name": "リクエスト処理フロー",
                "description": "HTTP リクエスト処理。",
                "labels": {"HasCache": "キャッシュあり"},
            }
        },
        "behaviors": {
            "Sample::JobState": {
                "source_hash": compute_source_hash("JobState", None),
                "name": "ジョブ状態",
                "states": {
                    "Sample::JobState::idle": {
                        "source_hash": compute_source_hash("idle", None),
                        "name": "待機中",
                    }
                },
                "transitions": {"Start": "開始"},
            }
        },
    }
    (locales_dir / "ja.yaml").write_text(
        yaml.safe_dump(ja_data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    # Second locale with broken YAML -> L4_INVALID_LOCALE_FILE warning.
    (locales_dir / "es.yaml").write_text("requirements: [unclosed\n", encoding="utf-8")

    scan_res = scan_model_locales(
        tmp_path,
        extracted,
        base_language="en",
        model_locales=["ja", "es", "en"],  # base language 'en' ignored automatically
    )
    assert scan_res.localization is not None
    assert scan_res.localization["base_language"] == "en"
    assert list(scan_res.localization["locales"].keys()) == ["ja", "es"]

    ja_stats = scan_res.localization["locales"]["ja"]["stats"]
    # Core items: 3 reqs + 1 func + 1 comp + 1 activity + 1 behavior + 1 state = 8
    assert ja_stats == {
        "total": 8,
        "translated": 7,
        "missing": 1,
        "stale": 1,
        "orphan": 1,
    }
    assert scan_res.localization["locales"]["ja"]["requirements"]["REQ-API-0001"]["stale"] is True
    assert scan_res.localization["locales"]["ja"]["requirements"]["REQ-SYS-0001"]["stale"] is False

    es_stats = scan_res.localization["locales"]["es"]["stats"]
    assert es_stats == {"total": 8, "translated": 0, "missing": 8, "stale": 0, "orphan": 0}

    diag_codes = {(d["severity"], d["code"]) for d in scan_res.diagnostics}
    assert ("info", "L1_MISSING_TRANSLATION") in diag_codes
    assert ("info", "L2_ORPHAN_TRANSLATION") in diag_codes
    assert ("info", "L3_STALE_TRANSLATION") in diag_codes
    assert ("warning", "L4_INVALID_LOCALE_FILE") in diag_codes

    # Resulting IR validates cleanly against ir.schema.json.
    ir = build_ir(
        extracted,
        tmp_path,
        extra_diagnostics=scan_res.diagnostics,
        localization=scan_res.localization,
    )
    assert validate_ir(ir) == []

    # Backward compatibility: diff against baseline IR lacking `localization` key succeeds.
    legacy_baseline = dict(ir)
    legacy_baseline.pop("localization", None)
    assert validate_ir(legacy_baseline) == []
    diff = compute_semantic_diff(legacy_baseline, ir)
    assert diff["requirements"]["added"] == []


# @req REQ-CLI-0007
def test_locale_sync_dry_run_preserves_stale_and_prunes_orphans(tmp_path: Path) -> None:
    """`sync_locale_files` adds missing skeletons, flags stale, and prunes only with --prune."""
    extracted = _sample_extract()
    locales_dir = tmp_path / ".spurolabe" / "locales"
    locales_dir.mkdir(parents=True)

    ja_file = locales_dir / "ja.yaml"
    original_data = {
        "locale": "ja",
        "base_language": "en",
        "requirements": {
            "REQ-API-0001": {
                "source_hash": "deadbeef",
                "title": "APIエンドポイント",
                "description": "古い説明。",
            },
            "REQ-OLD-9999": {
                "source_hash": "00000000",
                "title": "古い要求",
            },
        },
    }
    ja_file.write_text(
        yaml.safe_dump(original_data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    # Dry-run does not modify disk.
    before_text = ja_file.read_text(encoding="utf-8")
    dry_report = sync_locale_files(
        tmp_path,
        extracted,
        base_language="en",
        target_locales=["ja"],
        dry_run=True,
    )
    assert dry_report.files[0].action == "updated"
    assert dry_report.files[0].stale == 1
    assert dry_report.files[0].orphan == 1
    assert ja_file.read_text(encoding="utf-8") == before_text

    # Normal sync preserves existing translation + old hash (keeps stale warning) and orphan.
    sync_report = sync_locale_files(
        tmp_path,
        extracted,
        base_language="en",
        target_locales=["ja"],
        prune=False,
    )
    assert sync_report.files[0].orphan == 1
    assert sync_report.files[0].pruned == 0
    synced_text = ja_file.read_text(encoding="utf-8")
    assert "# STALE (expected source_hash:" in synced_text
    assert "# ORPHAN" in synced_text

    parsed = yaml.safe_load(synced_text)
    assert parsed["requirements"]["REQ-API-0001"]["source_hash"] == "deadbeef"
    assert parsed["requirements"]["REQ-API-0001"]["title"] == "APIエンドポイント"
    assert "REQ-OLD-9999" in parsed["requirements"]
    assert "REQ-UI-0001" in parsed["requirements"]

    # Prune sync removes orphan keys cleanly.
    prune_report = sync_locale_files(
        tmp_path,
        extracted,
        base_language="en",
        target_locales=["ja"],
        prune=True,
    )
    assert prune_report.files[0].pruned == 1
    pruned_parsed = yaml.safe_load(ja_file.read_text(encoding="utf-8"))
    assert "REQ-OLD-9999" not in pruned_parsed["requirements"]


# @req REQ-CLI-0007
# @req REQ-MOD-0016
def test_init_with_locales_and_check_cli_end_to_end(tmp_path: Path) -> None:
    """`init --lang en --locales ja,es` scaffolds files and `check` reports locale coverage."""
    init_res = runner.invoke(
        app,
        [
            "init",
            "--target",
            "none",
            "--lang",
            "en",
            "--locales",
            "ja,es",
            "--workspace",
            str(tmp_path),
        ],
    )
    assert init_res.exit_code == 0, init_res.output

    cfg = load_config(tmp_path)
    assert cfg.model_language == "en"
    assert cfg.model_locales == ["ja", "es"]
    assert (tmp_path / ".spurolabe" / "locales" / "ja.yaml").is_file()
    assert (tmp_path / ".spurolabe" / "locales" / "es.yaml").is_file()

    # Check exits 0 even though `es.yaml` is an untranslated skeleton!
    chk_res = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert chk_res.exit_code == 0, chk_res.output
    assert "Diagnostics: 0 | Structural Errors: 0" in chk_res.output
    assert "Locales (base=en):" in chk_res.output
    assert "ja: 7/7 translated (missing=0, stale=0, orphan=0)" in chk_res.output
    assert "es: 0/7 translated (missing=7, stale=0, orphan=0)" in chk_res.output
    assert "[MISSING]" in chk_res.output

    # `locale sync --dry-run` works cleanly via CLI.
    sync_dry = runner.invoke(app, ["locale", "sync", "--dry-run", "--workspace", str(tmp_path)])
    assert sync_dry.exit_code == 0, sync_dry.output
    assert "Syncing model locales (base=en) (dry-run):" in sync_dry.output

    # Calling `locale sync` with no configured model_locales and no --lang fails clearly.
    single_dir = tmp_path / "single"
    runner.invoke(app, ["init", "--target", "none", "--workspace", str(single_dir)])
    no_locale_sync = runner.invoke(app, ["locale", "sync", "--workspace", str(single_dir)])
    assert no_locale_sync.exit_code == 1
    assert "No model_locales configured" in no_locale_sync.output


# @req REQ-MOD-0016
# @req REQ-CLI-0007
def test_adr_localization_multiline_roundtrip_stale_and_prune(tmp_path: Path) -> None:
    """`decisions:` section tracks ADRs, preserves multiline `|-` blocks, and flags drift."""
    extracted = _sample_extract()
    decisions = [
        {
            "adr_id": "ADR-0001",
            "title": "Keep single layer",
            "status": "accepted",
            "date": "2026-12-11",
            "superseded_by": None,
            "linked_req_ids": ["REQ-SYS-0001"],
            "linked_func_ids": [],
            "linked_uc_ids": [],
            "context": "Multi-layer models are verbose.",
            "decision": "Unify Feature and Function.",
            "consequences": "- Positive: compact.\n- Trade-off: broader funcs.",
            "file": ".spurolabe/docs/decisions/0001-keep-single-layer.md",
            "line": 1,
        },
        {
            "adr_id": "ADR-0002",
            "title": "Use YAML frontmatter",
            "status": "accepted",
            "date": "2026-12-13",
            "superseded_by": None,
            "linked_req_ids": [],
            "linked_func_ids": [],
            "linked_uc_ids": [],
            "context": "Rationale is lost across sessions.",
            "decision": "Store ADRs as Markdown with YAML frontmatter.",
            "consequences": "- Positive: clean diffs.\n- Trade-off: adds PyYAML.",
            "file": ".spurolabe/docs/decisions/0002-use-yaml.md",
            "line": 1,
        },
    ]
    locales_dir = tmp_path / ".spurolabe" / "locales"
    locales_dir.mkdir(parents=True)
    ja_file = locales_dir / "ja.yaml"

    ja_file.write_text(
        yaml.safe_dump(
            {
                "locale": "ja",
                "base_language": "en",
                "decisions": {
                    "ADR-0001": {
                        "source_hash": compute_decision_source_hash(
                            "Keep single layer",
                            "Multi-layer models are verbose.",
                            "Unify Feature and Function.",
                            "- Positive: compact.\n- Trade-off: broader funcs.",
                        ),
                        "title": "1 層に統合する",
                        "context": "多層モデルは冗長になる。",
                        "decision": "Feature と Function を統合する。",
                        "consequences": "- 良い点: コンパクト。\n- トレードオフ: 機能が広くなる。",
                    },
                    "ADR-9999": {
                        "source_hash": "deadbeef",
                        "title": "廃止済みADR",
                    },
                },
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    scan_res = scan_model_locales(
        tmp_path,
        extracted,
        base_language="en",
        model_locales=["ja"],
        decisions=decisions,
    )
    assert scan_res.localization is not None
    ja_cat = scan_res.localization["locales"]["ja"]
    assert ja_cat["decisions"]["ADR-0001"]["title"] == "1 層に統合する"
    assert ja_cat["decisions"]["ADR-0001"]["stale"] is False
    assert "\n" in ja_cat["decisions"]["ADR-0001"]["consequences"]
    assert ja_cat["stats"]["orphan"] == 1

    diag_pairs = {(d["severity"], d["code"], d["message"]) for d in scan_res.diagnostics}
    assert any(
        sev == "info" and code == "L1_MISSING_TRANSLATION" and "ADR-0002" in msg
        for sev, code, msg in diag_pairs
    )
    assert any(
        sev == "info" and code == "L2_ORPHAN_TRANSLATION" and "ADR-9999" in msg
        for sev, code, msg in diag_pairs
    )

    ir = build_ir(
        extracted,
        tmp_path,
        decisions=decisions,
        extra_diagnostics=scan_res.diagnostics,
        localization=scan_res.localization,
    )
    assert validate_ir(ir) == []

    # Sync renders multiline block scalar (`|-`) and adds missing ADR-0002 skeleton.
    sync_report = sync_locale_files(
        tmp_path,
        extracted,
        base_language="en",
        target_locales=["ja"],
        decisions=decisions,
        prune=False,
    )
    assert sync_report.files[0].orphan == 1
    synced_text = ja_file.read_text(encoding="utf-8")
    assert "consequences: |-" in synced_text
    assert "# ORPHAN" in synced_text

    # Mutate ADR-0001 base text -> detected as L3_STALE_TRANSLATION.
    decisions[0]["decision"] = "Unify Feature and Function in Phase 1 only."
    stale_scan = scan_model_locales(
        tmp_path,
        extracted,
        base_language="en",
        model_locales=["ja"],
        decisions=decisions,
    )
    assert stale_scan.localization is not None
    assert stale_scan.localization["locales"]["ja"]["decisions"]["ADR-0001"]["stale"] is True
    assert any(
        d["code"] == "L3_STALE_TRANSLATION" and "ADR-0001" in d["message"]
        for d in stale_scan.diagnostics
    )

    # Prune drops ADR-9999 cleanly.
    prune_report = sync_locale_files(
        tmp_path,
        extracted,
        base_language="en",
        target_locales=["ja"],
        decisions=decisions,
        prune=True,
    )
    assert prune_report.files[0].pruned == 1
    pruned_data = yaml.safe_load(ja_file.read_text(encoding="utf-8"))
    assert "ADR-9999" not in pruned_data["decisions"]
    assert pruned_data["decisions"]["ADR-0001"]["title"] == "1 層に統合する"
