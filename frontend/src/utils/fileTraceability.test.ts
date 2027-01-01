import { describe, expect, it } from 'vitest'
import type { CommonIR } from '../types/ir'
import {
  buildWorkspaceFileIndex,
  clampFilesSidebarWidth,
  computeTraceLookup,
  DEFAULT_FILES_SIDEBAR_WIDTH,
  FILES_SIDEBAR_WIDTH_STORAGE_KEY,
  loadFilesSidebarWidth,
  MIN_FILES_SIDEBAR_WIDTH,
  saveFilesSidebarWidth,
} from './fileTraceability'

function makeBaseIR(): CommonIR {
  return {
    schema_version: '0.2.0',
    generated_at: '2026-12-29T00:00:00+09:00',
    workspace_root: '/repo',
    toolchain: {
      opensysml_version: '0.14.0',
      model_files: ['.spurolabe/model/system.sysml'],
      adapter_version: '0.2.0',
    },
    provenance: {
      git_commit: 'abc1234',
      git_dirty: false,
      git_base_ref: null,
      git_changed_files: [],
      test_report_path: null,
      test_report_timestamp: null,
    },
    summary: {
      model_valid: true,
      overall_status: 'pass',
      counts: {
        all_requirements_total: 2,
        leaf_requirements_total: 1,
        pass: 1,
        warn: 0,
        fail: 0,
        unlinked: 0,
        functions_total: 1,
        use_cases_total: 0,
        test_cases_total: 1,
        orphan_code_links: 0,
        structural_errors: 0,
      },
      ci_gate: { passed: true, exit_code: 0, allow_unlinked: true, blocking_reasons: [] },
    },
    diagnostics: [],
    requirements: [
      {
        req_id: 'REQ-SYS-0001',
        parent_req_id: null,
        children_req_ids: ['REQ-APP-0001'],
        is_leaf: false,
        qname: 'Demo::rootReq',
        def_qname: null,
        title: 'Root Req',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 10,
          column: null,
          end_line: null,
          end_column: null,
        },
        satisfied_by: [],
        allocated_functions: [],
        model_verifications: [],
        model_check_status: 'not_applicable',
        impl_links: [],
        test_case_ids: [],
        warning_reasons: [],
        overall_status: 'pass',
      },
      {
        req_id: 'REQ-APP-0001',
        parent_req_id: 'REQ-SYS-0001',
        children_req_ids: [],
        is_leaf: true,
        qname: 'Demo::rootReq::createItem',
        def_qname: null,
        title: 'Create Item',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 15,
          column: null,
          end_line: null,
          end_column: null,
        },
        satisfied_by: [],
        allocated_functions: ['FUNC-APP-0001'],
        model_verifications: [],
        model_check_status: 'not_applicable',
        impl_links: [
          {
            func_id: 'FUNC-APP-0001',
            file: 'src/app/service.py',
            line: 12,
            symbol: 'create_item',
            snippet: 'def create_item(): pass',
            snippet_truncated: false,
          },
        ],
        test_case_ids: ['tests/test_service.py::test_create_item'],
        warning_reasons: [],
        overall_status: 'pass',
      },
    ],
    functions: [
      {
        func_id: 'FUNC-APP-0001',
        qname: 'Demo::app::createItem',
        title: 'Create Item Func',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'comp-app',
        allocated_req_ids: ['REQ-APP-0001'],
        impl_links: [
          {
            func_id: 'FUNC-APP-0001',
            file: 'src/app/service.py',
            line: 12,
            symbol: 'create_item',
            snippet: 'def create_item(): pass',
            snippet_truncated: false,
          },
        ],
        overall_status: 'pass',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 5,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
    ],
    actors: [],
    use_cases: [],
    test_cases: [
      {
        test_id: 'tests/test_service.py::test_create_item',
        req_ids: ['REQ-APP-0001'],
        file: 'tests/test_service.py',
        line: 4,
        symbol: 'test_create_item',
        snippet: 'def test_create_item(): assert True',
        snippet_truncated: false,
        execution_status: 'executed',
        results: [{ name: 'test_create_item', status: 'pass', duration_ms: 5, message: null }],
      },
    ],
    architecture: {
      nodes: [
        {
          id: 'comp-app',
          qname: 'Demo::app',
          name: 'AppComponent',
          description: null,
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'part',
          def_qname: null,
          func_id: null,
          owned_func_ids: ['FUNC-APP-0001'],
          parent_id: null,
          children_ids: [],
          ports: [],
          allocated_req_ids: [],
          status: 'pass',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 3,
            column: null,
            end_line: null,
            end_column: null,
          },
        },
      ],
      connections: [],
      mermaid: null,
    },
    behaviors: [],
    activities: [],
    decisions: [
      {
        adr_id: 'ADR-0001',
        title: 'Use service layer',
        status: 'accepted',
        date: '2026-12-01',
        superseded_by: null,
        linked_req_ids: ['REQ-APP-0001'],
        linked_func_ids: ['FUNC-APP-0001'],
        linked_uc_ids: [],
        context: null,
        decision: null,
        consequences: null,
        file: '.spurolabe/docs/decisions/0001-service.md',
        line: 1,
      },
    ],
    orphan_code_links: [],
    diff: null,
    code_attribution: {
      policy: { mode: 'reachability', scope: 'all', enforcement: 'warn' },
      metrics: {
        total_files: 3,
        modeled_files: 2,
        unmodeled_files: 1,
        ignored_files: 1,
        total_executable_symbols: 3,
        direct_symbols: 1,
        lexical_symbols: 0,
        transitive_symbols: 1,
        ignored_symbols: 0,
        unmodeled_symbols: 1,
        unmodeled_entrypoints: 0,
        attribution_ratio: 0.67,
      },
      findings: [],
      ignored: [],
      file_func_map: {
        'src/app/service.py': ['FUNC-APP-0001'],
        'src/app/helper.py': ['FUNC-APP-0001'],
      },
      dynamic_coverage: { enabled: false, report_paths: [], summary: null },
    },
    workspace_files: [
      { path: 'src/app/__init__.py', role: 'impl', ignore_reason: 'config' },
      { path: 'src/app/types.py', role: 'impl', ignore_reason: 'no_executable_symbols' },
      { path: 'src/app/styles.css', role: 'asset', ignore_reason: null },
      { path: 'src/app/service.py', role: 'impl', ignore_reason: null },
      { path: 'src/app/helper.py', role: 'impl', ignore_reason: null },
      { path: 'src/app/unlinked.py', role: 'impl', ignore_reason: null },
      { path: 'tests/test_service.py', role: 'test', ignore_reason: null },
      { path: 'tests/test_orphan.py', role: 'test', ignore_reason: null },
      { path: 'tests/conftest.py', role: 'test', ignore_reason: 'config' },
    ],
  }
}

describe('fileTraceability', () => {
  // @req REQ-UI-0003
  it('classifies direct, transitive, unlinked, and ignored files and computes directory stats', () => {
    const ir = makeBaseIR()
    const index = buildWorkspaceFileIndex(ir)

    expect(index.byPath.get('src/app/service.py')?.traceStatus).toBe('direct')
    expect(index.byPath.get('src/app/helper.py')?.traceStatus).toBe('transitive')
    expect(index.byPath.get('src/app/helper.py')?.transitiveFuncIds).toEqual(['FUNC-APP-0001'])
    expect(index.byPath.get('src/app/unlinked.py')?.traceStatus).toBe('unlinked')
    expect(index.byPath.get('src/app/__init__.py')?.traceStatus).toBe('ignored')
    expect(index.byPath.get('src/app/__init__.py')?.ignoreReason).toBe('config')
    expect(index.byPath.get('src/app/types.py')?.traceStatus).toBe('ignored')
    expect(index.byPath.get('src/app/types.py')?.ignoreReason).toBe('no_executable_symbols')
    expect(index.byPath.get('src/app/styles.css')?.traceStatus).toBe('asset')
    expect(index.byPath.get('tests/test_service.py')?.traceStatus).toBe('direct')
    expect(index.byPath.get('tests/test_orphan.py')?.traceStatus).toBe('unlinked')
    expect(index.byPath.get('tests/conftest.py')?.traceStatus).toBe('ignored')
    expect(index.byPath.has('.spurolabe/model/system.sysml')).toBe(false)
    expect(index.byPath.has('.spurolabe/docs/decisions/0001-service.md')).toBe(false)

    expect(index.dirStats.get('src/app')).toEqual({
      total: 6,
      direct: 1,
      transitive: 1,
      partial: 0,
      unlinked: 1,
      ignored: 2,
      asset: 1,
    })
  })

  // @req REQ-UI-0003
  it('classifies partial impl files for U1-U3 findings, ignores U4-only, and handles all-symbol-ignored fallback', () => {
    const ir = makeBaseIR()
    ir.code_attribution!.findings = [
      {
        finding_id: 'src/app/service.py::stray_fn',
        code: 'U3_UNMODELED_FUNCTION',
        kind: 'function',
        file: 'src/app/service.py',
        line: 30,
        end_line: 35,
        symbol: 'stray_fn',
        visibility: 'public',
        language: 'python',
        is_changed_in_git: false,
        dynamic_coverage: null,
      },
      {
        finding_id: 'src/app/helper.py::helper_fn::uncovered',
        code: 'U4_UNCOVERED_BEHAVIOR',
        kind: 'uncovered_behavior',
        file: 'src/app/helper.py',
        line: 5,
        end_line: 10,
        symbol: 'helper_fn',
        visibility: 'public',
        language: 'python',
        is_changed_in_git: false,
        dynamic_coverage: {
          status: 'uncovered',
          hit_lines: 0,
          total_lines: 4,
          reaching_func_ids: ['FUNC-APP-0001'],
          linked_req_ids: ['REQ-APP-0001'],
        },
      },
    ]
    ir.code_attribution!.ignored = [
      {
        file: 'src/app/sym_ignored.py',
        line: 1,
        symbol: 'helper_ignored',
        scope: 'symbol',
        reason: 'Debug only',
      },
    ]
    const index = buildWorkspaceFileIndex(ir)
    expect(index.byPath.get('src/app/service.py')?.traceStatus).toBe('partial')
    expect(index.byPath.get('src/app/helper.py')?.traceStatus).toBe('transitive')
    expect(index.byPath.get('src/app/sym_ignored.py')?.traceStatus).toBe('ignored')
    expect(index.byPath.get('src/app/sym_ignored.py')?.ignoreReason).toBe('inline')

    const dirLookup = computeTraceLookup(ir, index, { kind: 'dir', path: 'src/app' })
    expect(dirLookup.dirStats?.partial).toBe(1)
    expect(dirLookup.partialFiles.map((f) => f.path)).toEqual(['src/app/service.py'])
  })

  // @req REQ-UI-0003
  it('reverse-looks up impl files, test files, and directories with deduplicated flat summaries', () => {
    const ir = makeBaseIR()
    const index = buildWorkspaceFileIndex(ir)

    const implLookup = computeTraceLookup(ir, index, {
      kind: 'file',
      path: 'src/app/service.py',
    })
    expect(implLookup.branches).toHaveLength(1)
    expect(implLookup.branches[0].component.name).toBe('AppComponent')
    expect(implLookup.flat.functions.map((f) => f.func.func_id)).toEqual(['FUNC-APP-0001'])
    expect(implLookup.flat.requirements.map((r) => r.requirement.req_id)).toEqual(['REQ-APP-0001'])
    expect(implLookup.flat.testCases.map((tc) => tc.test_id)).toEqual([
      'tests/test_service.py::test_create_item',
    ])
    expect(implLookup.flat.decisions.map((d) => d.adr_id)).toEqual(['ADR-0001'])

    const testLookup = computeTraceLookup(ir, index, {
      kind: 'file',
      path: 'tests/test_service.py',
    })
    expect(testLookup.testReverseBranches).toHaveLength(1)
    expect(testLookup.testReverseBranches[0].requirements[0].functions[0].implFiles).toEqual([
      { file: 'src/app/service.py', line: 12, symbol: 'create_item' },
    ])

    const dirLookup = computeTraceLookup(ir, index, { kind: 'dir', path: 'src/app' })
    expect(dirLookup.dirStats?.total).toBe(6)
    expect(dirLookup.unlinkedFiles.map((f) => f.path)).toEqual(['src/app/unlinked.py'])
    // Flat functions are deduplicated even though both service.py and helper.py map to FUNC-APP-0001.
    expect(dirLookup.flat.functions).toHaveLength(1)
    expect(dirLookup.flat.functions[0].attribution).toBe('direct')
  })

  // @req REQ-UI-0003
  it('falls back cleanly when workspace_files is omitted in legacy IR', () => {
    const ir = makeBaseIR()
    delete ir.workspace_files
    const index = buildWorkspaceFileIndex(ir)

    expect(index.byPath.has('src/app/service.py')).toBe(true)
    expect(index.byPath.has('src/app/helper.py')).toBe(true)
    expect(index.byPath.has('tests/test_service.py')).toBe(true)
    expect(index.byPath.has('.spurolabe/model/system.sysml')).toBe(false)
    expect(index.byPath.has('.spurolabe/docs/decisions/0001-service.md')).toBe(false)
    expect(index.byPath.has('src/app/unlinked.py')).toBe(false)
  })

  // @req REQ-UI-0003
  it('clamps and persists Files sidebar width safely in localStorage', () => {
    window.localStorage.removeItem(FILES_SIDEBAR_WIDTH_STORAGE_KEY)
    expect(loadFilesSidebarWidth(1200)).toBe(DEFAULT_FILES_SIDEBAR_WIDTH)
    expect(clampFilesSidebarWidth(100, 1200)).toBe(MIN_FILES_SIDEBAR_WIDTH)
    expect(clampFilesSidebarWidth(999, 1200)).toBe(720)
    expect(clampFilesSidebarWidth(999, 800)).toBe(520)

    saveFilesSidebarWidth(480)
    expect(window.localStorage.getItem(FILES_SIDEBAR_WIDTH_STORAGE_KEY)).toBe('480')
    expect(loadFilesSidebarWidth(1200)).toBe(480)
    expect(loadFilesSidebarWidth(600)).toBe(390)
  })
})
