"""Tests for Open-World ontology linter rules (M1-M4) and CLI diagnostics."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.model import OpenSysMLAdapter, build_ir, validate_ir

runner = CliRunner()


def _extract_ir(tmp_path: Path, sysml_source: str, *, allow_unlinked: bool = True) -> dict:
    """Write a temporary SysML file, run OpenSysMLAdapter + build_ir, and validate schema."""
    model_file = tmp_path / "model.sysml"
    model_file.write_text(sysml_source.strip(), encoding="utf-8")
    extracted = OpenSysMLAdapter().extract([model_file], tmp_path)
    ir = build_ir(extracted, tmp_path, allow_unlinked=allow_unlinked)
    assert validate_ir(ir) == []
    return ir


# @req REQ-MOD-0008
def test_m1_id_on_definition_is_error_and_blocks_ci(tmp_path: Path) -> None:
    """Declaring REQ/FUNC IDs on Definitions must emit M1_ID_ON_DEFINITION error and block CI."""
    source = """
package M1Violation {
    part def <'FUNC-APP-0001'> BadPartDef {
        doc /* Incorrectly tagged part definition. */
    }
    part <'FUNC-SYS-0001'> app : BadPartDef {
        doc /* Root instance. */
    }
    requirement def <'REQ-APP-0001'> BadReqDef {
        doc /* Incorrectly tagged requirement definition. */
    }
    requirement <'REQ-APP-0002'> validLeaf : BadReqDef {
        doc /* Valid leaf usage. */
    }
}
"""
    ir = _extract_ir(tmp_path, source, allow_unlinked=True)
    m1_diags = [d for d in ir["diagnostics"] if d["code"] == "M1_ID_ON_DEFINITION"]
    assert len(m1_diags) == 2
    assert all(d["severity"] == "error" for d in m1_diags)
    assert ir["summary"]["counts"]["structural_errors"] >= 2
    assert ir["summary"]["overall_status"] == "fail"
    assert ir["summary"]["ci_gate"]["passed"] is False
    assert ir["summary"]["ci_gate"]["exit_code"] == 1


# @req REQ-MOD-0009
def test_m2_req_depth_exceeded_warns_at_depth_6(tmp_path: Path) -> None:
    """Requirement nesting beyond 5 levels should warn only on depth >= 6 without failing CI."""
    source = """
package DepthDemo {
    part def CoreDef {
        doc /* Core subsystem. */
        perform action <'FUNC-COR-0001'> runCore {
            doc /* Execute core work. */
        }
    }
    part <'FUNC-SYS-0001'> core : CoreDef {
        doc /* Root instance. */
    }
    requirement <'REQ-SYS-0001'> level1 {
        doc /* Depth 1 requirement group. */
        requirement <'REQ-COR-0001'> level2 {
            doc /* Depth 2 requirement group. */
            requirement <'REQ-COR-0002'> level3 {
                doc /* Depth 3 requirement group. */
                requirement <'REQ-COR-0003'> level4 {
                    doc /* Depth 4 requirement group. */
                    requirement <'REQ-COR-0004'> level5 {
                        doc /* Depth 5 allowed leaf requirement. */
                        requirement <'REQ-COR-0005'> level6 {
                            doc /* Depth 6 overly deep requirement. */
                        }
                    }
                }
            }
        }
    }
    allocate core.runCore to level1.level2.level3.level4.level5.level6;
}
"""
    ir = _extract_ir(tmp_path, source, allow_unlinked=True)
    m2_diags = [d for d in ir["diagnostics"] if d["code"] == "M2_REQ_DEPTH_EXCEEDED"]
    assert len(m2_diags) == 1
    assert m2_diags[0]["severity"] == "warning"
    assert "REQ-COR-0005" in m2_diags[0]["message"]
    assert "maximum recommended depth is 5" in m2_diags[0]["message"]
    assert ir["summary"]["counts"]["structural_errors"] == 0
    assert ir["summary"]["ci_gate"]["exit_code"] == 0


# @req REQ-MOD-0010
def test_m3_missing_doc_warns_without_duplicating_root_part(tmp_path: Path) -> None:
    """Missing docs emit M3_MISSING_DOC once per undocumented element without double-counting."""
    source = """
package MissingDocDemo {
    part def CoreDef {
        perform action <'FUNC-COR-0001'> undocumentedAction;
        perform action <'FUNC-COR-0002'> documentedAction {
            doc /* Documented feature. */
        }
    }
    part <'FUNC-SYS-0001'> rootApp : CoreDef;
    requirement <'REQ-SYS-0001'> rootReq {
        doc /* Documented parent requirement. */
        requirement <'REQ-COR-0001'> undocumentedReq;
    }
    allocate rootApp.undocumentedAction to rootReq.undocumentedReq;
}
"""
    ir = _extract_ir(tmp_path, source, allow_unlinked=True)
    m3_diags = [d for d in ir["diagnostics"] if d["code"] == "M3_MISSING_DOC"]
    messages = [d["message"] for d in m3_diags]
    assert len(m3_diags) == 3
    assert all(d["severity"] == "warning" for d in m3_diags)
    assert any("Component 'rootApp'" in msg for msg in messages)
    assert any("Feature 'FUNC-COR-0001'" in msg for msg in messages)
    assert any("Requirement 'REQ-COR-0001'" in msg for msg in messages)
    # Root part FUNC-SYS-0001 must not emit a duplicate M3 warning as both Component and Feature.
    assert not any("FUNC-SYS-0001" in msg for msg in messages)


# @req REQ-MOD-0011
def test_m4_unowned_feature_warns_for_standalone_action_not_root_part(tmp_path: Path) -> None:
    """Standalone action FUNCs warn with M4_UNOWNED_FEATURE while root part FUNCs do not."""
    source = """
package UnownedFeatureDemo {
    part def CoreDef {
        doc /* Core subsystem. */
        perform action <'FUNC-COR-0001'> ownedAction {
            doc /* Owned action. */
        }
    }
    part <'FUNC-SYS-0001'> app : CoreDef {
        doc /* Root system part should never trigger M4. */
    }
    action <'FUNC-ORP-0001'> standaloneAction {
        doc /* Top-level unowned action. */
    }
    requirement <'REQ-SYS-0001'> rootReq {
        doc /* Root requirement. */
        requirement <'REQ-COR-0001'> leafReq {
            doc /* Leaf requirement. */
        }
    }
    allocate app.ownedAction to rootReq.leafReq;
}
"""
    ir = _extract_ir(tmp_path, source, allow_unlinked=True)
    m4_diags = [d for d in ir["diagnostics"] if d["code"] == "M4_UNOWNED_FEATURE"]
    assert len(m4_diags) == 1
    assert m4_diags[0]["severity"] == "warning"
    assert "FUNC-ORP-0001" in m4_diags[0]["message"]
    assert "FUNC-SYS-0001" not in m4_diags[0]["message"]


# @req REQ-MOD-0007
def test_open_world_accepts_future_sysml_constructs_cleanly(tmp_path: Path) -> None:
    """Future SysML v2 constructs (use case/constraint/verification/attribute) must not error."""
    source = """
package FutureExtensionsDemo {
    private import ScalarValues::*;
    private import VerificationCases::*;

    attribute def RetryConfig {
        doc /* Scalar configuration attribute definition (non-port). */
    }

    constraint def PositiveRetryLimit {
        doc /* Future standalone constraint definition. */
    }

    use case def SubmitJobUseCase {
        doc /* Phase 2 use case element safely ignored by P1 extractor. */
    }

    part def WorkerDef {
        doc /* Documented worker component. */
        perform action <'FUNC-WRK-0001'> runJob {
            doc /* Execute background job. */
        }
    }

    part <'FUNC-SYS-0001'> systemRoot : WorkerDef {
        doc /* Root system instance. */
    }

    requirement <'REQ-SYS-0001'> rootReq {
        doc /* Root requirement. */
        requirement <'REQ-WRK-0001'> jobExecReq {
            doc /* Jobs execute reliably. */
        }
    }

    verification def VerifyJobExecution {
        subject w : WorkerDef;
        objective {
            verify rootReq.jobExecReq;
        }
        return verdict : VerdictKind = VerdictKind::pass;
    }

    allocate systemRoot.runJob to rootReq.jobExecReq;
}
"""
    ir = _extract_ir(tmp_path, source, allow_unlinked=True)
    assert ir["summary"]["model_valid"] is True
    assert ir["summary"]["counts"]["structural_errors"] == 0
    assert ir["diagnostics"] == []


# @req REQ-MOD-0008
def test_cli_check_prints_diagnostic_details_for_m1_error(tmp_path: Path) -> None:
    """`spurolabe check` should print [ERROR] M1_ID_ON_DEFINITION with file:line and exit 1."""
    init_res = runner.invoke(app, ["init", "--target", "none", "--workspace", str(tmp_path)])
    assert init_res.exit_code == 0, init_res.output

    sysml_path = tmp_path / ".spurolabe" / "model" / "system.sysml"
    sysml_path.write_text(
        """
package CliDiagDemo {
    part def <'FUNC-BAD-0001'> BrokenDef {
        doc /* Bad definition ID. */
    }
    part <'FUNC-SYS-0001'> app : BrokenDef {
        doc /* Root instance. */
    }
    requirement <'REQ-SYS-0001'> rootReq {
        doc /* Root req. */
        requirement <'REQ-APP-0001'> leafReq {
            doc /* Leaf req. */
        }
    }
}
""".strip(),
        encoding="utf-8",
    )

    chk_res = runner.invoke(app, ["check", "--workspace", str(tmp_path)])
    assert chk_res.exit_code == 1, chk_res.output
    assert "[ERROR] M1_ID_ON_DEFINITION:" in chk_res.output
    assert ".spurolabe/model/system.sysml:" in chk_res.output
