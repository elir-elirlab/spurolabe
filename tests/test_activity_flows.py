"""Unit and integration tests for Level-2 SysML v2 Activity Flow extraction (REQ-MOD-0013)."""

from __future__ import annotations

from pathlib import Path

from spurolabe.config import load_config
from spurolabe.model import scan_decisions, scan_model_locales
from spurolabe.model.ir_builder import build_ir
from spurolabe.model.opensysml_adapter import OpenSysMLAdapter
from spurolabe.model.schema_validator import validate_ir

SAMPLE_ACTIVITY_SYSML = """
package 'FlowSample' {
    private import ScalarValues::*;
    item def 'IRデータ';

    action def 'PureActionTypeDef';

    part def 'CLIDef' {
        doc /* CLI entry point. */
        perform action <'FUNC-CLI-0001'> 'チェック実行' {
            doc /* Run traceability check. */
        }
    }

    part def 'EngineDef' {
        doc /* Core analysis engine. */
        perform action <'FUNC-MOD-0001'> 'モデル抽出' {
            doc /* Extract model graph. */
        }
        perform action <'FUNC-MOD-0002'> 'コードスキャン' {
            doc /* Scan source tags. */
        }
        perform action <'FUNC-MOD-0003'> 'IR組み立て' {
            doc /* Assemble Common IR. */
        }
        perform action <'FUNC-MOD-0004'> 'キャッシュ返却' {
            doc /* Return cached IR. */
        }
    }

    part def 'SystemDef' {
        doc /* Root system assembly. */
        part 'CLI' : 'CLIDef';
        part '解析エンジン' : 'EngineDef';
    }

    part <'FUNC-SYS-0001'> '本体' : 'SystemDef' {
        doc /* Top-level app instance. */
    }

    action def '解析パイプライン' {
        doc /* [INFERRED: docs/pipeline.md] チェック実行の全体フロー。 */
        in attribute 'キャッシュ有効' : Boolean;

        first start then '本体'.'CLI'.'チェック実行';
        first '本体'.'CLI'.'チェック実行' then 'キャッシュ判定';

        decide 'キャッシュ判定';
            if 'キャッシュ有効' then '本体'.'解析エンジン'.'キャッシュ返却';
            else '並列開始';

        fork '並列開始';
            then '本体'.'解析エンジン'.'モデル抽出';
            then '本体'.'解析エンジン'.'コードスキャン';

        join '並列合流';
        first '本体'.'解析エンジン'.'モデル抽出' then '並列合流';
        first '本体'.'解析エンジン'.'コードスキャン' then '並列合流';
        first '並列合流' then '本体'.'解析エンジン'.'IR組み立て';

        flow of 'IRデータ'
            from '本体'.'解析エンジン'.'モデル抽出'
            to '本体'.'解析エンジン'.'IR組み立て';

        merge '終了合流';
        first '本体'.'解析エンジン'.'キャッシュ返却' then '終了合流';
        first '本体'.'解析エンジン'.'IR組み立て' then '終了合流';
        first '終了合流' then done;
    }

    requirement <'REQ-SYS-0001'> '全体要求' {
        doc /* Root requirement. */
        requirement <'REQ-MOD-0001'> 'モデル抽出要求' {
            doc /* Leaf requirement. */
        }
    }

    allocate '本体'.'解析エンジン'.'モデル抽出' to '全体要求'.'モデル抽出要求';
}
"""


# @req REQ-MOD-0013
def test_extract_activity_flow_level2_and_validate_ir(tmp_path: Path) -> None:
    """Activity flow extraction handles control/data edges, Japanese names, and IR schema."""
    model_file = tmp_path / "system.sysml"
    model_file.write_text(SAMPLE_ACTIVITY_SYSML, encoding="utf-8")

    extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    assert extracted.diagnostics == []

    # PureActionTypeDef has no flow body and must be excluded from activities[].
    assert len(extracted.activities) == 1
    activity = extracted.activities[0]
    assert activity["name"] == "解析パイプライン"
    assert activity["review_status"] == "inferred"
    assert activity["inferred_source"] == "docs/pipeline.md"

    nodes_by_kind: dict[str, list[dict]] = {}
    for node in activity["nodes"]:
        nodes_by_kind.setdefault(node["node_kind"], []).append(node)

    assert len(nodes_by_kind["start"]) == 1
    assert len(nodes_by_kind["end"]) == 1
    assert len(nodes_by_kind["decision"]) == 1
    assert len(nodes_by_kind["merge"]) == 1
    assert len(nodes_by_kind["fork"]) == 1
    assert len(nodes_by_kind["join"]) == 1

    # FUNC-backed nodes must be deduplicated even when referenced by both TransitionUsage
    # (no PartUsage chain) and SuccessionAsUsage/FlowUsage (with PartUsage chain).
    action_func_ids = {node["func_id"] for node in nodes_by_kind["action"]}
    assert action_func_ids == {
        "FUNC-CLI-0001",
        "FUNC-MOD-0001",
        "FUNC-MOD-0002",
        "FUNC-MOD-0003",
        "FUNC-MOD-0004",
    }
    assert len(nodes_by_kind["action"]) == 5

    # Verify decision guards and lightweight ItemDef data flow edge.
    guards = {edge["guard"] for edge in activity["edges"] if edge["guard"] is not None}
    assert guards == {"キャッシュ有効", "else"}

    data_flows = [edge for edge in activity["edges"] if edge["edge_kind"] == "flow"]
    assert len(data_flows) == 1
    assert data_flows[0]["item_label"] == "IRデータ"
    assert data_flows[0]["from_node_id"].endswith("::func::FUNC-MOD-0001")
    assert data_flows[0]["to_node_id"].endswith("::func::FUNC-MOD-0003")

    # Build IR with a passing test on REQ-MOD-0001 and verify status propagation onto node.
    ir = build_ir(
        extracted,
        tmp_path,
        impl_links=[
            {
                "func_id": "FUNC-MOD-0001",
                "file": "src/extract.py",
                "line": 10,
                "symbol": "extract_model",
                "snippet": "def extract_model(): pass",
                "snippet_truncated": False,
            }
        ],
        test_cases=[
            {
                "test_id": "tests/test_extract.py::test_ok",
                "req_ids": ["REQ-MOD-0001"],
                "file": "tests/test_extract.py",
                "line": 5,
                "symbol": "test_ok",
                "snippet": "def test_ok(): pass",
                "snippet_truncated": False,
                "execution_status": "executed",
                "results": [
                    {"name": "test_ok", "status": "pass", "duration_ms": 1.0, "message": None}
                ],
            }
        ],
    )
    assert validate_ir(ir) == []

    mod_node = next(n for n in ir["activities"][0]["nodes"] if n["func_id"] == "FUNC-MOD-0001")
    assert mod_node["allocated_req_ids"] == ["REQ-MOD-0001"]
    assert mod_node["status"] == "pass"
    engine_node = next(n for n in ir["architecture"]["nodes"] if n["name"] == "解析エンジン")
    assert mod_node["owner_component_id"] == engine_node["id"]


# @req REQ-MOD-0013
def test_repo_self_model_activity_flow_is_valid() -> None:
    """Spurolabe's own dogfooding .spurolabe/model/system.sysml exposes a clean pipeline flow."""
    repo_root = Path(__file__).resolve().parent.parent
    model_file = repo_root / ".spurolabe" / "model" / "system.sysml"

    extracted = OpenSysMLAdapter().extract([model_file], repo_root)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    assert extracted.diagnostics == []

    flow_names = {act["name"] for act in extracted.activities}
    assert {
        "VVAnalysisPipeline",
        "WorkspaceInitDiscoverFlow",
        "WorkspaceSyncFreshnessFlow",
        "LiveDashboardAnalysisFlow",
        "OfflineHtmlSnapshotFlow",
    }.issubset(flow_names)

    pipeline = next(
        (act for act in extracted.activities if act["name"] == "VVAnalysisPipeline"),
        None,
    )
    assert pipeline is not None
    assert any(
        edge["edge_kind"] == "flow" and edge["item_label"] == "CommonIRData"
        for edge in pipeline["edges"]
    )
    assert any(node.get("func_id") == "FUNC-MOD-0009" for node in pipeline["nodes"])

    config = load_config(repo_root)
    decision_result = scan_decisions(
        repo_root,
        decision_paths=config.decision_paths,
        exclude=config.exclude,
    )
    locale_result = scan_model_locales(
        repo_root,
        extracted,
        base_language=config.model_language,
        model_locales=config.model_locales,
        locale_paths=config.locale_paths,
        decisions=decision_result.decisions,
    )
    assert locale_result.localization is not None
    ja_stats = locale_result.localization["locales"]["ja"]["stats"]
    assert ja_stats["missing"] == 0
    assert ja_stats["stale"] == 0
    assert ja_stats["orphan"] == 0
    assert "ADR-0001" in locale_result.localization["locales"]["ja"]["decisions"]
    assert "ADR-0002" in locale_result.localization["locales"]["ja"]["decisions"]

    ir = build_ir(
        extracted,
        repo_root,
        decisions=decision_result.decisions,
        extra_diagnostics=locale_result.diagnostics,
        localization=locale_result.localization,
    )
    assert validate_ir(ir) == []
