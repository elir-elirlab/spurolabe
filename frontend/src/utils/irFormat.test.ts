import { describe, expect, it } from 'vitest'
import en from '../i18n/en.json'
import ja from '../i18n/ja.json'
import type { CommonIR, IRRequirement } from '../types/ir'
import { buildFallbackArchitecture, buildRequirementTree, buildVscodeUri } from './irFormat'

describe('irFormat utilities', () => {
  // @req REQ-UI-0001
  it('normalizes POSIX and Windows paths into valid vscode:// URIs', () => {
    expect(buildVscodeUri('/workspace/app', 'src/api.py', 42)).toBe(
      'vscode://file/workspace/app/src/api.py:42',
    )
    expect(buildVscodeUri('C:\\dev\\app\\', 'src\\api.py', 9)).toBe(
      'vscode://file/C:/dev/app/src/api.py:9',
    )
  })

  // @req REQ-UI-0001
  it('orders parent and child requirements in depth-first tree order', () => {
    const makeReq = (
      req_id: string,
      parent_req_id: string | null,
      children_req_ids: string[],
    ): IRRequirement => ({
      req_id,
      parent_req_id,
      children_req_ids,
      is_leaf: children_req_ids.length === 0,
      qname: `Pkg::${req_id}`,
      def_qname: null,
      title: req_id,
      description: null,
      review_status: 'confirmed',
      inferred_source: null,
      constraints: [],
      location: {
        file: 'model/system.sysml',
        line: 1,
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
    })

    const tree = buildRequirementTree([
      makeReq('REQ-APP-0001', 'REQ-SYS-0001', []),
      makeReq('REQ-SYS-0001', null, ['REQ-APP-0001']),
    ])

    expect(tree.map((item) => [item.req.req_id, item.depth, item.hasChildren])).toEqual([
      ['REQ-SYS-0001', 0, true],
      ['REQ-APP-0001', 1, false],
    ])
  })

  // @req REQ-UI-0001
  it('synthesizes virtual component boxes grouped by source file when architecture.nodes is empty', () => {
    const minimalIR: CommonIR = {
      schema_version: '0.2.0',
      generated_at: '2026-12-10T12:00:00+09:00',
      workspace_root: '/tmp/mini',
      toolchain: {
        opensysml_version: '0.13.0',
        model_files: ['m.sysml'],
        adapter_version: '0.2.0',
      },
      provenance: {
        git_commit: null,
        git_dirty: null,
        git_base_ref: null,
        git_changed_files: [],
        test_report_path: null,
        test_report_timestamp: null,
      },
      summary: {
        model_valid: true,
        overall_status: 'pass',
        counts: {
          all_requirements_total: 0,
          leaf_requirements_total: 0,
          pass: 0,
          warn: 0,
          fail: 0,
          unlinked: 0,
          functions_total: 1,
          use_cases_total: 0,
          test_cases_total: 0,
          orphan_code_links: 0,
          structural_errors: 0,
        },
        ci_gate: { passed: true, exit_code: 0, allow_unlinked: false, blocking_reasons: [] },
      },
      diagnostics: [],
      requirements: [],
      functions: [
        {
          func_id: 'FUNC-API-0001',
          qname: 'Mini::apiHandler',
          title: 'apiHandler',
          description: null,
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'action',
          owner_component_id: null,
          allocated_req_ids: ['REQ-API-0001'],
          impl_links: [
            {
              func_id: 'FUNC-API-0001',
              file: 'src/api.py',
              line: 10,
              symbol: 'create_task',
              snippet: 'def create_task(): pass',
              snippet_truncated: false,
            },
          ],
          overall_status: 'pass',
          location: { file: 'm.sysml', line: 5, column: null, end_line: null, end_column: null },
        },
      ],
      actors: [],
      use_cases: [],
      test_cases: [],
      architecture: { nodes: [], connections: [], mermaid: null },
      behaviors: [],
      activities: [],
      decisions: [],
      orphan_code_links: [],
      diff: null,
    }

    const res = buildFallbackArchitecture(minimalIR)
    expect(res.isFallback).toBe(true)
    expect(res.architecture.nodes).toHaveLength(1)
    expect(res.architecture.nodes[0].name).toBe('api.py')
    expect(res.architecture.nodes[0].owned_func_ids).toEqual(['FUNC-API-0001'])
  })

  // @req REQ-UI-0001
  it('keeps identical translation keys between en.json and ja.json', () => {
    expect(Object.keys(ja).sort()).toEqual(Object.keys(en).sort())
  })
})
