import { describe, expect, it } from 'vitest'
import type { CommonIR } from '../types/ir'
import parityIrJson from './__fixtures__/impactParityIr.json'
import {
  analyzeGitImpact,
  analyzeTargetImpact,
  buildActivityImpactSubgraph,
} from './impactAnalysis'

function makeImpactSampleIR(): CommonIR {
  return {
    schema_version: '0.2.0',
    generated_at: '2026-12-11T14:50:00+09:00',
    workspace_root: '/tmp/impact-app',
    toolchain: {
      opensysml_version: '0.13.0',
      model_files: ['.spurolabe/model/system.sysml'],
      adapter_version: '0.2.0',
    },
    provenance: {
      git_commit: 'abc1234',
      git_dirty: true,
      git_base_ref: null,
      git_changed_files: [
        'src/image_service.py',
        'src/helper_untagged.py',
        '.spurolabe/model/system.sysml',
      ],
      test_report_path: '.spurolabe/reports/pytest.xml',
      test_report_timestamp: '2026-12-11T14:49:00+09:00',
    },
    summary: {
      model_valid: true,
      overall_status: 'pass',
      counts: {
        all_requirements_total: 3,
        leaf_requirements_total: 2,
        pass: 2,
        warn: 0,
        fail: 0,
        unlinked: 0,
        functions_total: 2,
        use_cases_total: 0,
        test_cases_total: 2,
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
        children_req_ids: ['REQ-IMG-0001', 'REQ-IMG-0002'],
        is_leaf: false,
        qname: 'ImgApp::systemReqs',
        def_qname: null,
        title: 'systemReqs',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 30,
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
        req_id: 'REQ-IMG-0001',
        parent_req_id: 'REQ-SYS-0001',
        children_req_ids: [],
        is_leaf: true,
        qname: 'ImgApp::systemReqs::upload',
        def_qname: null,
        title: 'Upload Image',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 32,
          column: null,
          end_line: null,
          end_column: null,
        },
        satisfied_by: [],
        allocated_functions: ['FUNC-IMG-0001'],
        model_verifications: [],
        model_check_status: 'not_applicable',
        impl_links: [],
        test_case_ids: ['tests/test_img.py::test_upload'],
        warning_reasons: [],
        overall_status: 'pass',
      },
      {
        req_id: 'REQ-IMG-0002',
        parent_req_id: 'REQ-SYS-0001',
        children_req_ids: [],
        is_leaf: true,
        qname: 'ImgApp::systemReqs::delete',
        def_qname: null,
        title: 'Delete Image',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 35,
          column: null,
          end_line: null,
          end_column: null,
        },
        satisfied_by: [],
        allocated_functions: ['FUNC-IMG-0002'],
        model_verifications: [],
        model_check_status: 'not_applicable',
        impl_links: [],
        test_case_ids: ['tests/test_img.py::test_delete'],
        warning_reasons: [],
        overall_status: 'pass',
      },
    ],
    functions: [
      {
        func_id: 'FUNC-IMG-0001',
        qname: 'ImgApp::ImageServiceDef::uploadImage',
        title: 'Upload Image',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'ImgApp::sys::imageService',
        allocated_req_ids: ['REQ-IMG-0001'],
        impl_links: [
          {
            func_id: 'FUNC-IMG-0001',
            file: 'src/image_service.py',
            line: 10,
            symbol: 'upload_image',
            snippet: 'def upload_image(): pass',
            snippet_truncated: false,
          },
        ],
        overall_status: 'pass',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 10,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
      {
        func_id: 'FUNC-IMG-0002',
        qname: 'ImgApp::ImageServiceDef::deleteImage',
        title: 'Delete Image',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'ImgApp::sys::imageService',
        allocated_req_ids: ['REQ-IMG-0002'],
        impl_links: [
          {
            func_id: 'FUNC-IMG-0002',
            file: 'src/image_delete.py',
            line: 5,
            symbol: 'delete_image',
            snippet: 'def delete_image(): pass',
            snippet_truncated: false,
          },
        ],
        overall_status: 'pass',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 12,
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
        test_id: 'tests/test_img.py::test_upload',
        req_ids: ['REQ-IMG-0001'],
        file: 'tests/test_img.py',
        line: 4,
        symbol: 'test_upload',
        snippet: 'assert True',
        snippet_truncated: false,
        execution_status: 'executed',
        results: [{ name: 'test_upload', status: 'pass', duration_ms: 2, message: null }],
      },
      {
        test_id: 'tests/test_img.py::test_delete',
        req_ids: ['REQ-IMG-0002'],
        file: 'tests/test_img.py',
        line: 12,
        symbol: 'test_delete',
        snippet: 'assert True',
        snippet_truncated: false,
        execution_status: 'executed',
        results: [{ name: 'test_delete', status: 'pass', duration_ms: 2, message: null }],
      },
    ],
    architecture: {
      nodes: [
        {
          id: 'ImgApp::sys::imageService',
          qname: 'ImgApp::sys::imageService',
          name: 'ImageService',
          description: null,
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'part',
          def_qname: 'ImgApp::ImageServiceDef',
          func_id: null,
          owned_func_ids: ['FUNC-IMG-0001', 'FUNC-IMG-0002'],
          parent_id: null,
          children_ids: [],
          ports: [],
          allocated_req_ids: [],
          status: 'pass',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 18,
            column: null,
            end_line: null,
            end_column: null,
          },
        },
        {
          id: 'ImgApp::sys::storage',
          qname: 'ImgApp::sys::storage',
          name: 'BlobStorage',
          description: null,
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'part',
          def_qname: 'ImgApp::BlobStorageDef',
          func_id: null,
          owned_func_ids: [],
          parent_id: null,
          children_ids: [],
          ports: [],
          allocated_req_ids: [],
          status: 'none',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 19,
            column: null,
            end_line: null,
            end_column: null,
          },
        },
      ],
      connections: [
        {
          id: 'conn_0',
          from_node_id: 'ImgApp::sys::imageService',
          from_port_id: null,
          to_node_id: 'ImgApp::sys::storage',
          to_port_id: null,
          label: null,
          location: null,
        },
      ],
      mermaid: null,
    },
    behaviors: [
      {
        id: 'ImgApp::ImageLifecycle',
        qname: 'ImgApp::ImageLifecycle',
        kind: 'state def',
        func_id: null,
        owner_component_id: 'ImgApp::sys::imageService',
        states: [],
        transitions: [],
        mermaid: null,
      },
    ],
    activities: [],
    decisions: [],
    orphan_code_links: [],
    diff: null,
  }
}

describe('impactAnalysis exploration engine', () => {
  // @req REQ-UI-0002
  it('traces Git changed files to Component/Function/Requirement/Test, 1-hop neighbors, and unmapped warnings', () => {
    const report = analyzeGitImpact(makeImpactSampleIR())

    expect(report.mode).toBe('git')
    expect(report.matchedModelFiles).toEqual(['.spurolabe/model/system.sysml'])
    expect(report.unmappedFiles).toEqual(['src/helper_untagged.py'])
    expect(report.branches).toHaveLength(1)
    expect(report.branches[0].component.name).toBe('ImageService')
    expect(report.branches[0].functions.map((f) => f.func.func_id)).toEqual(['FUNC-IMG-0001'])
    expect(report.branches[0].functions[0].requirements.map((r) => r.requirement.req_id)).toEqual([
      'REQ-IMG-0001',
    ])
    expect(report.affectedTestFiles).toEqual(['tests/test_img.py'])
    expect(report.indirectComponents.map((n) => [n.component.name, n.direction])).toEqual([
      ['BlobStorage', 'downstream'],
    ])
    expect(report.neighborhoodEdges.map((e) => e.id)).toEqual(['conn_0'])
    expect(report.affectedBehaviors.map((b) => b.id)).toEqual(['ImgApp::ImageLifecycle'])
  })

  // @req REQ-UI-0002
  it('simulates What-If impact for Components and parent RequirementGroups', () => {
    const ir = makeImpactSampleIR()
    const compReport = analyzeTargetImpact(ir, {
      kind: 'component',
      id: 'ImgApp::sys::imageService',
    })
    expect(compReport.counts.functions).toBe(2)
    expect(compReport.counts.requirements).toBe(2)
    expect(compReport.counts.testCases).toBe(2)

    const parentReqReport = analyzeTargetImpact(ir, { kind: 'requirement', id: 'REQ-SYS-0001' })
    expect(parentReqReport.counts.requirements).toBe(2)
    expect(parentReqReport.counts.functions).toBe(2)
    expect(parentReqReport.counts.components).toBe(1)
  })

  // @req REQ-MOD-0012
  // @req REQ-UI-0002
  it('includes accepted ADRs for impacted reqs/funcs and treats changed ADR files as mapped', () => {
    const ir = makeImpactSampleIR()
    ir.provenance.git_changed_files = [
      'src/image_service.py',
      '.spurolabe/docs/decisions/0002-deprecated.md',
    ]
    ir.decisions = [
      {
        adr_id: 'ADR-0001',
        title: 'Store thumbnails asynchronously',
        status: 'accepted',
        date: '2026-12-12',
        superseded_by: null,
        linked_req_ids: ['REQ-IMG-0001'],
        linked_func_ids: [],
        linked_uc_ids: [],
        context: null,
        decision: 'Queue thumbnail jobs.',
        consequences: null,
        file: '.spurolabe/docs/decisions/0001-async-thumbs.md',
        line: 1,
      },
      {
        adr_id: 'ADR-0002',
        title: 'Old synchronous upload choice',
        status: 'deprecated',
        date: '2026-12-10',
        superseded_by: null,
        linked_req_ids: ['REQ-IMG-0002'],
        linked_func_ids: [],
        linked_uc_ids: [],
        context: null,
        decision: 'Deprecated.',
        consequences: null,
        file: '.spurolabe/docs/decisions/0002-deprecated.md',
        line: 1,
      },
    ]

    const gitReport = analyzeGitImpact(ir)
    expect(gitReport.unmappedFiles).toEqual([])
    expect(gitReport.affectedDecisions.map((d) => d.adr_id)).toEqual(['ADR-0001', 'ADR-0002'])

    const whatIfReport = analyzeTargetImpact(ir, { kind: 'feature', id: 'FUNC-IMG-0001' })
    expect(whatIfReport.affectedDecisions.map((d) => d.adr_id)).toEqual(['ADR-0001'])
  })

  // @req REQ-MOD-0013
  // @req REQ-UI-0002
  it('traverses Activity Flows through control nodes to report upstream and downstream indirect functions', () => {
    const ir = makeImpactSampleIR()
    ir.functions.push({
      func_id: 'FUNC-IMG-0003',
      qname: 'ImgApp::imageService::publishThumb',
      title: 'publishThumb',
      description: 'Publish generated thumbnail',
      review_status: 'confirmed',
      inferred_source: null,
      kind: 'perform action',
      owner_component_id: 'ImgApp::sys::imageService',
      allocated_req_ids: [],
      impl_links: [],
      overall_status: 'none',
      location: {
        file: '.spurolabe/model/system.sysml',
        line: 35,
        column: null,
        end_line: null,
        end_column: null,
      },
    })
    ir.activities = [
      {
        id: 'ImgApp::UploadPipeline',
        qname: 'ImgApp::UploadPipeline',
        name: 'UploadPipeline',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: null,
        mermaid: null,
        location: null,
        nodes: [
          {
            id: 'a_upload',
            qname: 'upload',
            name: 'uploadImage',
            node_kind: 'action',
            func_id: 'FUNC-IMG-0002',
            owner_component_id: 'ImgApp::sys::webUi',
            allocated_req_ids: [],
            status: 'pass',
            location: null,
          },
          {
            id: 'a_resize',
            qname: 'resize',
            name: 'resizeImage',
            node_kind: 'action',
            func_id: 'FUNC-IMG-0001',
            owner_component_id: 'ImgApp::sys::imageService',
            allocated_req_ids: ['REQ-IMG-0001'],
            status: 'pass',
            location: null,
          },
          {
            id: 'a_decide',
            qname: 'shouldPublish',
            name: 'shouldPublish',
            node_kind: 'decision',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
          {
            id: 'a_publish',
            qname: 'publish',
            name: 'publishThumb',
            node_kind: 'action',
            func_id: 'FUNC-IMG-0003',
            owner_component_id: 'ImgApp::sys::imageService',
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
        ],
        edges: [
          {
            id: 'ae0',
            from_node_id: 'a_upload',
            to_node_id: 'a_resize',
            edge_kind: 'flow',
            guard: null,
            item_label: 'RawImage',
            location: null,
          },
          {
            id: 'ae1',
            from_node_id: 'a_resize',
            to_node_id: 'a_decide',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
          {
            id: 'ae2',
            from_node_id: 'a_decide',
            to_node_id: 'a_publish',
            edge_kind: 'control',
            guard: 'public',
            item_label: null,
            location: null,
          },
        ],
      },
    ]

    const report = analyzeTargetImpact(ir, { kind: 'feature', id: 'FUNC-IMG-0001' })
    expect(report.affectedActivities.map((a) => a.name)).toEqual(['UploadPipeline'])
    expect(report.counts.indirectFunctions).toBe(2)

    const upstream = report.indirectFunctions.find((f) => f.direction === 'upstream')
    const downstream = report.indirectFunctions.find((f) => f.direction === 'downstream')
    expect(upstream?.func.func_id).toBe('FUNC-IMG-0002')
    expect(upstream?.itemLabel).toBe('RawImage')
    expect(downstream?.func.func_id).toBe('FUNC-IMG-0003')
    expect(downstream?.guard).toBe('public')
  })

  // @req REQ-MOD-0013
  // @req REQ-UI-0002
  it('builds a pruned 1-hop Activity Flow subgraph retaining control nodes on connecting paths only', () => {
    const activity = {
      id: 'act_pipe',
      qname: 'ImgApp::Pipeline',
      name: 'Pipeline',
      description: null,
      review_status: 'confirmed' as const,
      inferred_source: null,
      owner_component_id: null,
      mermaid: null,
      location: null,
      nodes: [
        {
          id: 'n_start',
          qname: 'start',
          name: 'start',
          node_kind: 'start' as const,
          func_id: null,
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: null,
        },
        {
          id: 'n_up',
          qname: 'up',
          name: 'prepareInput',
          node_kind: 'action' as const,
          func_id: 'FUNC-IMG-0002',
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'pass' as const,
          location: null,
        },
        {
          id: 'n_direct',
          qname: 'direct',
          name: 'processImage',
          node_kind: 'action' as const,
          func_id: 'FUNC-IMG-0001',
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'pass' as const,
          location: null,
        },
        {
          id: 'n_dead_ctrl',
          qname: 'deadFork',
          name: 'deadBranch',
          node_kind: 'fork' as const,
          func_id: null,
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: null,
        },
        {
          id: 'n_decide',
          qname: 'decide',
          name: 'shouldPublish',
          node_kind: 'decision' as const,
          func_id: null,
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: null,
        },
        {
          id: 'n_down',
          qname: 'down',
          name: 'publishImage',
          node_kind: 'action' as const,
          func_id: 'FUNC-IMG-0003',
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: null,
        },
        {
          id: 'n_2hop',
          qname: 'far',
          name: 'archiveImage',
          node_kind: 'action' as const,
          func_id: 'FUNC-IMG-0004',
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: null,
        },
        {
          id: 'n_end',
          qname: 'end',
          name: 'end',
          node_kind: 'end' as const,
          func_id: null,
          owner_component_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: null,
        },
      ],
      edges: [
        {
          id: 'e0',
          from_node_id: 'n_start',
          to_node_id: 'n_up',
          edge_kind: 'control' as const,
          guard: null,
          item_label: null,
          location: null,
        },
        {
          id: 'e1',
          from_node_id: 'n_up',
          to_node_id: 'n_direct',
          edge_kind: 'flow' as const,
          guard: null,
          item_label: 'RawImage',
          location: null,
        },
        {
          id: 'e2',
          from_node_id: 'n_direct',
          to_node_id: 'n_decide',
          edge_kind: 'control' as const,
          guard: null,
          item_label: null,
          location: null,
        },
        {
          id: 'e3',
          from_node_id: 'n_decide',
          to_node_id: 'n_down',
          edge_kind: 'control' as const,
          guard: 'public',
          item_label: null,
          location: null,
        },
        {
          id: 'e4',
          from_node_id: 'n_down',
          to_node_id: 'n_2hop',
          edge_kind: 'control' as const,
          guard: null,
          item_label: null,
          location: null,
        },
        {
          id: 'e5',
          from_node_id: 'n_2hop',
          to_node_id: 'n_end',
          edge_kind: 'control' as const,
          guard: null,
          item_label: null,
          location: null,
        },
        {
          id: 'e6',
          from_node_id: 'n_direct',
          to_node_id: 'n_dead_ctrl',
          edge_kind: 'control' as const,
          guard: null,
          item_label: null,
          location: null,
        },
        {
          id: 'e7',
          from_node_id: 'n_dead_ctrl',
          to_node_id: 'n_end',
          edge_kind: 'control' as const,
          guard: null,
          item_label: null,
          location: null,
        },
      ],
    }

    const sg = buildActivityImpactSubgraph(activity, new Set(['FUNC-IMG-0001']))
    expect(sg).not.toBeNull()
    expect(sg!.nodes.map((n) => n.id)).toEqual(['n_up', 'n_direct', 'n_decide', 'n_down'])
    expect(sg!.edges.map((e) => e.id)).toEqual(['e1', 'e2', 'e3'])
    expect(sg!.nodeRoles).toEqual({
      n_direct: 'direct',
      n_up: 'upstream',
      n_down: 'downstream',
    })
    expect(sg!.directCount).toBe(1)
    expect(sg!.indirectCount).toBe(2)
  })

  // @req REQ-MOD-0006
  // @req REQ-UI-0002
  it('classifies changed requirement attachment files and seeds linked requirements and tests', () => {
    const ir = makeImpactSampleIR()
    const targetReq = ir.requirements.find((r) => r.req_id === 'REQ-IMG-0001')!
    targetReq.attachments = [
      {
        path: '.spurolabe/attachments/REQ-IMG-0001/schema.json',
        name: 'schema.json',
        label: 'Image Schema Sample',
        kind: 'json',
        media_type: 'application/json',
        size_bytes: 128,
        exists: true,
      },
    ]
    ir.provenance.git_changed_files = ['.spurolabe/attachments/REQ-IMG-0001/schema.json']

    const report = analyzeGitImpact(ir)
    const allReqIds = [
      ...report.orphanRequirements.map((r) => r.requirement.req_id),
      ...report.unassignedFunctions.flatMap((f) => f.requirements.map((r) => r.requirement.req_id)),
      ...report.branches.flatMap((b) => [
        ...b.directSatisfiedRequirements.map((r) => r.requirement.req_id),
        ...b.functions.flatMap((f) => f.requirements.map((r) => r.requirement.req_id)),
      ]),
    ]
    expect(report.fileStatuses['.spurolabe/attachments/REQ-IMG-0001/schema.json']).toBe(
      'attachment',
    )
    expect(report.unmappedFiles).toEqual([])
    expect(report.counts.requirements).toBeGreaterThan(0)
    expect(allReqIds).toContain('REQ-IMG-0001')
    expect(report.affectedTestCases.length).toBeGreaterThan(0)
    expect(report.changedReqIds).toEqual(['REQ-IMG-0001'])
    expect(report.changedFuncIds).toEqual([])
    expect(report.changedTestIds).toEqual([])
    const reqNode = [
      ...report.orphanRequirements,
      ...report.branches.flatMap((b) => [
        ...b.directSatisfiedRequirements,
        ...b.functions.flatMap((f) => f.requirements),
      ]),
    ].find((r) => r.requirement.req_id === 'REQ-IMG-0001')!
    expect(reqNode.matchedFiles).toEqual(['.spurolabe/attachments/REQ-IMG-0001/schema.json'])
  })

  // @req REQ-UI-0002
  it('tracks directly changed functions, requirements, and tests separately from transitive impacts', () => {
    const ir = makeImpactSampleIR()
    ir.decisions = [
      {
        adr_id: 'ADR-0001',
        title: 'Image Upload Policy',
        status: 'accepted',
        date: '2026-12-10',
        superseded_by: null,
        linked_req_ids: ['REQ-IMG-0002'],
        linked_func_ids: ['FUNC-IMG-0002'],
        linked_uc_ids: [],
        context: null,
        decision: 'Use async uploads.',
        consequences: null,
        file: '.spurolabe/docs/decisions/0001-upload.md',
        line: 1,
      },
    ]
    ir.provenance.git_changed_files = [
      'src/image_service.py',
      'tests/test_img.py',
      '.spurolabe/docs/decisions/0001-upload.md',
    ]

    const gitReport = analyzeGitImpact(ir)
    expect(gitReport.changedFuncIds).toEqual(['FUNC-IMG-0001', 'FUNC-IMG-0002'])
    expect(gitReport.changedReqIds).toEqual(['REQ-IMG-0002'])
    expect(gitReport.changedTestIds).toEqual([
      'tests/test_img.py::test_delete',
      'tests/test_img.py::test_upload',
    ])

    const reqNodes = gitReport.branches.flatMap((b) => [
      ...b.directSatisfiedRequirements,
      ...b.functions.flatMap((f) => f.requirements),
    ])
    const req1 = reqNodes.find((r) => r.requirement.req_id === 'REQ-IMG-0001')!
    const req2 = reqNodes.find((r) => r.requirement.req_id === 'REQ-IMG-0002')!
    expect(req1.matchedFiles).toEqual([])
    expect(req2.matchedFiles).toEqual(['.spurolabe/docs/decisions/0001-upload.md'])

    const whatIfReport = analyzeTargetImpact(ir, { kind: 'feature', id: 'FUNC-IMG-0001' })
    expect(whatIfReport.changedFuncIds).toEqual([])
    expect(whatIfReport.changedReqIds).toEqual([])
    expect(whatIfReport.changedTestIds).toEqual([])
  })

  // @req REQ-CLI-0006
  it('matches Python impact analyzer parity on the shared golden IR fixture', () => {
    const parityIr = parityIrJson as unknown as CommonIR

    const gitReport = analyzeGitImpact(parityIr)
    expect(gitReport.fileStatuses).toEqual({
      'src/engine.py': 'impl',
      '.spurolabe/model/system.sysml': 'model',
      '.spurolabe/docs/decisions/0002-old-sync.md': 'decision',
      '.spurolabe/attachments/REQ-PAR-0001/spec.md': 'attachment',
      'tests/test_engine.py': 'test',
      'scripts/misc.py': 'unmapped',
    })
    expect(gitReport.unmappedFiles).toEqual(['scripts/misc.py'])
    expect(gitReport.branches.map((b) => b.component.id)).toEqual(['ParityApp::sys::engine'])
    expect(gitReport.directFuncIds).toEqual(['FUNC-PAR-0002'])
    expect(gitReport.changedFuncIds).toEqual(['FUNC-PAR-0002'])
    expect(gitReport.changedReqIds).toEqual(['REQ-PAR-0001', 'REQ-PAR-0002'])
    expect(gitReport.changedTestIds).toEqual(['tests/test_engine.py::test_process'])
    expect(
      gitReport.indirectComponents.map((c) => [c.component.id, c.direction, c.connectionLabel]),
    ).toEqual([
      ['ParityApp::sys::gateway', 'upstream', 'AnalyzeRequest'],
      ['ParityApp::sys::storage', 'downstream', 'StorePayload'],
    ])
    expect(
      gitReport.indirectFunctions.map((f) => [
        f.func.func_id,
        f.direction,
        f.edgeKind,
        f.itemLabel,
        f.guard,
      ]),
    ).toEqual([
      ['FUNC-PAR-0003', 'downstream', 'control', null, 'valid'],
      ['FUNC-PAR-0001', 'upstream', 'flow', 'JobPayload', null],
    ])
    expect(gitReport.affectedDecisions.map((d) => d.adr_id)).toEqual(['ADR-0001', 'ADR-0002'])
    expect(gitReport.affectedBehaviors.map((b) => b.id)).toEqual(['ParityApp::EngineLifecycle'])
    expect(gitReport.affectedTestFiles).toEqual(['tests/test_engine.py', 'tests/test_publish.py'])

    const featReport = analyzeTargetImpact(parityIr, { kind: 'feature', id: 'FUNC-PAR-0002' })
    expect(featReport.directFuncIds).toEqual(['FUNC-PAR-0002'])
    expect(featReport.indirectFunctions.map((f) => [f.func.func_id, f.direction])).toEqual([
      ['FUNC-PAR-0003', 'downstream'],
      ['FUNC-PAR-0001', 'upstream'],
    ])
    expect(featReport.affectedDecisions.map((d) => d.adr_id)).toEqual(['ADR-0001'])
    expect(featReport.affectedTestFiles).toEqual(['tests/test_engine.py'])

    const groupReport = analyzeTargetImpact(parityIr, { kind: 'requirement', id: 'REQ-SYS-0001' })
    expect(groupReport.directFuncIds).toEqual(['FUNC-PAR-0002', 'FUNC-PAR-0003'])
    expect(groupReport.indirectFunctions.map((f) => [f.func.func_id, f.direction])).toEqual([
      ['FUNC-PAR-0004', 'downstream'],
      ['FUNC-PAR-0001', 'upstream'],
    ])
    expect(groupReport.affectedTestFiles).toEqual(['tests/test_engine.py', 'tests/test_publish.py'])
  })

  // @req REQ-MOD-0017
  it('maps transitively attributed helper files via code_attribution.file_func_map in Git impact mode', () => {
    const ir = makeImpactSampleIR()
    ir.provenance.git_changed_files = ['src/helper_untagged.py']
    ir.code_attribution = {
      policy: { mode: 'reachability', scope: 'all', enforcement: 'warn' },
      metrics: {
        total_files: 3,
        modeled_files: 3,
        unmodeled_files: 0,
        ignored_files: 0,
        total_executable_symbols: 5,
        direct_symbols: 2,
        lexical_symbols: 0,
        transitive_symbols: 3,
        ignored_symbols: 0,
        unmodeled_symbols: 0,
        unmodeled_entrypoints: 0,
        attribution_ratio: 1,
      },
      findings: [],
      ignored: [],
      file_func_map: {
        'src/helper_untagged.py': ['FUNC-IMG-0001'],
      },
      dynamic_coverage: { enabled: false, report_paths: [], summary: null },
    }

    const report = analyzeGitImpact(ir)
    expect(report.fileStatuses['src/helper_untagged.py']).toBe('impl')
    expect(report.unmappedFiles).toEqual([])
    expect(report.directFuncIds).toEqual(['FUNC-IMG-0001'])
    expect(report.affectedTestFiles).toEqual(['tests/test_img.py'])
  })
})
