import { describe, expect, it } from 'vitest'
import type { CommonIR, IRRequirement } from '../types/ir'
import {
  buildComponentHealthCards,
  buildNextActions,
  computeDevelopmentHealth,
  formatFlooredPercent,
} from './summaryMetrics'

function makeRequirement(overrides: Partial<IRRequirement>): IRRequirement {
  return {
    req_id: 'REQ-BASE-0001',
    parent_req_id: null,
    children_req_ids: [],
    is_leaf: true,
    qname: 'Sys::Req',
    def_qname: null,
    title: 'Base requirement',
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
    ...overrides,
  }
}

function makeBaseIR(): CommonIR {
  return {
    schema_version: '0.2.0',
    generated_at: '2026-12-11T03:00:00+09:00',
    workspace_root: '/tmp/summary-app',
    toolchain: {
      opensysml_version: '0.13.0',
      model_files: ['.spurolabe/model/system.sysml'],
      adapter_version: '0.2.0',
    },
    provenance: {
      git_commit: '1234567abcdef',
      git_dirty: false,
      git_base_ref: null,
      git_changed_files: [],
      test_report_path: '.spurolabe/reports/pytest.xml',
      test_report_timestamp: '2026-12-11T02:59:00+09:00',
    },
    summary: {
      model_valid: true,
      overall_status: 'fail',
      counts: {
        all_requirements_total: 4,
        leaf_requirements_total: 4,
        pass: 1,
        warn: 1,
        fail: 1,
        unlinked: 1,
        functions_total: 2,
        use_cases_total: 0,
        test_cases_total: 2,
        orphan_code_links: 1,
        structural_errors: 1,
      },
      ci_gate: { passed: false, exit_code: 1, allow_unlinked: false, blocking_reasons: ['fail'] },
    },
    diagnostics: [
      {
        severity: 'error',
        source: 'opensysml',
        code: 'PARSE_ERR',
        message: 'Syntax error',
        location: null,
      },
      {
        severity: 'warning',
        source: 'code_scanner',
        code: 'WARN_CODE',
        message: 'Warn msg',
        location: null,
      },
    ],
    requirements: [
      makeRequirement({
        req_id: 'REQ-PASS-0001',
        title: 'Passing Req',
        overall_status: 'pass',
        allocated_functions: ['FUNC-1'],
        impl_links: [
          {
            func_id: 'FUNC-1',
            file: 'a.py',
            line: 1,
            symbol: 'fn1',
            snippet: 'pass',
            snippet_truncated: false,
          },
        ],
        test_case_ids: ['tc1'],
      }),
      makeRequirement({
        req_id: 'REQ-WARN-0001',
        title: 'Warning Req',
        overall_status: 'warn',
        allocated_functions: ['FUNC-2'],
        warning_reasons: ['W1_NO_IMPL_LINK'],
        test_case_ids: ['tc1'],
      }),
      makeRequirement({
        req_id: 'REQ-FAIL-0001',
        title: 'Failing Req',
        overall_status: 'fail',
        model_check_status: 'fails',
        test_case_ids: ['tc2'],
      }),
      makeRequirement({
        req_id: 'REQ-UNLINKED-0001',
        title: 'Unlinked Req',
        overall_status: 'unlinked',
      }),
    ],
    functions: [
      {
        func_id: 'FUNC-1',
        qname: 'Sys::Api::fn1',
        title: 'fn1',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'comp_api',
        allocated_req_ids: ['REQ-PASS-0001', 'REQ-FAIL-0001'],
        impl_links: [],
        overall_status: 'fail',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 20,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
      {
        func_id: 'FUNC-2',
        qname: 'Sys::Ui::fn2',
        title: 'fn2',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'comp_ui',
        allocated_req_ids: ['REQ-WARN-0001'],
        impl_links: [],
        overall_status: 'warn',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 30,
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
        test_id: 'tc1',
        req_ids: ['REQ-PASS-0001', 'REQ-WARN-0001'],
        file: 'tests/test_a.py',
        line: 10,
        symbol: 'test_ok',
        snippet: 'assert True',
        snippet_truncated: false,
        execution_status: 'executed',
        results: [{ name: 'test_ok', status: 'pass', duration_ms: 5, message: null }],
      },
      {
        test_id: 'tc2',
        req_ids: ['REQ-FAIL-0001'],
        file: 'tests/test_b.py',
        line: 20,
        symbol: 'test_pending',
        snippet: 'assert False',
        snippet_truncated: false,
        execution_status: 'not_executed',
        results: [],
      },
    ],
    architecture: {
      nodes: [
        {
          id: 'comp_api',
          qname: 'Sys::api',
          name: 'Backend API',
          description: 'Handles requests',
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'part',
          def_qname: null,
          func_id: null,
          owned_func_ids: ['FUNC-1'],
          parent_id: null,
          children_ids: [],
          ports: [
            {
              id: 'p1',
              qname: 'p1',
              name: 'http',
              direction: 'in',
              type_qname: null,
              location: null,
            },
          ],
          allocated_req_ids: [],
          status: 'fail',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 15,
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
    decisions: [],
    orphan_code_links: [
      {
        tag_kind: 'func',
        tag_id: 'FUNC-GONE',
        role: 'impl',
        file: 'src/x.py',
        line: 3,
        symbol: 'x',
      },
    ],
    diff: null,
  }
}

describe('summaryMetrics helpers', () => {
  // @req REQ-UI-0001
  it('computes verification, implementation, and test execution percentages accurately', () => {
    const metrics = computeDevelopmentHealth(makeBaseIR())
    expect(metrics.verifiedPct).toBe(25)
    expect(metrics.implementedCount).toBe(1)
    expect(metrics.implementedPct).toBe(25)
    expect(metrics.modelAllocatedCount).toBe(2)
    expect(metrics.modelAllocatedPct).toBe(50)
    expect(metrics.executedTestCases).toBe(1)
    expect(metrics.testCasesTotal).toBe(2)
    expect(metrics.testExecPct).toBe(50)
    expect(metrics.executionsPass).toBe(1)
    expect(metrics.errorDiagnosticsCount).toBe(1)
    expect(metrics.warningDiagnosticsCount).toBe(1)
    expect(metrics.orphanLinksCount).toBe(1)
  })

  // @req REQ-UI-0001
  it('orders Next Actions deterministically by P0 -> P1 -> P2 and returns empty when clean', () => {
    const actions = buildNextActions(makeBaseIR())
    expect(actions.map((a) => [a.priority, a.kind])).toEqual([
      ['P0', 'model_error'],
      ['P0', 'req_fail'],
      ['P1', 'req_unlinked'],
      ['P1', 'req_warn'],
      ['P2', 'orphan_links'],
      ['P2', 'model_warning'],
    ])

    const cleanIR = makeBaseIR()
    cleanIR.diagnostics = []
    cleanIR.orphan_code_links = []
    cleanIR.requirements = [cleanIR.requirements[0]]
    expect(buildNextActions(cleanIR)).toEqual([])
  })

  // @req REQ-UI-0001
  it('aggregates unique leaf requirement statuses per architecture component', () => {
    const { cards, isFallback } = buildComponentHealthCards(makeBaseIR())
    expect(isFallback).toBe(false)
    expect(cards).toHaveLength(1)
    expect(cards[0].part.name).toBe('Backend API')
    expect(cards[0].featureCount).toBe(1)
    expect(cards[0].portCount).toBe(1)
    expect(cards[0].leafReqTotal).toBe(2)
    expect(cards[0].leafReqPass).toBe(1)
    expect(cards[0].leafReqFail).toBe(1)
    expect(cards[0].verifiedPct).toBe(50)
    expect(cards[0].inferredCount).toBe(0)
  })

  // @req REQ-UI-0001
  // @req REQ-MOD-0005
  it('computes inferred counts without double-counting root part FUNC IDs and emits one P2 review action', () => {
    const ir = makeBaseIR()
    ir.diagnostics = []
    ir.orphan_code_links = []
    ir.requirements[0] = {
      ...ir.requirements[0],
      review_status: 'inferred',
      inferred_source: 'src/a.py',
    }
    ir.functions[0] = {
      ...ir.functions[0],
      review_status: 'inferred',
      inferred_source: 'src/a.py',
    }
    ir.functions.push({
      func_id: 'FUNC-SYS-0001',
      qname: 'Sys::rootApp',
      title: 'rootApp',
      description: 'Root system',
      review_status: 'inferred',
      inferred_source: null,
      kind: 'part',
      owner_component_id: null,
      allocated_req_ids: [],
      impl_links: [],
      overall_status: 'none',
      location: {
        file: '.spurolabe/model/system.sysml',
        line: 5,
        column: null,
        end_line: null,
        end_column: null,
      },
    })
    ir.architecture.nodes[0] = {
      ...ir.architecture.nodes[0],
      func_id: 'FUNC-SYS-0001',
      review_status: 'inferred',
      inferred_source: null,
    }

    const metrics = computeDevelopmentHealth(ir)
    expect(metrics.inferredRequirements).toBe(1)
    expect(metrics.inferredFunctions).toBe(1)
    expect(metrics.inferredComponents).toBe(1)
    expect(metrics.inferredTotal).toBe(3)

    const actions = buildNextActions(ir)
    const inferredActions = actions.filter((a) => a.kind === 'inferred_review')
    expect(inferredActions).toHaveLength(1)
    expect(inferredActions[0].priority).toBe('P2')
    expect(inferredActions[0].count).toBe(3)
    expect(inferredActions[0].inferredBreakdown).toEqual({
      reqs: 1,
      funcs: 1,
      components: 1,
      useCases: 0,
    })

    const { cards } = buildComponentHealthCards(ir)
    expect(cards[0].inferredCount).toBe(3)
  })

  // @req REQ-MOD-0017
  it('computes code attribution KPI metrics, deduplicates U1-U3 from diagnostics while keeping U0, and prioritizes unmodeled actions', () => {
    const ir = makeBaseIR()
    ir.diagnostics = [
      {
        severity: 'warning',
        source: 'code_attribution',
        code: 'U2_UNMODELED_ENTRYPOINT',
        message: 'Unmodeled entrypoint shadow_cmd',
        location: {
          file: 'src/cli.py',
          line: 10,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
      {
        severity: 'warning',
        source: 'code_attribution',
        code: 'U0_IGNORE_MISSING_REASON',
        message: '@spurolabe-ignore requires a non-empty reason',
        location: {
          file: 'src/cli.py',
          line: 20,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
    ]
    ir.orphan_code_links = []
    ir.code_attribution = {
      policy: { mode: 'reachability', scope: 'all', enforcement: 'warn' },
      metrics: {
        total_files: 4,
        modeled_files: 3,
        unmodeled_files: 1,
        ignored_files: 0,
        total_executable_symbols: 20,
        direct_symbols: 4,
        lexical_symbols: 5,
        transitive_symbols: 9,
        ignored_symbols: 1,
        unmodeled_symbols: 1,
        unmodeled_entrypoints: 1,
        attribution_ratio: 0.95,
      },
      findings: [
        {
          finding_id: 'src/cli.py::shadow_cmd',
          code: 'U2_UNMODELED_ENTRYPOINT',
          kind: 'entrypoint',
          file: 'src/cli.py',
          line: 10,
          end_line: 15,
          symbol: 'shadow_cmd',
          visibility: 'public',
          language: 'python',
          is_changed_in_git: true,
          dynamic_coverage: null,
        },
      ],
      ignored: [
        {
          file: 'src/util.py',
          line: 3,
          symbol: 'debug_dump',
          scope: 'symbol',
          reason: 'Debug helper',
        },
      ],
      file_func_map: { 'src/util.py': ['FUNC-1'] },
      dynamic_coverage: { enabled: false, report_paths: [], summary: null },
    }

    const metrics = computeDevelopmentHealth(ir)
    expect(metrics.hasCodeAttribution).toBe(true)
    expect(metrics.attributionPct).toBe(95)
    expect(metrics.attributedSymbolsCount).toBe(18)
    expect(metrics.totalExecutableSymbols).toBe(20)
    expect(metrics.unmodeledFindingsCount).toBe(1)
    expect(metrics.unmodeledEntrypointsCount).toBe(1)
    expect(metrics.ignoredSymbolsCount).toBe(1)
    expect(metrics.ignoredOverridesCount).toBe(1)
    // U2 is deduplicated from generic warningDiagnosticsCount; U0 remains counted.
    expect(metrics.warningDiagnosticsCount).toBe(1)

    const actions = buildNextActions(ir)
    const unmodeledAction = actions.find((a) => a.kind === 'unmodeled_code')
    expect(unmodeledAction).toBeDefined()
    expect(unmodeledAction?.priority).toBe('P1')
    expect(unmodeledAction?.focusAttribution).toBe(true)
    expect(unmodeledAction?.attributionBreakdown).toEqual({
      entrypoints: 1,
      files: 0,
      functions: 0,
    })

    // enforcement='fail' promotes unmodeled_code action to P0.
    ir.code_attribution.policy.enforcement = 'fail'
    const failAction = buildNextActions(ir).find((a) => a.kind === 'unmodeled_code')
    expect(failAction?.priority).toBe('P0')
  })

  // @req REQ-MOD-0017
  it('computes dynamic coverage metrics, deduplicates U4 from diagnostics, and prioritizes uncovered_behavior actions', () => {
    const ir = makeBaseIR()
    ir.diagnostics = [
      {
        severity: 'warning',
        source: 'code_attribution',
        code: 'U4_UNCOVERED_BEHAVIOR',
        message: 'Attributed behavior fn has 0/2 covered lines.',
        location: {
          file: 'src/cli.py',
          line: 10,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
      {
        severity: 'warning',
        source: 'code_attribution',
        code: 'COVERAGE_REPORT_NOT_FOUND',
        message: 'No coverage report files matched.',
        location: null,
      },
    ]
    ir.orphan_code_links = []
    ir.code_attribution = {
      policy: {
        mode: 'reachability',
        scope: 'all',
        enforcement: 'warn',
        coverage_enforcement: 'warn',
      },
      metrics: {
        total_files: 1,
        modeled_files: 1,
        unmodeled_files: 0,
        ignored_files: 0,
        total_executable_symbols: 2,
        direct_symbols: 2,
        lexical_symbols: 0,
        transitive_symbols: 0,
        ignored_symbols: 0,
        unmodeled_symbols: 0,
        unmodeled_entrypoints: 0,
        attribution_ratio: 1.0,
      },
      findings: [
        {
          finding_id: 'src/cli.py::fn::uncovered',
          code: 'U4_UNCOVERED_BEHAVIOR',
          kind: 'uncovered_behavior',
          file: 'src/cli.py',
          line: 10,
          end_line: 14,
          symbol: 'fn',
          visibility: 'public',
          language: 'python',
          is_changed_in_git: false,
          dynamic_coverage: {
            status: 'uncovered',
            hit_lines: 0,
            total_lines: 2,
            reaching_func_ids: ['FUNC-1'],
            linked_req_ids: ['REQ-PASS-0001'],
          },
        },
      ],
      ignored: [],
      file_func_map: { 'src/cli.py': ['FUNC-1'] },
      dynamic_coverage: {
        enabled: true,
        report_paths: ['.spurolabe/reports/coverage/coverage.xml'],
        summary: {
          lines_total: 10,
          lines_covered: 8,
          line_rate: 0.8,
          uncovered_attributed_symbols: 1,
        },
      },
    }

    const metrics = computeDevelopmentHealth(ir)
    expect(metrics.dynamicCoverageEnabled).toBe(true)
    expect(metrics.lineRatePct).toBe(80)
    expect(metrics.linesCovered).toBe(8)
    expect(metrics.linesTotal).toBe(10)
    expect(metrics.uncoveredBehaviorCount).toBe(1)
    expect(metrics.unmodeledFindingsCount).toBe(0)
    // U4 is deduplicated from generic diagnostics; COVERAGE_REPORT_NOT_FOUND remains visible.
    expect(metrics.warningDiagnosticsCount).toBe(1)

    const warnAction = buildNextActions(ir).find((a) => a.kind === 'uncovered_behavior')
    expect(warnAction?.priority).toBe('P2')
    expect(warnAction?.focusAttribution).toBe(true)

    ir.code_attribution.policy.coverage_enforcement = 'fail'
    const failAction = buildNextActions(ir).find((a) => a.kind === 'uncovered_behavior')
    expect(failAction?.priority).toBe('P0')
  })

  // @req REQ-MOD-0017
  it('floors attribution percentages without IEEE 754 drift and caps below 100 when unmodeled remain', () => {
    expect(formatFlooredPercent(0.6666, 1)).toBe(66.6)
    expect(formatFlooredPercent(0.29, 1)).toBe(29)
    expect(formatFlooredPercent(0.58, 1)).toBe(58)
    expect(formatFlooredPercent(0.9999, 1)).toBe(99.9)
    expect(formatFlooredPercent(1.0, 1)).toBe(99.9)
    expect(formatFlooredPercent(1.0, 0)).toBe(100)
  })
})
