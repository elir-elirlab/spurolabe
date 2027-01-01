"""Tests for multi-language Tree-sitter code attribution and unmodeled code detection."""

from __future__ import annotations

import subprocess
from pathlib import Path

from typer.testing import CliRunner

from spurolabe.cli import app
from spurolabe.config import CodeAttributionConfig, load_config
from spurolabe.model import (
    CommentCodeScanner,
    analyze_code_attribution,
    analyze_whatif_impact,
    compute_semantic_diff,
    validate_ir,
)
from spurolabe.model.ir_builder import apply_baseline_regression_gate
from spurolabe.service import AnalysisOptions, collect_workspace_files, run_analysis

runner = CliRunner()


def _init_minimal_project(
    root: Path,
    *,
    sysml: str,
    config_extra: str = "",
) -> None:
    """Create a minimal .spurolabe project layout for attribution tests."""
    (root / ".spurolabe" / "model").mkdir(parents=True, exist_ok=True)
    (root / ".spurolabe" / "reports").mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / ".spurolabe" / "config.toml").write_text(
        'model_paths = [".spurolabe/model"]\n'
        'src_paths = ["src"]\n'
        'test_paths = ["tests"]\n'
        'junit_xml = [".spurolabe/reports/*.xml"]\n' + config_extra,
        encoding="utf-8",
    )
    (root / ".spurolabe" / "model" / "system.sysml").write_text(sysml, encoding="utf-8")


# @req REQ-MOD-0017
def test_python_attribution_reachability_types_and_entrypoints(tmp_path: Path) -> None:
    """Verify Python direct, lexical, ctor, cross-file transitive, re-export, and U1/U2/U3."""
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "__init__.py").write_text(
        "from .helpers import transitive_helper\n__all__ = ['transitive_helper']\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "pkg" / "helpers.py").write_text(
        "from dataclasses import dataclass\n"
        "from typing import Protocol, TypedDict\n"
        "from enum import Enum\n\n"
        "@dataclass\n"
        "class Payload:\n"
        "    name: str\n\n"
        "class Reader(Protocol):\n"
        "    pass\n\n"
        "class Meta(TypedDict):\n"
        "    version: int\n\n"
        "class Mode(Enum):\n"
        "    FAST = 1\n\n"
        "def transitive_helper(x: int) -> int:\n"
        "    return _deep_helper(x)\n\n"
        "def _deep_helper(x: int) -> int:\n"
        "    return x + 1\n\n"
        "def dead_helper() -> int:\n"
        "    return 99\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "app.py").write_text(
        "from pkg import transitive_helper\n\n"
        "class Store:\n"
        "    def __init__(self) -> None:\n"
        "        self.items = []\n"
        "    # @func FUNC-APP-0001\n"
        "    def save(self, x: int) -> int:\n"
        "        return transitive_helper(x)\n\n"
        "@app.command()\n"
        "def shadow_cmd() -> None:\n"
        "    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "orphan_mod.py").write_text(
        "def lonely() -> int:\n    return 0\n",
        encoding="utf-8",
    )

    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res.payload is not None
    findings = {(f["code"], f["file"], f["symbol"]) for f in res.payload["findings"]}
    assert ("U2_UNMODELED_ENTRYPOINT", "src/app.py", "shadow_cmd") in findings
    assert ("U3_UNMODELED_FUNCTION", "src/pkg/helpers.py", "dead_helper") in findings
    assert ("U1_UNMODELED_FILE", "src/orphan_mod.py", None) in findings
    # Pure schema declarations & __init__.py & class __init__ must NOT be flagged.
    assert not any(
        f["symbol"] in ("Payload", "Reader", "Meta", "Mode", "Store", "Store.__init__")
        for f in res.payload["findings"]
    )
    assert not any(f["file"] == "src/pkg/__init__.py" for f in res.payload["findings"])
    # Cross-file transitive map tracks pkg/helpers.py to FUNC-APP-0001.
    assert res.file_func_map["src/pkg/helpers.py"] == ["FUNC-APP-0001"]
    assert res.payload["dynamic_coverage"] == {
        "enabled": False,
        "report_paths": [],
        "summary": None,
    }


# @req REQ-MOD-0017
def test_typescript_tsx_and_js_attribution_with_jsx_and_barrel(tmp_path: Path) -> None:
    """Verify TS/TSX JSX elements, callbacks, arrow consts, barrel re-exports, and type skips."""
    (tmp_path / "src" / "ui").mkdir(parents=True)
    (tmp_path / "src" / "ui" / "index.ts").write_text(
        "export { ChildBadge } from './ChildBadge'\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "ui" / "ChildBadge.tsx").write_text(
        "export interface BadgeProps { label: string }\n"
        "export type BadgeTone = 'ok' | 'err'\n"
        "export const ChildBadge = ({ label }: BadgeProps) => <span>{label}</span>\n"
        "export const unusedBadge = () => <span>nope</span>\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "ui" / "App.tsx").write_text(
        "import { ChildBadge } from './index'\n"
        "function handleClick() { return 1 }\n"
        "// @func FUNC-UI-0001\n"
        "export function App() {\n"
        "  return <button onClick={handleClick}><ChildBadge label='ok' /></button>\n"
        "}\n"
        "export default function ShadowPage() { return <div>shadow</div> }\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "ui" / "legacy.js").write_text(
        "export function strayHelper() { return 42 }\n",
        encoding="utf-8",
    )

    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-UI-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res.payload is not None
    findings = {(f["code"], f["file"], f["symbol"]) for f in res.payload["findings"]}
    assert ("U3_UNMODELED_FUNCTION", "src/ui/ChildBadge.tsx", "unusedBadge") in findings
    assert ("U2_UNMODELED_ENTRYPOINT", "src/ui/App.tsx", "ShadowPage") in findings
    assert ("U1_UNMODELED_FILE", "src/ui/legacy.js", None) in findings
    # ChildBadge & handleClick attributed transitively via JSX & callback reference.
    assert not any(
        f["symbol"] in ("ChildBadge", "handleClick", "BadgeProps", "BadgeTone")
        for f in res.payload["findings"]
    )
    assert res.file_func_map["src/ui/ChildBadge.tsx"] == ["FUNC-UI-0001"]


# @req REQ-MOD-0017
def test_rust_impl_owner_and_reexport_attribution(tmp_path: Path) -> None:
    """Verify Rust struct @func propagates to impl methods and pub use re-exports resolve."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "helper.rs").write_text(
        "pub fn shared_calc(x: i32) -> i32 { x * 2 }\npub fn dead_fn() -> i32 { 0 }\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "lib.rs").write_text(
        "pub mod helper;\n"
        "pub use helper::shared_calc;\n"
        "// @func FUNC-RS-0001\n"
        "pub struct Worker {\n"
        "    pub id: u32,\n"
        "}\n"
        "impl Worker {\n"
        "    pub fn run(&self) -> i32 {\n"
        "        shared_calc(self.id as i32)\n"
        "    }\n"
        "}\n"
        "fn main() {}\n",
        encoding="utf-8",
    )

    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-RS-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res.payload is not None
    findings = {(f["code"], f["file"], f["symbol"]) for f in res.payload["findings"]}
    assert ("U3_UNMODELED_FUNCTION", "src/helper.rs", "dead_fn") in findings
    assert ("U2_UNMODELED_ENTRYPOINT", "src/lib.rs", "main") in findings
    assert not any(f["symbol"] in ("Worker.run", "shared_calc") for f in res.payload["findings"])
    assert res.file_func_map["src/helper.rs"] == ["FUNC-RS-0001"]


# @req REQ-MOD-0017
def test_cpp_header_source_split_attribution_and_code_scanner(tmp_path: Path) -> None:
    """Verify C++ .hpp/.cpp owner propagation, #include resolution, and GoogleTest scanning."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "engine.hpp").write_text(
        "struct RawConfig { int count; };\n"
        "// @func FUNC-CPP-0001\n"
        "class Engine {\n"
        " public:\n"
        "  Engine();\n"
        "  int compute(int x);\n"
        "};\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "util.hpp").write_text(
        "int helper_add(int a, int b);\nint unused_cpp_fn();\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "util.cpp").write_text(
        '#include "util.hpp"\n'
        "int helper_add(int a, int b) { return a + b; }\n"
        "int unused_cpp_fn() { return 7; }\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "engine.cpp").write_text(
        '#include "engine.hpp"\n'
        '#include "util.hpp"\n'
        "Engine::Engine() {}\n"
        "int Engine::compute(int x) { return helper_add(x, 1); }\n"
        "int main() { return 0; }\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "engine_test.cpp").write_text(
        "// @req REQ-CPP-0001\nTEST(EngineTest, ComputesSum) {\n  EXPECT_EQ(3, 3);\n}\n",
        encoding="utf-8",
    )

    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-CPP-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res.payload is not None
    findings = {(f["code"], f["file"], f["symbol"]) for f in res.payload["findings"]}
    assert ("U2_UNMODELED_ENTRYPOINT", "src/engine.cpp", "main") in findings
    assert ("U1_UNMODELED_FILE", "src/util.cpp", None) in findings
    assert not any(
        f["symbol"] in ("Engine::Engine", "Engine::compute", "RawConfig")
        for f in res.payload["findings"]
    )

    # Also verify CommentCodeScanner extracts C++ @func and GoogleTest @req tags.
    scan = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-CPP-0001"},
        valid_req_ids={"REQ-CPP-0001"},
    )
    assert len(scan.impl_links) == 1
    assert scan.impl_links[0]["symbol"] == "Engine"
    assert len(scan.scanned_tests) == 1
    assert scan.scanned_tests[0].symbol == "EngineTest.ComputesSum"


# @req REQ-MOD-0017
def test_ignore_audit_and_missing_reason_warning(tmp_path: Path) -> None:
    """Valid inline ignores are audited; blank reasons emit U0 and remain unmodeled."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ignored_file.py").write_text(
        "# @spurolabe-ignore-file: Legacy migration script\n"
        "def run_migration() -> None:\n    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "mod.py").write_text(
        "# @func FUNC-APP-0001\n"
        "def active() -> int:\n    return 1\n\n"
        "# @spurolabe-ignore: Pure debug formatting helper\n"
        "def fmt_debug(x: int) -> str:\n    return str(x)\n\n"
        "# @spurolabe-ignore:\n"
        "def bad_ignore() -> int:\n    return 2\n",
        encoding="utf-8",
    )

    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res.payload is not None
    ignored = {(i["file"], i["symbol"], i["scope"], i["reason"]) for i in res.payload["ignored"]}
    assert (
        "src/ignored_file.py",
        None,
        "file",
        "Legacy migration script",
    ) in ignored
    assert (
        "src/mod.py",
        "fmt_debug",
        "symbol",
        "Pure debug formatting helper",
    ) in ignored
    u0 = [d for d in res.diagnostics if d["code"] == "U0_IGNORE_MISSING_REASON"]
    assert len(u0) == 1
    assert any(f["symbol"] == "bad_ignore" for f in res.payload["findings"])
    assert not any(f["symbol"] == "fmt_debug" for f in res.payload["findings"])
    assert not any(f["file"] == "src/ignored_file.py" for f in res.payload["findings"])


# @req REQ-MOD-0017
def test_modes_git_scope_enforcement_diff_and_impact(tmp_path: Path) -> None:
    """Cover off/file/reachability modes, changed scope, fail/fail_on_new gates, and impact."""
    sysml = """
package AttrDemo {
    part def AppDef {
        perform action <'FUNC-APP-0001'> entryFn {
            doc /* Entrypoint feature. */
        }
    }
    part <'FUNC-SYS-0001'> app : AppDef {
        doc /* Root app. */
    }
    requirement <'REQ-APP-0001'> entryReq {
        doc /* Entry requirement. */
    }
    allocate app.entryFn to entryReq;
}
""".strip()
    _init_minimal_project(tmp_path, sysml=sysml)
    (tmp_path / "src" / "helper.py").write_text(
        "def shared_util(v: int) -> int:\n    return v + 1\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "main.py").write_text(
        "from helper import shared_util\n"
        "# @func FUNC-APP-0001\n"
        "def run(v: int) -> int:\n"
        "    return shared_util(v)\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "untracked.py").write_text(
        "def rogue() -> int:\n    return 0\n",
        encoding="utf-8",
    )

    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    cfg = load_config(tmp_path)

    # mode=off omits code_attribution payload.
    off_ir = run_analysis(tmp_path, cfg, AnalysisOptions(unmodeled_mode="off")).ir
    assert validate_ir(off_ir) == []
    assert off_ir["code_attribution"] is None

    # Default warn passes CI while recording unmodeled finding.
    base_ir = run_analysis(tmp_path, cfg, AnalysisOptions()).ir
    assert validate_ir(base_ir) == []
    assert base_ir["summary"]["ci_gate"]["passed"] is True
    assert len(base_ir["code_attribution"]["findings"]) == 1

    # Impact analyzer maps transitively attributed src/helper.py to FUNC-APP-0001!
    impact = analyze_whatif_impact(
        base_ir, simulated_files=["src/helper.py"], workspace_root=tmp_path
    )
    assert impact["counts"]["unmapped_files"] == 0
    direct_func_ids = [
        fn["func_id"] for comp in impact["direct_impact"]["components"] for fn in comp["functions"]
    ] + [fn["func_id"] for fn in impact["direct_impact"]["unassigned_functions"]]
    assert direct_func_ids == ["FUNC-APP-0001"]

    # --fail-on-unmodeled blocks CI.
    fail_res = runner.invoke(
        app,
        ["check", "--fail-on-unmodeled", "--workspace", str(tmp_path)],
    )
    assert fail_res.exit_code == 1
    assert "Code Attribution" in fail_res.output
    assert "src/untracked.py" in fail_res.output

    # scope=changed ignores clean committed rogue file when unchanged.
    changed_ir = run_analysis(
        tmp_path,
        cfg,
        AnalysisOptions(unmodeled_scope="changed", fail_on_unmodeled=True),
    ).ir
    assert changed_ir["code_attribution"]["findings"] == []
    assert changed_ir["summary"]["ci_gate"]["passed"] is True

    # Adding a new unmodeled file triggers diff.code_attribution.added_unmodeled & fail_on_new.
    (tmp_path / "src" / "new_rogue.py").write_text(
        "def surprise() -> int:\n    return 99\n",
        encoding="utf-8",
    )
    curr_ir = run_analysis(tmp_path, cfg, AnalysisOptions()).ir
    curr_ir["code_attribution"]["policy"]["enforcement"] = "fail_on_new"
    curr_ir["diff"] = compute_semantic_diff(base_ir, curr_ir)
    assert curr_ir["diff"]["code_attribution"]["added_unmodeled"] == ["src/new_rogue.py::<file>"]
    assert validate_ir(curr_ir) == []
    apply_baseline_regression_gate(curr_ir, allow_regression=False)
    assert curr_ir["summary"]["ci_gate"]["passed"] is False
    assert curr_ir["summary"]["ci_gate"]["exit_code"] == 1


# @req REQ-MOD-0017
def test_top_level_module_entrypoint_and_non_executable_files(tmp_path: Path) -> None:
    """Detect top-level executable statements as <module> while marking pure schemas non-exec."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.tsx").write_text(
        "import App from './App'\n"
        "// @func FUNC-UI-0001\n"
        "createRoot(document.getElementById('root')).render(<App />)\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "App.tsx").write_text(
        "export function App() { return <div /> }\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "untracked_boot.ts").write_text(
        "runSideEffect()\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "schema.ts").write_text(
        "export interface Item { id: string }\nexport type Mode = 'a' | 'b'\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "types.py").write_text(
        "from dataclasses import dataclass\n"
        "from typing import Literal\n\n"
        "Kind = Literal['a', 'b']\n\n"
        "@dataclass\n"
        "class Record:\n"
        "    name: str\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "script.py").write_text(
        '"""Module docstring must not trigger <module>."""\nrun_job()\n',
        encoding="utf-8",
    )

    res = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=[],
        exclude=[],
        valid_func_ids={"FUNC-UI-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res.payload is not None
    findings = {(f["code"], f["file"], f["symbol"]) for f in res.payload["findings"]}
    assert ("U2_UNMODELED_ENTRYPOINT", "src/untracked_boot.ts", "<module>") in findings
    assert ("U2_UNMODELED_ENTRYPOINT", "src/script.py", "<module>") in findings
    # Tagged main.tsx and its JSX child App.tsx are attributed.
    assert not any(f["file"] in ("src/main.tsx", "src/App.tsx") for f in res.payload["findings"])
    assert res.file_func_map["src/main.tsx"] == ["FUNC-UI-0001"]
    assert res.file_func_map["src/App.tsx"] == ["FUNC-UI-0001"]
    # Pure schema files have zero executable symbols and are reported in non_executable_files.
    assert res.non_executable_files == ["src/schema.ts", "src/types.py"]
    assert not any(f["file"] in ("src/schema.ts", "src/types.py") for f in res.payload["findings"])


# @req REQ-MOD-0017
def test_all_symbols_ignored_file_and_floored_attribution_ratio(tmp_path: Path) -> None:
    """Files with all symbols inline-ignored avoid U1 and ratio floors without rounding to 1.0."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "all_ignored.py").write_text(
        "# @spurolabe-ignore: Generated helper A\n"
        "def gen_a() -> int:\n    return 1\n\n"
        "# @spurolabe-ignore: Generated helper B\n"
        "def gen_b() -> int:\n    return 2\n",
        encoding="utf-8",
    )

    res_ignored = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=[],
        exclude=[],
        valid_func_ids=set(),
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res_ignored.payload is not None
    assert res_ignored.payload["findings"] == []
    assert res_ignored.payload["metrics"]["ignored_files"] == 1
    assert res_ignored.payload["metrics"]["unmodeled_files"] == 0
    assert res_ignored.payload["metrics"]["unmodeled_symbols"] == 0
    assert res_ignored.payload["metrics"]["attribution_ratio"] == 1.0
    assert res_ignored.all_symbols_ignored_files == ["src/all_ignored.py"]

    ws_files = collect_workspace_files(
        tmp_path,
        exclude=[],
        scanned_files=[{"path": "src/all_ignored.py", "role": "impl"}],
        impl_links=[],
        test_cases=[],
        orphan_code_links=[],
        code_attribution=res_ignored.payload,
        ignore_patterns=[],
        src_paths=["src"],
        non_executable_files=res_ignored.non_executable_files,
        all_symbols_ignored_files=res_ignored.all_symbols_ignored_files,
    )
    assert ws_files == [{"path": "src/all_ignored.py", "role": "impl", "ignore_reason": "inline"}]

    # Floor check: 2/3 accounted symbols must floor to 0.6666 (not round to 0.6667).
    (tmp_path / "src" / "partial.py").write_text(
        "# @func FUNC-APP-0001\n"
        "def tracked_a() -> int:\n    return 1\n\n"
        "# @spurolabe-ignore: Debug helper\n"
        "def ignored_b() -> int:\n    return 2\n\n"
        "def stray_c() -> int:\n    return 3\n",
        encoding="utf-8",
    )
    res_floor = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=[],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res_floor.payload is not None
    # 4 accounted (gen_a, gen_b, tracked_a, ignored_b) / 5 total = 0.8 exact.
    assert res_floor.payload["metrics"]["attribution_ratio"] == 0.8

    (tmp_path / "src" / "all_ignored.py").unlink()
    res_two_thirds = analyze_code_attribution(
        tmp_path,
        src_paths=["src"],
        test_paths=[],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        config=CodeAttributionConfig(mode="reachability", scope="all", enforcement="warn"),
    )
    assert res_two_thirds.payload is not None
    assert res_two_thirds.payload["metrics"]["attribution_ratio"] == 0.6666
    assert res_two_thirds.payload["metrics"]["unmodeled_symbols"] == 1
