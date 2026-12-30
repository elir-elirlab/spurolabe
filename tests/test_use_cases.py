"""Unit and integration tests for first-class UseCase & Actor support (REQ-MOD-0014)."""

from __future__ import annotations

from pathlib import Path

import yaml

from spurolabe.model import (
    OpenSysMLAdapter,
    analyze_git_impact,
    analyze_whatif_impact,
    build_ir,
    compute_semantic_diff,
    compute_use_case_source_hash,
    count_inferred_elements,
    scan_decisions,
    scan_model_locales,
    sync_locale_files,
    validate_ir,
)

USE_CASE_MODEL = """
package UseCaseDemo {
    private import ScalarValues::*;

    part def Developer {
        doc /* Software engineer running quality checks. */
    }
    part def CiPipeline {
        doc /* Automated CI workflow enforcing gates. */
    }

    part def AppDef {
        doc /* Core application component. */
        perform action <'FUNC-CLI-0001'> runCheck {
            doc /* Execute traceability checks. */
        }
        perform action <'FUNC-CLI-0002'> inspectStatus {
            doc /* Inspect status summary. */
        }
    }

    part <'FUNC-SYS-0001'> app : AppDef {
        doc /* Root application system. */
    }

    action def CheckPipelineFlow {
        doc /* End-to-end check workflow. */
        first start then app.runCheck;
        first app.runCheck then app.inspectStatus;
        first app.inspectStatus then done;
    }

    requirement <'REQ-SYS-0001'> rootReq {
        doc /* Root requirement group. */
        requirement <'REQ-CLI-0001'> checkGateReq {
            doc /* CI check gate executes cleanly. */
        }
        requirement <'REQ-CLI-0002'> statusViewReq {
            doc /* Status summary displays clearly. */
        }
    }

    use case <'UC-CLI-0002'> viewStatus {
        doc /* [INFERRED: docs/spec.md] Inspect local traceability summary. */
        subject sys = app;
        actor dev : Developer;
        objective {
            doc /* Quickly check requirement verification progress. */
        }
    }

    use case <'UC-CLI-0001'> runQualityGate {
        doc /* Run V&V quality gate locally or in CI. */
        subject sys = app;
        actor dev : Developer;
        actor ci : CiPipeline;
        objective {
            doc /* Prevent unverified regressions from merging. */
        }
        include viewStatus;
        perform action pipeline : CheckPipelineFlow;
    }

    allocate app.runCheck to rootReq.checkGateReq;
    allocate app.inspectStatus to rootReq.statusViewReq;
    allocate runQualityGate to rootReq.checkGateReq;
    allocate viewStatus to rootReq.statusViewReq;
}
""".strip()


# @req REQ-MOD-0014
def test_use_case_extraction_no_leakage_and_status_rollup(tmp_path: Path) -> None:
    """Actors/objectives stay isolated from architecture/requirements and roll up V&V status."""
    model_file = tmp_path / "model.sysml"
    model_file.write_text(USE_CASE_MODEL + "\n", encoding="utf-8")

    extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    assert extracted.model_valid is True
    assert extracted.structural_errors == 0
    assert extracted.diagnostics == []

    # Actors must never leak into architecture nodes.
    arch_node_names = {n["name"] for n in extracted.architecture["nodes"]}
    assert arch_node_names == {"app"}
    # Objectives must never appear in requirements or emit MISSING_REQ_ID.
    assert {r["req_id"] for r in extracted.requirements} == {
        "REQ-SYS-0001",
        "REQ-CLI-0001",
        "REQ-CLI-0002",
    }

    test_cases = [
        {
            "test_id": "tests/test_cli.py::test_check",
            "req_ids": ["REQ-CLI-0001"],
            "file": "tests/test_cli.py",
            "line": 1,
            "symbol": "test_check",
            "snippet": "assert True",
            "snippet_truncated": False,
            "execution_status": "executed",
            "results": [
                {"name": "test_check", "status": "pass", "duration_ms": 1.0, "message": None}
            ],
        }
    ]
    impl_links = [
        {
            "func_id": "FUNC-CLI-0001",
            "file": "src/cli.py",
            "line": 10,
            "symbol": "run_check",
            "snippet": "def run_check(): pass",
            "snippet_truncated": False,
        }
    ]

    ir = build_ir(
        extracted,
        tmp_path,
        allow_unlinked=True,
        impl_links=impl_links,
        test_cases=test_cases,
    )
    assert validate_ir(ir) == []
    assert ir["summary"]["counts"]["use_cases_total"] == 2

    actors = {a["name"]: a for a in ir["actors"]}
    assert set(actors) == {"Developer", "CiPipeline"}
    assert actors["Developer"]["use_case_ids"] == ["UC-CLI-0001", "UC-CLI-0002"]
    assert actors["CiPipeline"]["use_case_ids"] == ["UC-CLI-0001"]

    ucs = {u["uc_id"]: u for u in ir["use_cases"]}
    uc1 = ucs["UC-CLI-0001"]
    uc2 = ucs["UC-CLI-0002"]

    assert uc1["subject_id"] == "UseCaseDemo::app"
    assert uc1["subject_name"] == "app"
    assert uc1["objective"] == "Prevent unverified regressions from merging."
    assert uc1["included_uc_ids"] == ["UC-CLI-0002"]
    assert uc1["activity_ids"] == ["UseCaseDemo::CheckPipelineFlow"]
    assert uc1["allocated_req_ids"] == ["REQ-CLI-0001"]
    # UC-CLI-0001 includes UC-CLI-0002 (unlinked), so worst status wins -> unlinked.
    assert uc2["overall_status"] == "unlinked"
    assert uc1["overall_status"] == "unlinked"
    assert uc2["review_status"] == "inferred"
    assert uc2["inferred_source"] == "docs/spec.md"

    assert count_inferred_elements(ir) == {
        "requirements": 0,
        "functions": 0,
        "components": 0,
        "use_cases": 1,
        "total": 1,
    }


# @req REQ-MOD-0014
def test_use_case_linter_validation_and_zero_tolerance(tmp_path: Path) -> None:
    """Validate M1 on use case def, M3 missing doc, MISSING/INVALID/DUPLICATE UC IDs, and 0 UCs."""
    bad_model = tmp_path / "bad.sysml"
    bad_model.write_text(
        """
package BadUc {
    part def User;
    part def SysDef {
        doc /* Root def. */
    }
    part <'FUNC-SYS-0001'> sys : SysDef {
        doc /* Root instance. */
    }
    use case def <'UC-DEF-0001'> BadDef {
        doc /* ID on definition must fail M1. */
    }
    use case missingIdUc {
        doc /* Missing short-name ID. */
        subject s = sys;
        actor u : User;
    }
    use case <'BAD-1'> invalidIdUc {
        doc /* Invalid short-name format. */
        subject s = sys;
        actor u : User;
    }
    use case <'UC-APP-0001'> firstUc {
        subject s = sys;
        actor u : User;
    }
    use case <'UC-APP-0001'> dupUc {
        doc /* Duplicate UC ID. */
        subject s = sys;
        actor u : User;
    }
}
""".strip()
        + "\n",
        encoding="utf-8",
    )

    extracted = OpenSysMLAdapter().extract([bad_model], tmp_path)
    codes = [d["code"] for d in extracted.diagnostics]
    assert "M1_ID_ON_DEFINITION" in codes
    assert "MISSING_UC_ID" in codes
    assert "INVALID_UC_ID" in codes
    assert "DUPLICATE_UC_ID" in codes
    assert "M3_MISSING_DOC" in codes

    # Zero use cases must remain valid with zero diagnostics.
    minimal = tmp_path / "minimal.sysml"
    minimal.write_text(
        """
package ZeroUc {
    part def SysDef {
        doc /* Root def. */
        perform action <'FUNC-APP-0001'> run {
            doc /* Run app. */
        }
    }
    part <'FUNC-SYS-0001'> sys : SysDef {
        doc /* Root instance. */
    }
    requirement <'REQ-SYS-0001'> req {
        doc /* Core requirement. */
    }
    allocate sys.run to req;
}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    zero_res = OpenSysMLAdapter().extract([minimal], tmp_path)
    assert zero_res.model_valid is True
    assert zero_res.structural_errors == 0
    assert zero_res.diagnostics == []
    assert zero_res.actors == []
    assert zero_res.use_cases == []


# @req REQ-MOD-0014
def test_use_case_adr_diff_impact_and_locales(tmp_path: Path) -> None:
    """End-to-end check of ADR links, semantic diff, impact analysis, and sidecar locales."""
    model_file = tmp_path / "model.sysml"
    model_file.write_text(USE_CASE_MODEL + "\n", encoding="utf-8")

    adr_dir = tmp_path / ".spurolabe" / "docs" / "decisions"
    adr_dir.mkdir(parents=True)
    (adr_dir / "0001-gate.md").write_text(
        """---
id: ADR-0001
status: accepted
links:
  - UC-CLI-0001
  - UC-CLI-9999
---

# Quality Gate Policy

## Context
Enforce traceability before merge.

## Decision
Use a single CLI gate command.

## Consequences
Consistent checks locally and in CI.
""",
        encoding="utf-8",
    )

    extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    valid_uc_ids = {u["uc_id"] for u in extracted.use_cases}
    adr_res = scan_decisions(
        tmp_path,
        decision_paths=[".spurolabe/docs/decisions"],
        valid_req_ids={r["req_id"] for r in extracted.requirements},
        valid_func_ids={f["func_id"] for f in extracted.functions},
        valid_uc_ids=valid_uc_ids,
    )
    assert adr_res.decisions[0]["linked_uc_ids"] == ["UC-CLI-0001", "UC-CLI-9999"]
    assert any(
        d["code"] == "ADR_BROKEN_LINK" and "UC-CLI-9999" in d["message"]
        for d in adr_res.diagnostics
    )

    # Keep only valid UC link for clean IR assertions.
    clean_decisions = [{**adr_res.decisions[0], "linked_uc_ids": ["UC-CLI-0001"]}]
    base_ir = build_ir(extracted, tmp_path, decisions=clean_decisions)
    assert validate_ir(base_ir) == []
    uc1 = next(u for u in base_ir["use_cases"] if u["uc_id"] == "UC-CLI-0001")
    assert uc1["decision_ids"] == ["ADR-0001"]

    # What-If impact starting from UC-CLI-0001 expands included UC, reqs, functions, and ADR.
    whatif = analyze_whatif_impact(base_ir, targets=["UC-CLI-0001"])
    assert {u["uc_id"] for u in whatif["affected_use_cases"]} == {"UC-CLI-0001", "UC-CLI-0002"}
    assert {a["name"] for a in whatif["affected_actors"]} == {"Developer", "CiPipeline"}
    assert whatif["counts"]["requirements"] == 2
    assert whatif["counts"]["decisions"] == 1

    # Git impact reverse-lookup starting from REQ-CLI-0002 propagates up to including UC-CLI-0001.
    git_ir = build_ir(
        extracted,
        tmp_path,
        decisions=clean_decisions,
        provenance={
            "git_commit": None,
            "git_dirty": False,
            "git_base_ref": None,
            "git_changed_files": ["tests/test_status.py"],
            "test_report_path": None,
            "test_report_timestamp": None,
        },
        test_cases=[
            {
                "test_id": "tests/test_status.py::test_status",
                "req_ids": ["REQ-CLI-0002"],
                "file": "tests/test_status.py",
                "line": 1,
                "symbol": "test_status",
                "snippet": "assert True",
                "snippet_truncated": False,
                "execution_status": "not_executed",
                "results": [],
            }
        ],
    )
    git_impact = analyze_git_impact(git_ir)
    assert {u["uc_id"] for u in git_impact["affected_use_cases"]} == {"UC-CLI-0001", "UC-CLI-0002"}

    # Semantic diff detects modified UseCase objective cleanly.
    updated_model = USE_CASE_MODEL.replace(
        "Prevent unverified regressions from merging.",
        "Block unverified regressions before merge.",
    )
    model_file.write_text(updated_model + "\n", encoding="utf-8")
    updated_extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    curr_ir = build_ir(updated_extracted, tmp_path, decisions=clean_decisions)
    diff = compute_semantic_diff(base_ir, curr_ir)
    assert diff["use_cases"]["added"] == []
    assert diff["use_cases"]["removed"] == []
    assert len(diff["use_cases"]["modified"]) == 1
    assert diff["use_cases"]["modified"][0]["uc_id"] == "UC-CLI-0001"
    assert "objective" in diff["use_cases"]["modified"][0]["changed_fields"]

    # Locale sync scaffolds actors & use_cases and detects stale objective hash.
    sync_report = sync_locale_files(
        tmp_path,
        extracted,
        base_language="en",
        target_locales=["ja"],
        locale_paths=[".spurolabe/locales"],
        decisions=clean_decisions,
        prune=True,
    )
    assert sync_report.files[0].action == "created"
    ja_path = tmp_path / ".spurolabe" / "locales" / "ja.yaml"
    data = yaml.safe_load(ja_path.read_text(encoding="utf-8"))
    assert "UseCaseDemo::Developer" in data["actors"]
    assert "UC-CLI-0001" in data["use_cases"]
    data["use_cases"]["UC-CLI-0001"]["title"] = "品質ゲート実行"
    data["use_cases"]["UC-CLI-0001"]["description"] = "ローカルおよびCIでV&Vを実行する。"
    data["use_cases"]["UC-CLI-0001"]["objective"] = "未検証の退行を防ぐ。"
    data["use_cases"]["UC-CLI-0001"]["source_hash"] = compute_use_case_source_hash(
        "runQualityGate",
        "Run V&V quality gate locally or in CI.",
        "Prevent unverified regressions from merging.",
    )
    ja_path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    # Scanning against updated_extracted flags UC-CLI-0001 as L3_STALE_TRANSLATION.
    loc_res = scan_model_locales(
        tmp_path,
        updated_extracted,
        base_language="en",
        model_locales=["ja"],
        locale_paths=[".spurolabe/locales"],
        decisions=clean_decisions,
    )
    assert loc_res.localization is not None
    ja_cat = loc_res.localization["locales"]["ja"]
    assert ja_cat["use_cases"]["UC-CLI-0001"]["stale"] is True
    assert any(
        d["code"] == "L3_STALE_TRANSLATION" and "UC-CLI-0001" in d["message"]
        for d in loc_res.diagnostics
    )
