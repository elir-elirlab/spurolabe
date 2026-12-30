"""Unit tests for CommentCodeScanner covering Python, TypeScript, orphans, and snippets."""

from __future__ import annotations

from pathlib import Path

from spurolabe.model import CommentCodeScanner
from spurolabe.model.code_scanner import (
    DEFAULT_TEST_PATH_GLOBS,
    MAX_SOURCE_PREVIEW_BYTES,
    read_source_block_preview,
    walk_workspace_files,
)


# @req REQ-MOD-0002
def test_scanner_extracts_python_and_ts_links_across_decorators_and_multi_tags(
    tmp_path: Path,
) -> None:
    """Verify @func/@req extraction across decorators, Vitest it(), and multiple tags."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    (tmp_path / "src" / "service.py").write_text(
        """
# @func FUNC-API-0001
# @func FUNC-API-0002
@staticmethod
def create_task(title: str) -> str:
    return title.strip()
""".lstrip(),
        encoding="utf-8",
    )

    (tmp_path / "src" / "ui.ts").write_text(
        """
// @func FUNC-UI-0001
export const renderBadge = (status: string) => {
  return status.toUpperCase()
}
""".lstrip(),
        encoding="utf-8",
    )

    (tmp_path / "tests" / "test_service.py").write_text(
        """
# @req REQ-API-0001
# @req REQ-API-0002
@pytest.mark.parametrize(
    "value",
    ["a", "b"],
)
def test_create_task(value: str) -> None:
    assert value
""".lstrip(),
        encoding="utf-8",
    )

    (tmp_path / "tests" / "ui.test.ts").write_text(
        """
describe('UI', () => {
  // @req REQ-UI-0001
  it('renders status badge', () => {
    expect(true).toBe(true)
  })
})
""".lstrip(),
        encoding="utf-8",
    )

    scanner = CommentCodeScanner()
    result = scanner.scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[".git", ".venv"],
        valid_func_ids={"FUNC-API-0001", "FUNC-API-0002", "FUNC-UI-0001"},
        valid_req_ids={"REQ-API-0001", "REQ-API-0002", "REQ-UI-0001"},
    )

    assert len(result.impl_links) == 3
    assert {link["func_id"] for link in result.impl_links} == {
        "FUNC-API-0001",
        "FUNC-API-0002",
        "FUNC-UI-0001",
    }
    py_impl = next(link for link in result.impl_links if link["func_id"] == "FUNC-API-0001")
    assert py_impl["symbol"] == "create_task"
    assert py_impl["line"] == 4
    assert "def create_task" in py_impl["snippet"]

    ts_impl = next(link for link in result.impl_links if link["func_id"] == "FUNC-UI-0001")
    assert ts_impl["symbol"] == "renderBadge"
    assert "export const renderBadge" in ts_impl["snippet"]

    assert len(result.scanned_tests) == 2
    py_test = next(t for t in result.scanned_tests if t.file == "tests/test_service.py")
    assert py_test.symbol == "test_create_task"
    assert py_test.req_ids == ["REQ-API-0001", "REQ-API-0002"]

    ts_test = next(t for t in result.scanned_tests if t.file == "tests/ui.test.ts")
    assert ts_test.symbol == "renders status badge"
    assert ts_test.req_ids == ["REQ-UI-0001"]
    assert result.orphan_code_links == []
    assert result.diagnostics == []


# @req REQ-PERF-0001
def test_scanner_truncates_snippets_over_40_lines(tmp_path: Path) -> None:
    """Ensure blocks exceeding 40 lines set snippet_truncated=True."""
    (tmp_path / "src").mkdir()
    body_lines = "\n".join(f"    step_{i} = {i}" for i in range(45))
    (tmp_path / "src" / "long_fn.py").write_text(
        f"# @func FUNC-APP-0001\ndef long_workflow() -> None:\n{body_lines}\n",
        encoding="utf-8",
    )

    result = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids=set(),
    )

    assert len(result.impl_links) == 1
    link = result.impl_links[0]
    assert link["snippet_truncated"] is True
    assert len(link["snippet"].splitlines()) == 40


def test_scanner_detects_orphans_misplaced_tags_and_skips_excluded_or_binary_files(
    tmp_path: Path,
) -> None:
    """Verify orphan detection, MISPLACED_TAG_ROLE warnings, and exclusion rules."""
    (tmp_path / "src" / "ignored_dir").mkdir(parents=True)
    (tmp_path / "tests").mkdir()

    # Unknown @func -> orphan; misplaced @req in impl -> MISPLACED_TAG_ROLE warning.
    (tmp_path / "src" / "app.py").write_text(
        """
# @func FUNC-UNK-9999
def unknown_impl() -> None:
    pass

# @req REQ-APP-0001
def misplaced_req_in_src() -> None:
    pass
""".lstrip(),
        encoding="utf-8",
    )
    # Binary/non-UTF8 file in src/ must be skipped cleanly.
    (tmp_path / "src" / "blob.bin").write_bytes(b"\xff\xfe\x00\x00@func FUNC-APP-0001")
    # Excluded directory must not be scanned.
    (tmp_path / "src" / "ignored_dir" / "skip.py").write_text(
        "# @func FUNC-UNK-0001\ndef skip_me(): pass\n",
        encoding="utf-8",
    )

    # Unknown @req in tests -> orphan; misplaced @func in test -> warning.
    (tmp_path / "tests" / "test_app.py").write_text(
        """
# @req REQ-UNK-9999
def test_orphan() -> None:
    assert True

# @func FUNC-APP-0001
def test_misplaced_func() -> None:
    assert True
""".lstrip(),
        encoding="utf-8",
    )

    result = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=["src/ignored_dir"],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids={"REQ-APP-0001"},
    )

    assert result.impl_links == []
    assert result.scanned_tests == []
    assert {(o["tag_kind"], o["tag_id"], o["role"]) for o in result.orphan_code_links} == {
        ("func", "FUNC-UNK-9999", "impl"),
        ("req", "REQ-UNK-9999", "test"),
    }
    assert len(result.diagnostics) == 2
    assert all(d["code"] == "MISPLACED_TAG_ROLE" for d in result.diagnostics)
    assert all(d["severity"] == "warning" for d in result.diagnostics)


# @req REQ-MOD-0002
def test_scanner_ignores_tags_inside_python_multiline_strings(tmp_path: Path) -> None:
    """Embedded @func/@req strings inside Python docstrings or literals must be ignored."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    (tmp_path / "src" / "generator.py").write_text(
        '''
# @func FUNC-APP-0001
def build_sample_fixture() -> str:
    """Example containing docstring fake tag:
    # @func FUNC-FAKE-0001
    # @req REQ-FAKE-0001
    """
    return """
# @func FUNC-FAKE-0002
# @req REQ-FAKE-0002
def synthetic_fn():
    pass
"""
'''.lstrip(),
        encoding="utf-8",
    )

    (tmp_path / "tests" / "test_generator.py").write_text(
        '''
# @req REQ-APP-0001
def test_real_generator() -> None:
    sample = """
# @req REQ-FAKE-0003
def fake_test():
    pass
"""
    assert sample
'''.lstrip(),
        encoding="utf-8",
    )

    result = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids={"REQ-APP-0001"},
    )

    assert [link["func_id"] for link in result.impl_links] == ["FUNC-APP-0001"]
    assert [tc.symbol for tc in result.scanned_tests] == ["test_real_generator"]
    assert result.orphan_code_links == []
    assert result.diagnostics == []


# @req REQ-MOD-0002
def test_scanner_keeps_python_test_prefix_module_in_src_as_impl(tmp_path: Path) -> None:
    """test_paths globs classify colocated tests; without them src/ stays impl."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "test").mkdir()

    (tmp_path / "src" / "test_runner.py").write_text(
        "# @func FUNC-APP-0001\ndef match_tests() -> None:\n    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "widget.test.tsx").write_text(
        "// @req REQ-APP-0001\nit('renders widget', () => {\n  expect(true).toBe(true)\n})\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "test" / "setup.ts").write_text(
        "export const setup = true\n",
        encoding="utf-8",
    )

    result = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=list(DEFAULT_TEST_PATH_GLOBS),
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids={"REQ-APP-0001"},
    )

    assert len(result.impl_links) == 1
    assert result.impl_links[0]["file"] == "src/test_runner.py"
    assert result.impl_links[0]["func_id"] == "FUNC-APP-0001"

    assert len(result.scanned_tests) == 1
    assert result.scanned_tests[0].file == "src/widget.test.tsx"
    assert result.scanned_tests[0].req_ids == ["REQ-APP-0001"]
    assert result.orphan_code_links == []
    assert result.diagnostics == []

    # Without test_paths configured, no implicit filename/directory test rule applies.
    no_test_paths = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=[],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids={"REQ-APP-0001"},
    )
    roles_by_path = {item["path"]: item["role"] for item in no_test_paths.scanned_files}
    assert roles_by_path["src/widget.test.tsx"] == "impl"
    assert roles_by_path["src/test/setup.ts"] == "impl"

    # Confirm test_paths globs classify src/test/setup.ts as role="test".
    glob_roles = {item["path"]: item["role"] for item in result.scanned_files}
    assert glob_roles["src/test/setup.ts"] == "test"


# @req REQ-MOD-0002
def test_walk_workspace_files_prunes_excluded_dirs_and_preview_accepts_globs(
    tmp_path: Path,
) -> None:
    """Verify os.walk pruning skips excluded trees and read_source_block_preview accepts globs."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.ts").write_text("export const x = 1\n", encoding="utf-8")
    (tmp_path / "src" / "app.test.ts").write_text("it('ok', () => {})\n", encoding="utf-8")
    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "index.js").write_text(
        "module.exports = {}\n", encoding="utf-8"
    )
    (tmp_path / ".venv" / "lib").mkdir(parents=True)
    (tmp_path / ".venv" / "lib" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".spurolabe").mkdir()
    (tmp_path / ".spurolabe" / "secret.test.ts").write_text(
        "it('no', () => {})\n", encoding="utf-8"
    )

    walked = walk_workspace_files(tmp_path, tmp_path, [".venv", "node_modules"])
    walked_rel = {p.relative_to(tmp_path).as_posix() for p in walked}
    assert "src/app.ts" in walked_rel
    assert not any("node_modules" in p or ".venv" in p for p in walked_rel)

    preview, status, err = read_source_block_preview(
        tmp_path,
        "src/app.test.ts",
        1,
        src_paths=[],
        test_paths=["**/*.test.*"],
        exclude=[],
    )
    assert status == 200 and err is None and preview is not None
    assert "it('ok'" in preview.content

    blocked, blocked_status, _ = read_source_block_preview(
        tmp_path,
        ".spurolabe/secret.test.ts",
        1,
        src_paths=[],
        test_paths=["**/*.test.*"],
        exclude=[],
    )
    assert blocked is None and blocked_status == 403


# @req REQ-MOD-0002
def test_scanner_extracts_multiline_python_signatures_and_inline_suite(tmp_path: Path) -> None:
    """Multi-line Python headers must include the body; single-line defs stop at their line."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "multiline.py").write_text(
        '''
# @func FUNC-PY-0001
def serve_item(
    host: str = "127.0.0.1:8080",  # comment with ):
    flag: bool = True,
) -> tuple[
    int,
    str,
]:
    """Return a formatted item."""
    return (1, host)

# @func FUNC-PY-0002
def quick_one_liner() -> int: return 1

def next_function() -> int:
    return 2
'''.lstrip(),
        encoding="utf-8",
    )

    result = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=[],
        exclude=[],
        valid_func_ids={"FUNC-PY-0001", "FUNC-PY-0002"},
        valid_req_ids=set(),
    )

    by_id = {link["func_id"]: link for link in result.impl_links}
    assert '"""Return a formatted item."""' in by_id["FUNC-PY-0001"]["snippet"]
    assert "return (1, host)" in by_id["FUNC-PY-0001"]["snippet"]
    assert by_id["FUNC-PY-0001"]["snippet_truncated"] is False

    assert by_id["FUNC-PY-0002"]["snippet"] == "def quick_one_liner() -> int: return 1"
    assert "next_function" not in by_id["FUNC-PY-0002"]["snippet"]

    # Real-repo regression check against Spurolabe's own multi-line API functions.
    repo_root = Path(__file__).resolve().parent.parent
    repo_scan = CommentCodeScanner().scan(
        repo_root,
        src_paths=["src/spurolabe/server.py", "src/spurolabe/dashboard/api.py"],
        test_paths=[],
        exclude=[],
        valid_func_ids={"FUNC-API-0001"},
        valid_req_ids=set(),
    )
    by_sym = {link["symbol"]: link for link in repo_scan.impl_links}
    assert "uvicorn.run(" in by_sym["serve_dashboard"]["snippet"]
    assert "FastAPI(" in by_sym["create_app"]["snippet"]
    assert by_sym["create_app"]["snippet_truncated"] is True
    assert len(by_sym["create_app"]["snippet"].splitlines()) == 40


# @req REQ-MOD-0002
def test_scanner_extracts_multiline_ts_and_rust_signatures(tmp_path: Path) -> None:
    """Multi-line TS/TSX and Rust signatures include bodies and ignore braces in literals."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()

    (tmp_path / "src" / "component.tsx").write_text(
        """
// @func FUNC-UI-0001
export function MyCard({
  title,
  subtitle,
  count,
  active,
}: MyProps) {
  return <div>{title}</div>
}

// @func FUNC-UI-0002
export function build(
  a: string,
  b: number,
): {
  ok: boolean
} {
  return { ok: true }
}

// @func FUNC-UI-0003
export const render = (
  { a, b }: Props,
  flag: boolean,
): string => {
  const s = "}"
  const msg = `${flag ? a : b}}`
  return s + msg
}
""".lstrip(),
        encoding="utf-8",
    )

    (tmp_path / "tests" / "async.test.ts").write_text(
        """
// @req REQ-UI-0001
it(
  'handles async',
  async () => {
    expect(1).toBe(1)
  },
)
""".lstrip(),
        encoding="utf-8",
    )

    (tmp_path / "src" / "engine.rs").write_text(
        """
// @func FUNC-RS-0001
pub async fn process<'a, T>(
    req: &'a str,
    a: u32,
    b: u32,
    c: u32,
) -> Result<(), String>
where
    T: Send + Sync,
{
    let brace = "}";
    let _ = (req, a, b, c, brace);
    Ok(())
}

// @func FUNC-RS-0002
pub struct Engine<T>
where
    T: Clone,
{
    pub item: T,
}
""".lstrip(),
        encoding="utf-8",
    )

    result = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={
            "FUNC-UI-0001",
            "FUNC-UI-0002",
            "FUNC-UI-0003",
            "FUNC-RS-0001",
            "FUNC-RS-0002",
        },
        valid_req_ids={"REQ-UI-0001"},
    )

    by_id = {link["func_id"]: link for link in result.impl_links}
    assert "return <div>{title}</div>" in by_id["FUNC-UI-0001"]["snippet"]
    assert "return { ok: true }" in by_id["FUNC-UI-0002"]["snippet"]
    assert "return s + msg" in by_id["FUNC-UI-0003"]["snippet"]
    assert "Ok(())" in by_id["FUNC-RS-0001"]["snippet"]
    assert "pub item: T," in by_id["FUNC-RS-0002"]["snippet"]

    assert len(result.scanned_tests) == 1
    assert "expect(1).toBe(1)" in result.scanned_tests[0].snippet
    assert result.scanned_tests[0].snippet.rstrip().endswith(")")


# @req REQ-PERF-0001
def test_scanner_respects_custom_max_snippet_lines(tmp_path: Path) -> None:
    """Verify configurable max_snippet_lines expands or tightens extraction limits."""
    (tmp_path / "src").mkdir()
    body_lines = "\n".join(f"    line_{i} = {i}" for i in range(46))
    (tmp_path / "src" / "custom_len.py").write_text(
        f"# @func FUNC-APP-0001\ndef big_fn() -> None:\n{body_lines}\n",
        encoding="utf-8",
    )

    expanded = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids=set(),
        max_snippet_lines=60,
    )
    assert expanded.impl_links[0]["snippet_truncated"] is False
    assert len(expanded.impl_links[0]["snippet"].splitlines()) == 47

    compact = CommentCodeScanner().scan(
        tmp_path,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=[],
        valid_func_ids={"FUNC-APP-0001"},
        valid_req_ids=set(),
        max_snippet_lines=10,
    )
    assert compact.impl_links[0]["snippet_truncated"] is True
    assert len(compact.impl_links[0]["snippet"].splitlines()) == 10


# @req REQ-MOD-0002
# @req REQ-PERF-0001
def test_read_source_block_preview_security_and_byte_limit(tmp_path: Path) -> None:
    """Verify safe full-block extraction, traversal/symlink blocking, and 200 KB cap."""
    src_dir = tmp_path / "src"
    excl_dir = src_dir / "ignored"
    src_dir.mkdir()
    excl_dir.mkdir()
    (tmp_path / ".spurolabe").mkdir()
    (tmp_path / ".spurolabe" / "config.toml").write_text("strict = false\n", encoding="utf-8")
    (tmp_path / "secret.py").write_text("SECRET = 1\n", encoding="utf-8")
    (excl_dir / "skip.py").write_text("def skip():\n    pass\n", encoding="utf-8")
    (src_dir / "escape.py").symlink_to(tmp_path / "secret.py")

    body_lines = "\n".join(f"    val_{i} = {i}" for i in range(50))
    (src_dir / "long_mod.py").write_text(
        f"def full_workflow() -> None:\n{body_lines}\n",
        encoding="utf-8",
    )

    huge_line = "    x = '" + ("a" * 120) + "'"
    huge_body = "\n".join(huge_line for _ in range(2000))
    (src_dir / "huge_mod.py").write_text(
        f"def huge_fn() -> None:\n{huge_body}\n",
        encoding="utf-8",
    )

    preview, status, err = read_source_block_preview(
        tmp_path,
        "src/long_mod.py",
        1,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=["ignored"],
    )
    assert status == 200 and err is None and preview is not None
    assert preview.total_lines == 51
    assert preview.end_line == 51
    assert preview.truncated is False
    assert "val_49 = 49" in preview.content

    for bad_path in (
        "../outside.py",
        "src/escape.py",
        ".spurolabe/config.toml",
        "src/ignored/skip.py",
    ):
        bad_preview, bad_status, _ = read_source_block_preview(
            tmp_path,
            bad_path,
            1,
            src_paths=["src"],
            test_paths=["tests"],
            exclude=["ignored"],
        )
        assert bad_preview is None and bad_status == 403, bad_path

    huge_preview, huge_status, huge_err = read_source_block_preview(
        tmp_path,
        "src/huge_mod.py",
        1,
        src_paths=["src"],
        test_paths=["tests"],
        exclude=["ignored"],
    )
    assert huge_status == 200 and huge_err is None and huge_preview is not None
    assert huge_preview.truncated is True
    assert len(huge_preview.content.encode("utf-8")) <= MAX_SOURCE_PREVIEW_BYTES
