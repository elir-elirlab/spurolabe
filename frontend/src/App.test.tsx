import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { buildInitialStateNodes } from './components/behaviorLayout'
import type { CommonIR } from './types/ir'
import {
  clearLayoutOverrides,
  loadLayoutOverrides,
  saveLayoutOverrides,
} from './utils/layoutStorage'

function createSampleIR(): CommonIR {
  return {
    schema_version: '0.2.0',
    generated_at: '2026-12-10T17:30:00+09:00',
    workspace_root: '/workspace/task_app',
    toolchain: {
      opensysml_version: '0.13.0',
      model_files: ['.spurolabe/model/system.sysml'],
      adapter_version: '0.2.0',
    },
    provenance: {
      git_commit: 'abc1234def5678',
      git_dirty: true,
      git_base_ref: null,
      git_changed_files: [],
      test_report_path: '.spurolabe/reports/pytest.xml',
      test_report_timestamp: '2026-12-10T17:25:00+09:00',
    },
    summary: {
      model_valid: true,
      overall_status: 'warn',
      counts: {
        all_requirements_total: 3,
        leaf_requirements_total: 2,
        pass: 1,
        warn: 0,
        fail: 0,
        unlinked: 1,
        functions_total: 2,
        use_cases_total: 0,
        test_cases_total: 1,
        orphan_code_links: 1,
        structural_errors: 0,
      },
      ci_gate: {
        passed: false,
        exit_code: 1,
        allow_unlinked: false,
        blocking_reasons: ['Orphan code links detected (1).'],
      },
    },
    diagnostics: [
      {
        severity: 'warning',
        source: 'code_scanner',
        code: 'MISPLACED_TAG_ROLE',
        message: 'Sample diagnostic message',
        location: {
          file: 'src/task_api.py',
          line: 5,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
    ],
    requirements: [
      {
        req_id: 'REQ-SYS-0001',
        parent_req_id: null,
        children_req_ids: ['REQ-API-0001', 'REQ-UI-0002'],
        is_leaf: false,
        qname: 'TaskApp::taskSystemReqs',
        def_qname: null,
        title: 'taskSystemReqs',
        description: 'Top-level requirements',
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 50,
          column: 5,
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
        overall_status: 'unlinked',
      },
      {
        req_id: 'REQ-API-0001',
        parent_req_id: 'REQ-SYS-0001',
        children_req_ids: [],
        is_leaf: true,
        qname: 'TaskApp::taskSystemReqs::taskCrudApi',
        def_qname: null,
        title: 'taskCrudApi',
        description: 'CRUD API creates tasks',
        review_status: 'confirmed',
        inferred_source: null,
        constraints: ['maxTitleLength <= 120'],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 55,
          column: 9,
          end_line: null,
          end_column: null,
        },
        satisfied_by: [],
        allocated_functions: ['FUNC-API-0001'],
        model_verifications: [],
        model_check_status: 'holds',
        impl_links: [
          {
            func_id: 'FUNC-API-0001',
            file: 'src/task_api.py',
            line: 12,
            symbol: 'handle_task_crud',
            snippet: 'def handle_task_crud(title: str):\n    return {"title": title}',
            snippet_truncated: false,
          },
        ],
        test_case_ids: ['tests/test_task_api.py::test_task_crud'],
        warning_reasons: [],
        overall_status: 'pass',
      },
      {
        req_id: 'REQ-UI-0002',
        parent_req_id: 'REQ-SYS-0001',
        children_req_ids: [],
        is_leaf: true,
        qname: 'TaskApp::taskSystemReqs::dueDateFilterUi',
        def_qname: null,
        title: 'dueDateFilterUi',
        description: 'Filter tasks by due date',
        review_status: 'confirmed',
        inferred_source: null,
        constraints: [],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 60,
          column: 9,
          end_line: null,
          end_column: null,
        },
        satisfied_by: [],
        allocated_functions: ['FUNC-UI-0002'],
        model_verifications: [],
        model_check_status: 'not_applicable',
        impl_links: [],
        test_case_ids: [],
        warning_reasons: [],
        overall_status: 'unlinked',
      },
    ],
    functions: [
      {
        func_id: 'FUNC-API-0001',
        qname: 'TaskApp::TaskApiDef::handleTaskCrud',
        title: 'handleTaskCrud',
        description: 'REST endpoint handler',
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'TaskApp::taskApp::taskApi',
        allocated_req_ids: ['REQ-API-0001'],
        impl_links: [
          {
            func_id: 'FUNC-API-0001',
            file: 'src/task_api.py',
            line: 12,
            symbol: 'handle_task_crud',
            snippet: 'def handle_task_crud(title: str):\n    return {"title": title}',
            snippet_truncated: false,
          },
        ],
        overall_status: 'pass',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 35,
          column: 9,
          end_line: null,
          end_column: null,
        },
      },
      {
        func_id: 'FUNC-UI-0002',
        qname: 'TaskApp::WebClientDef::filterByDueDate',
        title: 'filterByDueDate',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        kind: 'perform action',
        owner_component_id: 'TaskApp::taskApp::webClient',
        allocated_req_ids: ['REQ-UI-0002'],
        impl_links: [],
        overall_status: 'unlinked',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 25,
          column: 9,
          end_line: null,
          end_column: null,
        },
      },
    ],
    actors: [],
    use_cases: [],
    test_cases: [
      {
        test_id: 'tests/test_task_api.py::test_task_crud',
        req_ids: ['REQ-API-0001'],
        file: 'tests/test_task_api.py',
        line: 10,
        symbol: 'test_task_crud',
        snippet: 'def test_task_crud():\n    assert handle_task_crud("Ship")["title"] == "Ship"',
        snippet_truncated: false,
        execution_status: 'executed',
        results: [
          {
            name: 'tests.test_task_api::test_task_crud',
            status: 'pass',
            duration_ms: 4.5,
            message: null,
          },
        ],
      },
    ],
    architecture: {
      nodes: [
        {
          id: 'TaskApp::taskApp::webClient',
          qname: 'TaskApp::TaskSystemDef::webClient',
          name: 'webClient',
          description: 'React frontend',
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'part',
          def_qname: 'TaskApp::WebClientDef',
          func_id: null,
          owned_func_ids: ['FUNC-UI-0002'],
          parent_id: null,
          children_ids: [],
          ports: [
            {
              id: 'p1',
              qname: 'p1',
              name: 'apiOut',
              direction: 'out',
              type_qname: null,
              location: null,
            },
          ],
          allocated_req_ids: ['REQ-UI-0002'],
          status: 'unlinked',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 20,
            column: 9,
            end_line: null,
            end_column: null,
          },
        },
        {
          id: 'TaskApp::taskApp::taskApi',
          qname: 'TaskApp::TaskSystemDef::taskApi',
          name: 'taskApi',
          description: 'FastAPI backend',
          review_status: 'confirmed',
          inferred_source: null,
          kind: 'part',
          def_qname: 'TaskApp::TaskApiDef',
          func_id: null,
          owned_func_ids: ['FUNC-API-0001'],
          parent_id: null,
          children_ids: [],
          ports: [
            {
              id: 'p2',
              qname: 'p2',
              name: 'apiIn',
              direction: 'in',
              type_qname: null,
              location: null,
            },
          ],
          allocated_req_ids: ['REQ-API-0001'],
          status: 'pass',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 30,
            column: 9,
            end_line: null,
            end_column: null,
          },
        },
      ],
      connections: [
        {
          id: 'conn_0',
          from_node_id: 'TaskApp::taskApp::webClient',
          from_port_id: 'p1',
          to_node_id: 'TaskApp::taskApp::taskApi',
          to_port_id: 'p2',
          label: null,
          location: null,
        },
      ],
      mermaid: null,
    },
    behaviors: [],
    activities: [],
    decisions: [],
    orphan_code_links: [
      {
        tag_kind: 'func',
        tag_id: 'FUNC-ORP-9999',
        role: 'impl',
        file: 'src/task_api.py',
        line: 30,
        symbol: 'orphan_fn',
      },
    ],
    diff: null,
  }
}

describe('P0 3-screen Dashboard App', () => {
  beforeEach(() => {
    window.localStorage.clear()
    window.localStorage.setItem('spurolabe.locale', 'en')
    delete document.documentElement.dataset.theme
    window.__SPUROLABE_IR__ = createSampleIR()
  })

  afterEach(() => {
    delete window.__SPUROLABE_IR__
    delete document.documentElement.dataset.theme
    vi.restoreAllMocks()
  })

  // @req REQ-UI-0001
  it('runs in offline Snapshot mode without calling fetch and toggles EN/JA labels', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    render(<App />)

    expect(fetchSpy).not.toHaveBeenCalled()
    expect(screen.getByText('Snapshot')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Refresh' })).not.toBeInTheDocument()

    // Confirm the decorative brand symbol icon is bundled inline in the header.
    const brandIcon = document.querySelector('img.brand-icon')
    expect(brandIcon).toBeInTheDocument()
    expect(brandIcon?.getAttribute('src')).toMatch(/^data:image\/svg\+xml/)

    expect(screen.getAllByRole('tab').map((el) => el.textContent)).toEqual([
      'Summary',
      'Files',
      'Architecture',
      'Requirements',
      'Verification',
      'Impact',
    ])

    // Switch to Japanese and confirm tabs and status labels update in the same order.
    fireEvent.click(screen.getByRole('button', { name: 'Toggle language' }))
    expect(screen.getAllByRole('tab').map((el) => el.textContent)).toEqual([
      'サマリー',
      'ファイル',
      'システム構成図',
      '要件一覧',
      '検証状況',
      '影響分析',
    ])
    expect(screen.getByText('スナップショット')).toBeInTheDocument()
  })

  // @req REQ-UI-0001
  it('renders Summary tab by default with health percentages, Next Actions, and component cards', () => {
    render(<App />)

    expect(screen.getByRole('tab', { name: 'Summary' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('img', { name: 'Verified 50%' })).toBeInTheDocument()
    expect(screen.getByText('Action Needed (CI Gate Blocked)')).toBeInTheDocument()

    // Clicking a Next Action opens the linked requirement directly in the Inspector Drawer.
    fireEvent.click(
      screen.getByRole('button', { name: /Add @req verification test for REQ-UI-0002/ }),
    )
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('REQ-UI-0002')).toBeInTheDocument()

    // Clicking Open Architecture Diagram switches to the Architecture tab.
    expect(screen.getByText('webClient')).toBeInTheDocument()
    expect(screen.getByText('taskApi')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Open Architecture Diagram' }))
    expect(screen.getByRole('tab', { name: 'Architecture' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
  })

  // @req REQ-UI-0001
  it('filters requirements, renders 3 evidence badges, and shows paired Impl/Test snippets in Drawer', () => {
    render(<App />)

    fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
    expect(screen.getByText('REQ-API-0001')).toBeInTheDocument()
    expect(screen.getByText('REQ-UI-0002')).toBeInTheDocument()

    // Filter by Verified (pass) and inspect REQ-API-0001.
    fireEvent.click(screen.getByRole('button', { name: 'Verified' }))
    expect(screen.getByText('REQ-API-0001')).toBeInTheDocument()
    expect(screen.queryByText('REQ-UI-0002')).not.toBeInTheDocument()

    fireEvent.click(screen.getByText('REQ-API-0001'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('Implementation (@func)')).toBeInTheDocument()
    expect(within(drawer).getByText('Verification Tests (@req)')).toBeInTheDocument()
    const snippetBlocks = Array.from(drawer.querySelectorAll('pre.snippet-pre code'))
    expect(
      snippetBlocks.some(
        (el) =>
          el.classList.contains('hljs') &&
          el.classList.contains('language-python') &&
          /def handle_task_crud/.test(el.textContent ?? ''),
      ),
    ).toBe(true)
    expect(
      snippetBlocks.some(
        (el) =>
          el.classList.contains('hljs') &&
          el.classList.contains('language-python') &&
          /def test_task_crud/.test(el.textContent ?? ''),
      ),
    ).toBe(true)

    const vscodeLinks = within(drawer).getAllByRole('link', { name: 'Open in VS Code' })
    expect(
      vscodeLinks.some(
        (a) => a.getAttribute('href') === 'vscode://file/workspace/task_app/src/task_api.py:12',
      ),
    ).toBe(true)
    expect(
      vscodeLinks.some(
        (a) =>
          a.getAttribute('href') === 'vscode://file/workspace/task_app/tests/test_task_api.py:10',
      ),
    ).toBe(true)
  })

  // @req REQ-UI-0001
  it('jumps from Header health alert badge to Verification health section', () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Alerts: 2' }))
    expect(screen.getByRole('tab', { name: 'Verification' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    expect(screen.getByText('Model & Link Health')).toBeInTheDocument()
    expect(screen.getByText(/@func FUNC-ORP-9999/)).toBeInTheDocument()
    expect(screen.getByText('MISPLACED_TAG_ROLE')).toBeInTheDocument()
    const sections = document.querySelectorAll('.verification-stack > section.section-block')
    const lastSection = sections[sections.length - 1]
    expect(within(lastSection as HTMLElement).getByText(/^Test Cases \(/)).toBeInTheDocument()
  })

  // @req REQ-UI-0001
  it('toggles between light and dark themes and persists selection in localStorage', () => {
    render(<App />)

    expect(document.documentElement.dataset.theme).toBe('light')
    const toggleBtn = screen.getByRole('button', { name: 'Toggle color theme' })
    fireEvent.click(toggleBtn)

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem('spurolabe.theme')).toBe('dark')

    fireEvent.click(toggleBtn)
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(window.localStorage.getItem('spurolabe.theme')).toBe('light')
  })

  // @req REQ-UI-0001
  it('persists custom System Overview node positions in localStorage and resets layout on demand', () => {
    const sampleRoot = '/workspace/task_app'
    saveLayoutOverrides(sampleRoot, {
      'TaskApp::taskApp::webClient': { x: 420, y: 180 },
    })
    expect(loadLayoutOverrides(sampleRoot)).toEqual({
      'TaskApp::taskApp::webClient': { x: 420, y: 180 },
    })

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))
    const resetBtn = screen.getByRole('button', { name: 'Reset Layout' })
    expect(resetBtn).toBeEnabled()

    fireEvent.click(resetBtn)
    expect(resetBtn).toBeDisabled()
    expect(loadLayoutOverrides(sampleRoot)).toEqual({})

    clearLayoutOverrides(sampleRoot)
  })

  // @req REQ-UI-0001
  it('renders BaselineDiffPanel in Summary and interactive State Machine diagram in Architecture', () => {
    const sample = createSampleIR()
    sample.behaviors = [
      {
        id: 'TaskApp::TaskLifecycle',
        qname: 'TaskApp::TaskLifecycle',
        kind: 'state def',
        func_id: null,
        owner_component_id: 'TaskApp::taskApp::taskApi',
        states: [
          {
            id: 'TaskApp::TaskLifecycle::open',
            qname: 'TaskApp::TaskLifecycle::open',
            name: 'open',
            func_id: 'FUNC-API-0001',
            is_initial: true,
            parent_id: null,
            allocated_req_ids: ['REQ-API-0001'],
            status: 'pass',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 12,
              column: 9,
              end_line: null,
              end_column: null,
            },
          },
          {
            id: 'TaskApp::TaskLifecycle::completed',
            qname: 'TaskApp::TaskLifecycle::completed',
            name: 'completed',
            func_id: null,
            is_initial: false,
            parent_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 13,
              column: 9,
              end_line: null,
              end_column: null,
            },
          },
        ],
        transitions: [
          {
            id: 'tr_0',
            name: 'complete',
            from_state_id: 'TaskApp::TaskLifecycle::open',
            to_state_id: 'TaskApp::TaskLifecycle::completed',
            trigger: 'CompleteTask',
            location: null,
          },
        ],
        mermaid: null,
      },
    ]
    sample.diff = {
      baseline_generated_at: '2026-12-09T10:00:00+09:00',
      summary_delta: {
        leaf_requirements_total: 1,
        pass: 0,
        warn: 0,
        fail: 0,
        unlinked: 1,
      },
      requirements: {
        added: ['REQ-UI-0002'],
        removed: [],
        modified: [{ req_id: 'REQ-API-0001', changed_fields: ['title'], before: {}, after: {} }],
      },
      vv_transitions: {
        regressions: [{ req_id: 'REQ-UI-0002', from_status: 'pass', to_status: 'unlinked' }],
        improvements: [{ req_id: 'REQ-API-0001', from_status: 'fail', to_status: 'pass' }],
      },
      functions: { added: ['FUNC-UI-0002'], removed: [] },
      use_cases: { added: [], removed: [], modified: [] },
      test_cases: { added: [], removed: [] },
      architecture: {
        added_nodes: [],
        removed_nodes: [],
        added_connections: [],
        removed_connections: [],
      },
      behaviors: {
        added_states: ['TaskApp::TaskLifecycle::open'],
        removed_states: [],
        added_transitions: [],
        removed_transitions: [],
      },
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    // Verify BaselineDiffPanel renders regressions/improvements and opens Inspector on click.
    expect(screen.getByText('Semantic Diff vs Baseline')).toBeInTheDocument()
    expect(screen.getByText('V&V Regressions (1)')).toBeInTheDocument()
    expect(screen.getByText('V&V Improvements (1)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /REQ-UI-0002.*pass.*unlinked/ }))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('REQ-UI-0002')).toBeInTheDocument()

    // Switch to Architecture -> State Machines and click a State node to inspect it.
    fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))
    fireEvent.click(screen.getByRole('button', { name: 'State Machines (1)' }))
    expect(screen.getByText('2 states')).toBeInTheDocument()
    expect(screen.getByText('1 transitions')).toBeInTheDocument()
    fireEvent.click(screen.getByText('open'))
    expect(within(drawer).getByText('State')).toBeInTheDocument()
    expect(within(drawer).getByText('TaskApp::TaskLifecycle')).toBeInTheDocument()
  })

  // @req REQ-UI-0001
  it('toggles State Machine diagram layout direction between LR and TB', () => {
    const sample = createSampleIR()
    const machine = {
      id: 'TaskApp::TaskLifecycle',
      qname: 'TaskApp::TaskLifecycle',
      kind: 'state def' as const,
      func_id: null,
      owner_component_id: 'TaskApp::taskApp::taskApi',
      states: [
        {
          id: 'TaskApp::TaskLifecycle::open',
          qname: 'TaskApp::TaskLifecycle::open',
          name: 'open',
          func_id: 'FUNC-API-0001',
          is_initial: true,
          parent_id: null,
          allocated_req_ids: ['REQ-API-0001'],
          status: 'pass' as const,
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 12,
            column: 9,
            end_line: null,
            end_column: null,
          },
        },
        {
          id: 'TaskApp::TaskLifecycle::completed',
          qname: 'TaskApp::TaskLifecycle::completed',
          name: 'completed',
          func_id: null,
          is_initial: false,
          parent_id: null,
          allocated_req_ids: [],
          status: 'none' as const,
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 13,
            column: 9,
            end_line: null,
            end_column: null,
          },
        },
      ],
      transitions: [
        {
          id: 'tr_0',
          name: 'complete',
          from_state_id: 'TaskApp::TaskLifecycle::open',
          to_state_id: 'TaskApp::TaskLifecycle::completed',
          trigger: 'CompleteTask',
          location: null,
        },
      ],
      mermaid: null,
    }

    const lrNodes = buildInitialStateNodes(machine, 'LR')
    const lrOpen = lrNodes.find((n) => n.id === 'TaskApp::TaskLifecycle::open')!
    const lrCompleted = lrNodes.find((n) => n.id === 'TaskApp::TaskLifecycle::completed')!
    expect(lrCompleted.position.x).toBeGreaterThan(lrOpen.position.x)
    expect(lrCompleted.position.y).toBe(lrOpen.position.y)

    const tbNodes = buildInitialStateNodes(machine, 'TB')
    const tbOpen = tbNodes.find((n) => n.id === 'TaskApp::TaskLifecycle::open')!
    const tbCompleted = tbNodes.find((n) => n.id === 'TaskApp::TaskLifecycle::completed')!
    expect(tbCompleted.position.y).toBeGreaterThan(tbOpen.position.y)
    expect(tbCompleted.position.x).toBe(tbOpen.position.x)

    sample.behaviors = [machine]
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))
    fireEvent.click(screen.getByRole('button', { name: 'State Machines (1)' }))

    const dirGroup = screen.getByRole('group', { name: 'Layout direction' })
    const lrBtn = within(dirGroup).getByRole('button', { name: 'LR' })
    const tbBtn = within(dirGroup).getByRole('button', { name: 'TB' })
    expect(lrBtn).toHaveAttribute('aria-pressed', 'true')
    expect(lrBtn).toHaveClass('is-active')
    expect(tbBtn).toHaveAttribute('aria-pressed', 'false')

    const getHandlePositions = () =>
      Array.from(document.querySelectorAll('.state-flow-node .flow-handle')).map((el) =>
        el.getAttribute('data-handlepos'),
      )
    expect(getHandlePositions()).toContain('left')
    expect(getHandlePositions()).toContain('right')

    // Switch to TB and confirm button state, handle orientation, and node inspection.
    fireEvent.click(tbBtn)
    expect(tbBtn).toHaveAttribute('aria-pressed', 'true')
    expect(tbBtn).toHaveClass('is-active')
    expect(lrBtn).toHaveAttribute('aria-pressed', 'false')
    expect(getHandlePositions()).toContain('top')
    expect(getHandlePositions()).toContain('bottom')

    fireEvent.click(screen.getByText('open'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('State')).toBeInTheDocument()
    expect(within(drawer).getByText('TaskApp::TaskLifecycle')).toBeInTheDocument()

    // Switch locale to Japanese and verify translated labels, then toggle back to LR.
    fireEvent.click(screen.getByRole('button', { name: 'Toggle language' }))
    const jaDirGroup = screen.getByRole('group', { name: 'レイアウト方向' })
    const jaLrBtn = within(jaDirGroup).getByRole('button', { name: '横 (LR)' })
    const jaTbBtn = within(jaDirGroup).getByRole('button', { name: '縦 (TB)' })
    expect(jaTbBtn).toHaveAttribute('aria-pressed', 'true')

    fireEvent.click(jaLrBtn)
    expect(jaLrBtn).toHaveAttribute('aria-pressed', 'true')
    expect(getHandlePositions()).toContain('left')
    expect(getHandlePositions()).toContain('right')
  })

  // @req REQ-UI-0001
  // @req REQ-UI-0002
  it('renders Change Impact View with Git changed files, unmapped file warnings, 1-hop neighbors, and What-If mode', () => {
    const sample = createSampleIR()
    sample.provenance.git_changed_files = ['src/task_api.py', 'src/untagged_helper.py']
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))

    expect(screen.getByRole('button', { name: 'Git Changes (2)' })).toBeInTheDocument()
    expect(screen.getByText('Impact Summary')).toBeInTheDocument()
    expect(screen.getAllByText('Component').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('Function').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('Requirement').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('Test').length).toBeGreaterThanOrEqual(1)
    // Duplicate separate Unmapped Changed Files card is replaced by inline Manual Only filter.
    expect(screen.queryByRole('region', { name: /Unmapped Changed Files/ })).not.toBeInTheDocument()
    const changedRegion = screen.getByRole('region', { name: 'Changed Files' })
    expect(within(changedRegion).getByText('src/')).toBeInTheDocument()
    expect(within(changedRegion).getByText('task_api.py')).toBeInTheDocument()
    expect(within(changedRegion).getByText('Impl')).toBeInTheDocument()
    expect(within(changedRegion).getByText('untagged_helper.py')).toBeInTheDocument()
    expect(within(changedRegion).getByText('Manual')).toBeInTheDocument()
    const links = within(changedRegion).getAllByRole('link', { name: 'Open in VS Code' })
    expect(
      links.some(
        (a) =>
          a.getAttribute('href') === 'vscode://file/workspace/task_app/src/untagged_helper.py:1',
      ),
    ).toBe(true)

    const manualFilterBtn = within(changedRegion).getByRole('button', { name: 'Manual Only (1)' })
    expect(manualFilterBtn).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(manualFilterBtn)
    expect(manualFilterBtn).toHaveAttribute('aria-pressed', 'true')
    expect(within(changedRegion).getByText('untagged_helper.py')).toBeInTheDocument()
    expect(within(changedRegion).queryByText('task_api.py')).not.toBeInTheDocument()
    expect(within(changedRegion).getByText(/Not an error\./)).toBeInTheDocument()

    fireEvent.click(manualFilterBtn)
    expect(manualFilterBtn).toHaveAttribute('aria-pressed', 'false')
    expect(within(changedRegion).getByText('task_api.py')).toBeInTheDocument()

    // Affected test files render as a hierarchical tree with outcome badges on test rows.
    expect(screen.getByRole('heading', { name: 'Affected Tests' })).toBeInTheDocument()
    const testFilesRegion = screen.getByRole('region', { name: 'Affected Test Files' })
    expect(within(testFilesRegion).getByText('tests/')).toBeInTheDocument()
    expect(within(testFilesRegion).getByText('test_task_api.py')).toBeInTheDocument()
    expect(within(testFilesRegion).getByRole('link', { name: 'Open in VS Code' })).toHaveAttribute(
      'href',
      'vscode://file/workspace/task_app/tests/test_task_api.py:1',
    )
    expect(screen.getAllByText('Passed').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('FUNC-API-0001')).toBeInTheDocument()
    expect(screen.getByText('webClient')).toBeInTheDocument()

    // Clicking an impacted node opens it in Inspector Drawer.
    fireEvent.click(screen.getByRole('button', { name: /REQ-API-0001.*taskCrudApi/ }))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('REQ-API-0001')).toBeInTheDocument()

    // Clicking a 1-hop neighbor in the neighborhood diagram opens its details in Inspector Drawer.
    expect(screen.getAllByText('Direct').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText('Indirect (1-hop)').length).toBeGreaterThanOrEqual(2)
    fireEvent.click(screen.getByText('webClient'))
    expect(within(drawer).getByRole('heading', { name: 'webClient' })).toBeInTheDocument()

    // Switch to What-If Simulation for Function FUNC-UI-0002 via category filter and keyword search.
    fireEvent.click(screen.getByRole('button', { name: 'What-If Simulation' }))
    const whatifPanel = screen.getByRole('region', {
      name: 'Simulation Target (Assume Changes To)',
    })
    expect(within(whatifPanel).getByRole('button', { name: /^All \(\d+\)$/ })).toBeInTheDocument()
    expect(
      within(whatifPanel).getByRole('button', { name: /^Component \(\d+\)$/ }),
    ).toBeInTheDocument()
    expect(within(whatifPanel).getByRole('button', { name: 'Function (2)' })).toBeInTheDocument()
    expect(within(whatifPanel).getByRole('button', { name: 'Requirement (3)' })).toBeInTheDocument()

    fireEvent.click(within(whatifPanel).getByRole('button', { name: 'Function (2)' }))
    const searchInput = within(whatifPanel).getByPlaceholderText('Search by ID or name...')
    fireEvent.change(searchInput, { target: { value: 'dueDate' } })
    expect(
      within(whatifPanel).queryByRole('option', { name: /FUNC-API-0001/ }),
    ).not.toBeInTheDocument()
    fireEvent.click(within(whatifPanel).getByRole('option', { name: /FUNC-UI-0002/ }))

    expect(within(whatifPanel).queryByRole('listbox')).not.toBeInTheDocument()
    expect(within(whatifPanel).getByRole('button', { name: 'Target Element' })).toHaveTextContent(
      'FUNC-UI-0002',
    )
    expect(screen.getByRole('button', { name: /REQ-UI-0002.*dueDateFilterUi/ })).toBeInTheDocument()
    const simFuncBtn = screen.getByRole('button', { name: /Target.*FUNC-UI-0002.*filterByDueDate/ })
    expect(simFuncBtn).toHaveClass('is-sim-target')
    expect(simFuncBtn).not.toHaveClass('is-git-changed')
    expect(within(simFuncBtn).getByText('Target')).toBeInTheDocument()
  })

  // @req REQ-UI-0002
  it('highlights directly changed items inside Git Changes Direct Impact Tree without marking parent components', () => {
    const sample = createSampleIR()
    sample.requirements[1] = {
      ...sample.requirements[1],
      attachments: [
        {
          path: '.spurolabe/attachments/REQ-API-0001/spec.md',
          name: 'spec.md',
          label: 'API Spec',
          kind: 'markdown',
          media_type: 'text/markdown',
          size_bytes: 64,
          exists: true,
        },
      ],
    }
    sample.provenance.git_changed_files = [
      'src/task_api.py',
      '.spurolabe/attachments/REQ-API-0001/spec.md',
      'tests/test_task_api.py',
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))

    const treeSection = screen
      .getByRole('heading', { name: 'Direct Impact Tree' })
      .closest('section')!
    const compBtn = within(treeSection).getByRole('button', { name: /taskApi/ })
    expect(compBtn).not.toHaveClass('is-git-changed')
    expect(within(compBtn).queryByText('Changed')).not.toBeInTheDocument()

    const funcBtn = within(treeSection).getByRole('button', { name: /FUNC-API-0001/ })
    expect(funcBtn).toHaveClass('is-git-changed')
    expect(within(funcBtn).getByText('Changed')).toBeInTheDocument()

    const reqBtn = within(treeSection).getByRole('button', { name: /REQ-API-0001/ })
    expect(reqBtn).toHaveClass('is-git-changed')
    expect(within(reqBtn).getByText('Changed')).toBeInTheDocument()
    expect(
      within(reqBtn).getByText('.spurolabe/attachments/REQ-API-0001/spec.md'),
    ).toBeInTheDocument()

    const testBtn = within(treeSection).getByRole('button', { name: /test_task_crud/ })
    expect(testBtn).toHaveClass('is-git-changed')
    expect(within(testBtn).getByText('Changed')).toBeInTheDocument()

    // Switching to What-If mode removes Git-changed highlights.
    fireEvent.click(screen.getByRole('button', { name: 'What-If Simulation' }))
    const whatIfTree = screen
      .getByRole('heading', { name: 'Direct Impact Tree' })
      .closest('section')!
    expect(whatIfTree.querySelectorAll('.is-git-changed')).toHaveLength(0)
  })

  // @req REQ-UI-0001
  // @req REQ-MOD-0015
  it('renders Ext-B model constraints and verification cases in Summary, Verification tab, and Inspector', () => {
    const sample = createSampleIR()
    sample.summary.counts.fail = 1
    sample.summary.counts.unlinked = 0
    sample.summary.overall_status = 'fail'
    sample.requirements[2] = {
      ...sample.requirements[2],
      constraints: [
        'checkLimit : MaxRetriesBound { in count = w.maxRetries; } [in count : Integer; count <= 5]',
      ],
      model_check_status: 'unresolved',
      model_verifications: [
        {
          case_qname: 'TaskApp::checkLatencyPass',
          verdict: 'pass',
          engine: 'run',
          strength: 'observed',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 72,
            column: 5,
            end_line: 74,
            end_column: 6,
          },
        },
        {
          case_qname: 'TaskApp::checkLatencyFail',
          verdict: 'fail',
          engine: 'run',
          strength: 'observed',
          location: {
            file: '.spurolabe/model/system.sysml',
            line: 76,
            column: 5,
            end_line: 78,
            end_column: 6,
          },
        },
      ],
      overall_status: 'fail',
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    // SummaryView should recognize unresolved constraints / failing model verifications as model issues.
    expect(
      screen.getByText('Fix failing test or model constraint for REQ-UI-0002'),
    ).toBeInTheDocument()

    // Verification tab should display the Model Constraints & Verifications table (REQ-API-0001 + REQ-UI-0002).
    fireEvent.click(screen.getByRole('tab', { name: 'Verification' }))
    expect(screen.getByText('Model Constraints & Verifications (2)')).toBeInTheDocument()
    expect(screen.getByText('Unresolved')).toBeInTheDocument()
    expect(screen.getByText('checkLatencyFail')).toBeInTheDocument()
    expect(screen.getByText('checkLatencyPass')).toBeInTheDocument()

    const modelRow = screen.getByText('checkLatencyFail').closest('tr')
    expect(modelRow).not.toBeNull()
    expect(within(modelRow!).getAllByRole('link', { name: 'Open in VS Code' })).toHaveLength(2)

    // Clicking the requirement row opens InspectorDrawer with translated status, strength, and VS Code links.
    fireEvent.click(modelRow!)
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('Model Check: Unresolved')).toBeInTheDocument()
    expect(within(drawer).getByText('TaskApp::checkLatencyFail')).toBeInTheDocument()
    expect(within(drawer).getAllByText('run · observed')).toHaveLength(2)
    expect(
      within(drawer).getAllByRole('link', { name: 'Open in VS Code' }).length,
    ).toBeGreaterThanOrEqual(3)
  })

  // @req REQ-MOD-0012
  it('renders DesignDecisions (ADR) across Summary, InspectorDrawer, and ImpactView', () => {
    const sample = createSampleIR()
    sample.provenance.git_changed_files = ['src/task_api.py']
    sample.decisions = [
      {
        adr_id: 'ADR-0001',
        title: 'Use REST over GraphQL for Task API',
        status: 'superseded',
        date: '2026-12-10',
        superseded_by: 'ADR-0002',
        linked_req_ids: ['REQ-API-0001'],
        linked_func_ids: ['FUNC-API-0001'],
        linked_uc_ids: [],
        context: 'Initial client needed simple CRUD.',
        decision: 'Start with REST endpoints.',
        consequences: 'Easy caching and tests.',
        file: '.spurolabe/docs/decisions/0001-rest-api.md',
        line: 1,
      },
      {
        adr_id: 'ADR-0002',
        title: 'Keep JSON IR Schema Deterministic',
        status: 'accepted',
        date: '2026-12-13',
        superseded_by: null,
        linked_req_ids: ['REQ-API-0001'],
        linked_func_ids: ['FUNC-API-0001'],
        linked_uc_ids: [],
        context: 'Agents require stable IR contracts.',
        decision: 'Enforce strict schema validation.',
        consequences: 'Predictable UI rendering.',
        file: '.spurolabe/docs/decisions/0002-deterministic-ir.md',
        line: 1,
      },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    // SummaryView displays Design Decisions (ADR) section and opens Inspector on click.
    expect(screen.getByText('Design Decisions (ADR)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /ADR-0001.*Use REST over GraphQL/ }))

    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('Design Decision (ADR)')).toBeInTheDocument()
    expect(within(drawer).getByText('Initial client needed simple CRUD.')).toBeInTheDocument()
    expect(within(drawer).getByText('Start with REST endpoints.')).toBeInTheDocument()
    expect(within(drawer).getByText('Easy caching and tests.')).toBeInTheDocument()
    expect(within(drawer).getByRole('link', { name: 'Open in VS Code' })).toHaveAttribute(
      'href',
      'vscode://file/workspace/task_app/.spurolabe/docs/decisions/0001-rest-api.md:1',
    )

    // Jump via superseded_by pill to ADR-0002, then jump to linked REQ-API-0001 and back.
    fireEvent.click(within(drawer).getByRole('button', { name: 'ADR-0002' }))
    expect(within(drawer).getByText('Keep JSON IR Schema Deterministic')).toBeInTheDocument()

    fireEvent.click(within(drawer).getByRole('button', { name: 'REQ-API-0001' }))
    expect(within(drawer).getByText('Design Decisions (ADR)')).toBeInTheDocument()
    expect(within(drawer).getByRole('button', { name: /ADR-0002/ })).toBeInTheDocument()

    // ImpactView shows accepted ADRs linked to impacted functions/requirements.
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))
    const impactDecisionsHeading = screen.getByText('Design Decisions (ADR) to Review')
    expect(impactDecisionsHeading).toBeInTheDocument()
    const impactDecisionsSection = impactDecisionsHeading.closest('section')!
    expect(
      within(impactDecisionsSection).getByRole('button', {
        name: /ADR-0002.*Keep JSON IR Schema Deterministic/,
      }),
    ).toBeInTheDocument()
  })

  // @req REQ-UI-0001
  // @req REQ-MOD-0005
  it('hides AI-inferred review UI when all elements are confirmed (zero-noise)', () => {
    render(<App />)

    expect(screen.queryByText(/AI Inferred \(Review\)/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Review .* AI-inferred model item/)).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
    expect(screen.queryByRole('button', { name: /AI Inferred Only/ })).not.toBeInTheDocument()
    expect(screen.queryByText('AI Inferred')).not.toBeInTheDocument()

    fireEvent.click(screen.getByText('REQ-API-0001'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(
      within(drawer).queryByText('AI-Inferred Draft — Awaiting Human Review'),
    ).not.toBeInTheDocument()
  })

  // @req REQ-UI-0001
  // @req REQ-MOD-0005
  it('surfaces AI-inferred review badges, aggregated Summary action, filter toggle, and Inspector source link', () => {
    const sample = createSampleIR()
    sample.requirements[2] = {
      ...sample.requirements[2],
      review_status: 'inferred',
      inferred_source: 'src/task_api.py:12',
    }
    sample.functions[1] = {
      ...sample.functions[1],
      review_status: 'inferred',
      inferred_source: 'src/web_client.tsx',
    }
    sample.architecture.nodes[0] = {
      ...sample.architecture.nodes[0],
      review_status: 'inferred',
      inferred_source: 'src/web_client.tsx',
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    // Summary shows hero chip, single aggregated P2 Next Action, and component badge.
    expect(screen.getByRole('button', { name: 'AI Inferred (Review): 3' })).toBeInTheDocument()
    const nextActionBtn = screen.getByRole('button', {
      name: /Review 3 AI-inferred model item\(s\)/,
    })
    expect(nextActionBtn).toBeInTheDocument()
    expect(screen.getByText('AI Inferred: 3')).toBeInTheDocument()

    // Clicking the aggregated Next Action jumps to Requirements with AI Inferred Only active.
    fireEvent.click(nextActionBtn)
    expect(screen.getByRole('tab', { name: 'Requirements' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    const filterToggle = screen.getByRole('button', { name: 'AI Inferred Only (1)' })
    expect(filterToggle).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('REQ-UI-0002')).toBeInTheDocument()
    expect(screen.queryByText('REQ-API-0001')).not.toBeInTheDocument()

    // Inspecting the inferred requirement shows the review banner with VS Code links.
    fireEvent.click(screen.getByText('REQ-UI-0002'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(
      within(drawer).getByText('AI-Inferred Draft — Awaiting Human Review'),
    ).toBeInTheDocument()
    expect(within(drawer).getByText('src/task_api.py:12')).toBeInTheDocument()
    const links = within(drawer).getAllByRole('link', { name: 'Open in VS Code' })
    expect(
      links.some(
        (a) => a.getAttribute('href') === 'vscode://file/workspace/task_app/src/task_api.py:12',
      ),
    ).toBe(true)
    expect(
      links.some(
        (a) =>
          a.getAttribute('href') ===
          'vscode://file/workspace/task_app/.spurolabe/model/system.sysml:60',
      ),
    ).toBe(true)
  })

  // @req REQ-MOD-0013
  it('renders Activity Flows sub-tab with layout toggle and inspects decision/action nodes', () => {
    const sample = createSampleIR()
    sample.activities = [
      {
        id: 'TaskApp::TaskPipeline',
        qname: 'TaskApp::TaskPipeline',
        name: 'TaskPipeline',
        description: 'End-to-end task flow',
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: null,
        mermaid: null,
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 20,
          column: 5,
          end_line: null,
          end_column: null,
        },
        nodes: [
          {
            id: 'n_start',
            qname: 'TaskApp::TaskPipeline::start',
            name: 'start',
            node_kind: 'start',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
          {
            id: 'n_api',
            qname: 'TaskApp::apiService::handleCrud',
            name: 'handleCrud',
            node_kind: 'action',
            func_id: 'FUNC-API-0001',
            owner_component_id: 'TaskApp::taskSystem::apiService',
            allocated_req_ids: ['REQ-API-0001'],
            status: 'pass',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 22,
              column: 9,
              end_line: null,
              end_column: null,
            },
          },
          {
            id: 'n_decide',
            qname: 'TaskApp::TaskPipeline::cacheCheck',
            name: 'cacheCheck',
            node_kind: 'decision',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 24,
              column: 9,
              end_line: null,
              end_column: null,
            },
          },
          {
            id: 'n_ui',
            qname: 'TaskApp::webClient::renderList',
            name: 'renderList',
            node_kind: 'action',
            func_id: 'FUNC-UI-0002',
            owner_component_id: 'TaskApp::taskSystem::webClient',
            allocated_req_ids: ['REQ-UI-0002'],
            status: 'unlinked',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 26,
              column: 9,
              end_line: null,
              end_column: null,
            },
          },
        ],
        edges: [
          {
            id: 'e0',
            from_node_id: 'n_start',
            to_node_id: 'n_api',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
          {
            id: 'e1',
            from_node_id: 'n_api',
            to_node_id: 'n_decide',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
          {
            id: 'e2',
            from_node_id: 'n_decide',
            to_node_id: 'n_ui',
            edge_kind: 'control',
            guard: 'fresh',
            item_label: null,
            location: null,
          },
          {
            id: 'e3',
            from_node_id: 'n_api',
            to_node_id: 'n_ui',
            edge_kind: 'flow',
            guard: null,
            item_label: 'TaskListPayload',
            location: null,
          },
        ],
      },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))
    const activitiesSubTab = screen.getByRole('button', { name: 'Activity Flows (1)' })
    fireEvent.click(activitiesSubTab)

    expect(screen.getByText('End-to-end task flow')).toBeInTheDocument()
    expect(screen.getByText('4 nodes')).toBeInTheDocument()
    expect(screen.getByText('4 edges')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'TB' })).toBeInTheDocument()
    expect(screen.getByText('handleCrud')).toBeInTheDocument()
    expect(screen.getByText('cacheCheck')).toBeInTheDocument()

    // Clicking the layout direction toggle switches cleanly to vertical layout.
    fireEvent.click(screen.getByRole('button', { name: 'TB' }))

    // Clicking a FUNC-backed action node opens the Feature Inspector.
    fireEvent.click(screen.getByText('handleCrud'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('FUNC-API-0001')).toBeInTheDocument()
    expect(within(drawer).getByText('TaskPipeline')).toBeInTheDocument()

    // Clicking a decision node opens the Activity Node Inspector with incoming/outgoing pills.
    fireEvent.click(screen.getByText('cacheCheck'))
    expect(within(drawer).getByText(/Activity Node · Decision/)).toBeInTheDocument()
    expect(within(drawer).getByRole('button', { name: /← handleCrud/ })).toBeInTheDocument()
    expect(
      within(drawer).getByRole('button', { name: /→ renderList \(\[fresh\]\)/ }),
    ).toBeInTheDocument()
  })

  // @req REQ-UI-0001
  it('renders component feature cards in a 2-row layout with full wrapped title and selection', () => {
    const sample = createSampleIR()
    const longTitle = 'コンポーネント構成の長い日本語見出しを折り返して全文表示する処理'
    sample.functions[0].title = longTitle
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))

    // React Flow keeps unmeasured nodes visibility:hidden in jsdom, so query by text
    // rather than accessible role (matching the Activity Flows test pattern above).
    const titleEl = screen.getByText(longTitle)
    expect(titleEl).toHaveClass('feature-title')

    const featureBtn = titleEl.closest('button')
    expect(featureBtn).not.toBeNull()
    expect(featureBtn).toHaveClass('feature-pill')
    expect(featureBtn).toHaveAttribute('title', longTitle)

    const head = featureBtn?.querySelector('.feature-pill-head')
    expect(head).not.toBeNull()
    expect(within(head as HTMLElement).getByText('FUNC-API-0001')).toHaveClass('feature-id')
    expect(head?.contains(titleEl)).toBe(false)

    // Clicking the pill still selects the feature and opens it in the Inspector.
    fireEvent.click(featureBtn as HTMLButtonElement)
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('FUNC-API-0001')).toBeInTheDocument()
    expect(within(drawer).getByText(longTitle)).toBeInTheDocument()
  })

  // @req REQ-UI-0002
  it('renders compacted Changed Files tree with status badges, VS Code links, and expand toggles', () => {
    const sample = createSampleIR()
    sample.provenance.git_changed_files = [
      '.spurolabe/model/system.sysml',
      'src/task_api.py',
      'tests/test_task_api.py',
      'frontend/src/index.css',
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))

    const changedRegion = screen.getByRole('region', { name: 'Changed Files' })
    expect(within(changedRegion).getByText('.spurolabe/model/')).toBeInTheDocument()
    expect(within(changedRegion).getByText('frontend/src/')).toBeInTheDocument()
    expect(within(changedRegion).getByText('Model')).toBeInTheDocument()
    expect(within(changedRegion).getByText('Impl')).toBeInTheDocument()
    expect(within(changedRegion).getByText('Test')).toBeInTheDocument()
    expect(within(changedRegion).getByText('Manual')).toBeInTheDocument()
    expect(within(changedRegion).getAllByRole('link', { name: 'Open in VS Code' })).toHaveLength(4)

    // Collapse a single folder, then collapse all folders and expand all back.
    fireEvent.click(within(changedRegion).getByRole('button', { name: /^src\// }))
    expect(within(changedRegion).queryByText('task_api.py')).not.toBeInTheDocument()
    expect(within(changedRegion).getByText('system.sysml')).toBeInTheDocument()

    fireEvent.click(within(changedRegion).getByRole('button', { name: 'Collapse All' }))
    expect(within(changedRegion).queryByText('system.sysml')).not.toBeInTheDocument()
    expect(within(changedRegion).getByRole('button', { name: 'Expand All' })).toBeInTheDocument()

    fireEvent.click(within(changedRegion).getByRole('button', { name: 'Expand All' }))
    expect(within(changedRegion).getByText('task_api.py')).toBeInTheDocument()
    expect(within(changedRegion).getByText('system.sysml')).toBeInTheDocument()
  })

  // @req REQ-UI-0002
  it('auto-collapses Changed Files tree when more than 8 files changed and expands on demand', () => {
    const sample = createSampleIR()
    sample.provenance.git_changed_files = Array.from(
      { length: 9 },
      (_, idx) => `docs/guide-${idx + 1}.md`,
    )
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))

    const changedRegion = screen.getByRole('region', { name: 'Changed Files' })
    const expandBtn = within(changedRegion).getByRole('button', { name: 'Expand (9)' })
    expect(expandBtn).toHaveAttribute('aria-expanded', 'false')
    expect(
      within(changedRegion).queryByRole('button', { name: 'Manual Only (9)' }),
    ).not.toBeInTheDocument()
    expect(within(changedRegion).queryByText('guide-1.md')).not.toBeInTheDocument()

    // Expanding reveals the file list and the Manual Only filter button.
    fireEvent.click(expandBtn)
    const collapseBtn = within(changedRegion).getByRole('button', { name: 'Collapse' })
    expect(collapseBtn).toHaveAttribute('aria-expanded', 'true')
    expect(within(changedRegion).getByText('guide-1.md')).toBeInTheDocument()
    expect(within(changedRegion).getByText('guide-9.md')).toBeInTheDocument()

    const manualFilterBtn = within(changedRegion).getByRole('button', { name: 'Manual Only (9)' })
    fireEvent.click(manualFilterBtn)
    expect(manualFilterBtn).toHaveAttribute('aria-pressed', 'true')
    expect(within(changedRegion).getByText(/Not an error\./)).toBeInTheDocument()

    // Collapsing hides Manual Only again and resets the hidden filter state.
    fireEvent.click(collapseBtn)
    expect(
      within(changedRegion).queryByRole('button', { name: 'Manual Only (9)' }),
    ).not.toBeInTheDocument()
    expect(within(changedRegion).getByRole('button', { name: 'Expand (9)' })).toBeInTheDocument()
  })

  // @req REQ-UI-0001
  it('renders plain-language test outcome pills in VerificationView and localized Inspector results', () => {
    const sample = createSampleIR()
    sample.test_cases = [
      sample.test_cases[0],
      {
        test_id: 'tests/test_task_api.py::test_mixed',
        req_ids: ['REQ-API-0001'],
        file: 'tests/test_task_api.py',
        line: 25,
        symbol: 'test_mixed',
        snippet: 'def test_mixed(): pass',
        snippet_truncated: false,
        execution_status: 'executed',
        results: [
          { name: 'mixed[0]', status: 'pass', duration_ms: 2.0, message: null },
          { name: 'mixed[1]', status: 'pass', duration_ms: 3.0, message: null },
          { name: 'mixed[2]', status: 'fail', duration_ms: 4.0, message: 'boom' },
        ],
      },
      {
        test_id: 'tests/test_task_api.py::test_unrun',
        req_ids: ['REQ-UI-0002'],
        file: 'tests/test_task_api.py',
        line: 40,
        symbol: 'test_unrun',
        snippet: 'def test_unrun(): pass',
        snippet_truncated: false,
        execution_status: 'not_executed',
        results: [],
      },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Verification' }))

    expect(screen.queryByText(/1P \/ 0F \/ 0E \/ 0S/)).not.toBeInTheDocument()
    const passRow = screen.getByText('test_task_crud').closest('tr')!
    expect(within(passRow).getByText('Passed')).toBeInTheDocument()

    const mixedRow = screen.getByText('test_mixed').closest('tr')!
    expect(within(mixedRow).getByText('Failed 1')).toBeInTheDocument()
    expect(within(mixedRow).getByText('Passed 2')).toBeInTheDocument()
    expect(mixedRow.querySelector('.test-outcome-list')).toHaveAttribute(
      'title',
      expect.stringContaining('Passed: 2 / Failed: 1 / Error: 0 / Skipped: 0'),
    )

    const unrunRow = screen.getByText('test_unrun').closest('tr')!
    expect(within(unrunRow).getByText('Not Run')).toBeInTheDocument()

    // Switch to Japanese and confirm plain-language labels across table and Inspector.
    fireEvent.click(screen.getByRole('button', { name: 'Toggle language' }))
    expect(within(passRow).getByText('合格')).toBeInTheDocument()
    expect(within(mixedRow).getByText('失敗 1件')).toBeInTheDocument()
    expect(within(mixedRow).getByText('合格 2件')).toBeInTheDocument()
    expect(within(unrunRow).getByText('未実行')).toBeInTheDocument()

    fireEvent.click(passRow)
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('合格 · 5 ms')).toBeInTheDocument()
  })

  // @req REQ-MOD-0013
  // @req REQ-UI-0002
  it('renders pruned 1-hop Activity Flow impact graph with flow switcher tabs and node inspection', () => {
    const sample = createSampleIR()
    sample.provenance.git_changed_files = ['src/task_api.py']
    sample.functions.push({
      func_id: 'FUNC-BAT-0003',
      qname: 'TaskApp::Batch::archiveTask',
      title: 'archiveTask',
      description: 'Archives old tasks',
      review_status: 'confirmed',
      inferred_source: null,
      kind: 'perform action',
      owner_component_id: null,
      allocated_req_ids: [],
      impl_links: [],
      overall_status: 'pass',
      location: {
        file: '.spurolabe/model/system.sysml',
        line: 90,
        column: 5,
        end_line: null,
        end_column: null,
      },
    })
    sample.activities = [
      {
        id: 'act_main',
        qname: 'TaskApp::MainFlow',
        name: 'MainFlow',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: null,
        mermaid: null,
        location: null,
        nodes: [
          {
            id: 'm_start',
            qname: 'start',
            name: 'start',
            node_kind: 'start',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
          {
            id: 'm_api',
            qname: 'api',
            name: 'handleTaskCrud',
            node_kind: 'action',
            func_id: 'FUNC-API-0001',
            owner_component_id: 'TaskApp::taskApp::taskApi',
            allocated_req_ids: [],
            status: 'pass',
            location: null,
          },
          {
            id: 'm_decide',
            qname: 'decide',
            name: 'needsUiUpdate',
            node_kind: 'decision',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
          {
            id: 'm_ui',
            qname: 'ui',
            name: 'filterByDueDate',
            node_kind: 'action',
            func_id: 'FUNC-UI-0002',
            owner_component_id: 'TaskApp::taskApp::webClient',
            allocated_req_ids: [],
            status: 'unlinked',
            location: null,
          },
          {
            id: 'm_2hop',
            qname: 'far',
            name: 'archiveTask',
            node_kind: 'action',
            func_id: 'FUNC-BAT-0003',
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'pass',
            location: null,
          },
        ],
        edges: [
          {
            id: 'me0',
            from_node_id: 'm_start',
            to_node_id: 'm_api',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
          {
            id: 'me1',
            from_node_id: 'm_api',
            to_node_id: 'm_decide',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
          {
            id: 'me2',
            from_node_id: 'm_decide',
            to_node_id: 'm_ui',
            edge_kind: 'flow',
            guard: null,
            item_label: 'TaskList',
            location: null,
          },
          {
            id: 'me3',
            from_node_id: 'm_ui',
            to_node_id: 'm_2hop',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
        ],
      },
      {
        id: 'act_archive',
        qname: 'TaskApp::ArchiveFlow',
        name: 'ArchiveFlow',
        description: null,
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: null,
        mermaid: null,
        location: null,
        nodes: [
          {
            id: 'ar_api',
            qname: 'api',
            name: 'handleTaskCrud',
            node_kind: 'action',
            func_id: 'FUNC-API-0001',
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'pass',
            location: null,
          },
          {
            id: 'ar_bat',
            qname: 'bat',
            name: 'archiveTask',
            node_kind: 'action',
            func_id: 'FUNC-BAT-0003',
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'pass',
            location: null,
          },
        ],
        edges: [
          {
            id: 'ae0',
            from_node_id: 'ar_api',
            to_node_id: 'ar_bat',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
        ],
      },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))

    const graphRegion = screen.getByRole('region', {
      name: 'Indirectly Affected Functions (via Activity Flows)',
    })
    // MainFlow is active: retains direct node, decision, and 1-hop neighbor; prunes start and 2-hop node.
    const flowTrigger = within(graphRegion).getByRole('button', { name: 'Select activity flow' })
    expect(flowTrigger).toHaveTextContent('MainFlow')
    expect(within(graphRegion).getByText('1 / 2')).toBeInTheDocument()
    expect(within(graphRegion).getByText('needsUiUpdate')).toBeInTheDocument()
    expect(within(graphRegion).getByText('→ Downstream (1-hop)')).toBeInTheDocument()
    expect(within(graphRegion).queryByTitle('Start')).not.toBeInTheDocument()
    expect(within(graphRegion).queryByText('archiveTask')).not.toBeInTheDocument()

    // Step with Next / Previous buttons.
    fireEvent.click(within(graphRegion).getByRole('button', { name: 'Next' }))
    expect(flowTrigger).toHaveTextContent('ArchiveFlow')
    expect(within(graphRegion).getByText('2 / 2')).toBeInTheDocument()
    expect(within(graphRegion).getByText('archiveTask')).toBeInTheDocument()

    fireEvent.click(within(graphRegion).getByRole('button', { name: 'Previous' }))
    expect(flowTrigger).toHaveTextContent('MainFlow')
    expect(within(graphRegion).getByText('1 / 2')).toBeInTheDocument()

    // Open searchable dropdown, filter for Archive, and select ArchiveFlow.
    fireEvent.click(flowTrigger)
    fireEvent.change(within(graphRegion).getByPlaceholderText('Search activity flows...'), {
      target: { value: 'Archive' },
    })
    expect(within(graphRegion).queryByRole('option', { name: /MainFlow/ })).not.toBeInTheDocument()
    fireEvent.click(within(graphRegion).getByRole('option', { name: /ArchiveFlow/ }))
    expect(within(graphRegion).getByText('archiveTask')).toBeInTheDocument()

    // Clicking a node in the pruned subgraph opens the Feature Inspector and highlights it.
    const archiveNodeTitle = within(graphRegion).getByText('archiveTask')
    fireEvent.click(archiveNodeTitle)
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('FUNC-BAT-0003')).toBeInTheDocument()
    expect(archiveNodeTitle.closest('.activity-node-action')).toHaveClass('is-selected')

    // Clicking the direct node moves the highlight to the direct node.
    const directNodeTitle = within(graphRegion).getByText('handleTaskCrud')
    fireEvent.click(directNodeTitle)
    expect(directNodeTitle.closest('.activity-node-action')).toHaveClass('is-selected')
    expect(archiveNodeTitle.closest('.activity-node-action')).not.toHaveClass('is-selected')
  })

  // @req REQ-UI-0001
  // @req REQ-MOD-0013
  it('switches multiple Activity Flows and State Machines via searchable DiagramPicker with prev/next', () => {
    const sample = createSampleIR()
    sample.activities = [
      {
        id: 'act_1',
        qname: 'TaskApp::IngestFlow',
        name: 'IngestFlow',
        description: 'Ingests tasks',
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: null,
        mermaid: null,
        location: null,
        nodes: [
          {
            id: 'i1',
            qname: 'n1',
            name: 'ingestStep',
            node_kind: 'action',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
        ],
        edges: [],
      },
      {
        id: 'act_2',
        qname: 'TaskApp::ExportFlow',
        name: 'ExportFlow',
        description: 'Exports snapshots',
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: null,
        mermaid: null,
        location: null,
        nodes: [
          {
            id: 'e1',
            qname: 'n2',
            name: 'exportStep',
            node_kind: 'action',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
        ],
        edges: [],
      },
    ]
    sample.behaviors = [
      {
        id: 'beh_1',
        qname: 'TaskApp::TaskStateMachine',
        kind: 'state def',
        func_id: null,
        owner_component_id: null,
        states: [
          {
            id: 's1',
            qname: 'TaskApp::TaskStateMachine::draft',
            name: 'draft',
            func_id: null,
            is_initial: true,
            parent_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 100,
              column: 5,
              end_line: null,
              end_column: null,
            },
          },
        ],
        transitions: [],
        mermaid: null,
      },
      {
        id: 'beh_2',
        qname: 'TaskApp::SyncStateMachine',
        kind: 'state def',
        func_id: null,
        owner_component_id: null,
        states: [
          {
            id: 's2',
            qname: 'TaskApp::SyncStateMachine::idle',
            name: 'idle',
            func_id: null,
            is_initial: true,
            parent_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: {
              file: '.spurolabe/model/system.sysml',
              line: 110,
              column: 5,
              end_line: null,
              end_column: null,
            },
          },
        ],
        transitions: [],
        mermaid: null,
      },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))

    // Activity Flows: searchable picker + Next button.
    fireEvent.click(screen.getByRole('button', { name: 'Activity Flows (2)' }))
    const actTrigger = screen.getByRole('button', { name: 'Select activity flow' })
    expect(actTrigger).toHaveTextContent('IngestFlow')
    expect(screen.getByText('ingestStep')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(actTrigger).toHaveTextContent('ExportFlow')
    expect(screen.getByText('exportStep')).toBeInTheDocument()

    // Search back to IngestFlow via popover.
    fireEvent.click(actTrigger)
    fireEvent.change(screen.getByPlaceholderText('Search activity flows...'), {
      target: { value: 'Ingest' },
    })
    fireEvent.click(screen.getByRole('option', { name: /IngestFlow/ }))
    expect(screen.getByText('ingestStep')).toBeInTheDocument()

    // State Machines: dropdown selection + Previous / Next wrapping.
    fireEvent.click(screen.getByRole('button', { name: 'State Machines (2)' }))
    const behTrigger = screen.getByRole('button', { name: 'Select state machine' })
    expect(behTrigger).toHaveTextContent('TaskStateMachine')
    expect(screen.getByText('draft')).toBeInTheDocument()

    fireEvent.click(behTrigger)
    fireEvent.change(screen.getByPlaceholderText('Search state machines...'), {
      target: { value: 'Sync' },
    })
    fireEvent.click(screen.getByRole('option', { name: /SyncStateMachine/ }))
    expect(screen.getByText('idle')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Previous' }))
    expect(behTrigger).toHaveTextContent('TaskStateMachine')
    expect(screen.getByText('draft')).toBeInTheDocument()
  })

  // @req REQ-MOD-0006
  it('shows attachment badge in RequirementsView and offline note in snapshot InspectorDrawer', () => {
    const sample = createSampleIR()
    const targetReq = sample.requirements.find((r) => r.req_id === 'REQ-API-0001')!
    targetReq.attachments = [
      {
        path: '.spurolabe/attachments/REQ-API-0001/design.md',
        name: 'design.md',
        label: 'API Design Memo',
        kind: 'markdown',
        media_type: 'text/markdown',
        size_bytes: 512,
        exists: true,
      },
      {
        path: '.spurolabe/attachments/REQ-API-0001/missing.json',
        name: 'missing.json',
        label: 'Missing Sample',
        kind: 'json',
        media_type: 'application/json',
        size_bytes: null,
        exists: false,
      },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))

    const reqRow = screen.getByText('REQ-API-0001').closest('tr')!
    expect(within(reqRow).getByTitle('2 attachment(s)')).toHaveTextContent('2')

    fireEvent.click(reqRow)
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('Attachments (2)')).toBeInTheDocument()
    expect(within(drawer).getByText('API Design Memo')).toBeInTheDocument()
    expect(within(drawer).getByText('Missing Sample')).toBeInTheDocument()
    expect(within(drawer).getByText('Missing')).toBeInTheDocument()
    expect(
      within(drawer).getByText(/Attachment contents are not bundled into offline HTML snapshots/),
    ).toBeInTheDocument()
    expect(within(drawer).queryByRole('button', { name: 'Preview' })).not.toBeInTheDocument()
  })

  // @req REQ-MOD-0006
  it('supports live inline Markdown rendered/raw toggle, JSON pretty-print, and image preview', async () => {
    const sample = createSampleIR()
    const targetReq = sample.requirements.find((r) => r.req_id === 'REQ-API-0001')!
    targetReq.attachments = [
      {
        path: '.spurolabe/attachments/REQ-API-0001/design.md',
        name: 'design.md',
        label: 'API Design Memo',
        kind: 'markdown',
        media_type: 'text/markdown',
        size_bytes: 256,
        exists: true,
      },
      {
        path: '.spurolabe/attachments/REQ-API-0001/sample.json',
        name: 'sample.json',
        label: 'Payload Sample',
        kind: 'json',
        media_type: 'application/json',
        size_bytes: 64,
        exists: true,
      },
      {
        path: '.spurolabe/attachments/REQ-API-0001/mock.png',
        name: 'mock.png',
        label: 'UI Wireframe',
        kind: 'image',
        media_type: 'image/png',
        size_bytes: 2048,
        exists: true,
      },
    ]

    window.__SPUROLABE_IR__ = undefined
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/ir') {
        return new Response(JSON.stringify(sample), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url.includes('design.md')) {
        return new Response(
          JSON.stringify({
            path: '.spurolabe/attachments/REQ-API-0001/design.md',
            name: 'design.md',
            kind: 'markdown',
            media_type: 'text/markdown',
            size_bytes: 256,
            truncated: false,
            content: '# Endpoint Notes\n\nIncludes **validation** rules.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.includes('sample.json')) {
        return new Response(
          JSON.stringify({
            path: '.spurolabe/attachments/REQ-API-0001/sample.json',
            name: 'sample.json',
            kind: 'json',
            media_type: 'application/json',
            size_bytes: 64,
            truncated: false,
            content: '{"id":1,"ok":true}',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('not found', { status: 404 })
    })
    vi.stubGlobal('fetch', fetchMock)

    try {
      render(<App />)
      await screen.findByRole('tab', { name: 'Requirements' })
      fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
      fireEvent.click(screen.getByText('REQ-API-0001').closest('tr')!)

      const drawer = screen.getByRole('complementary', { name: 'Inspector' })
      const mdCard = within(drawer).getByText('API Design Memo').closest('li')!
      fireEvent.click(within(mdCard).getByRole('button', { name: 'Preview' }))

      await waitFor(() => {
        expect(
          within(mdCard).getByRole('heading', { level: 1, name: 'Endpoint Notes' }),
        ).toBeInTheDocument()
      })
      expect(within(mdCard).getByText('validation').tagName).toBe('STRONG')

      // Switch Markdown preview to raw text and back.
      fireEvent.click(within(mdCard).getByRole('button', { name: 'Raw' }))
      expect(within(mdCard).getByText(/# Endpoint Notes/)).toBeInTheDocument()
      fireEvent.click(within(mdCard).getByRole('button', { name: 'Rendered' }))
      expect(
        within(mdCard).getByRole('heading', { level: 1, name: 'Endpoint Notes' }),
      ).toBeInTheDocument()

      // Expand JSON attachment and confirm pretty-printing.
      const jsonCard = within(drawer).getByText('Payload Sample').closest('li')!
      fireEvent.click(within(jsonCard).getByRole('button', { name: 'Preview' }))
      await waitFor(() => {
        const jsonCode = jsonCard.querySelector('pre.attachment-code-pre code')
        expect(jsonCode).toHaveClass('hljs', 'language-json')
        expect(jsonCode).toHaveTextContent(/"id": 1/)
      })

      // Expand image attachment and confirm safe local stream URL.
      const imgCard = within(drawer).getByText('UI Wireframe').closest('li')!
      fireEvent.click(within(imgCard).getByRole('button', { name: 'Preview' }))
      const imgEl = within(imgCard).getByRole('img', { name: 'UI Wireframe' })
      expect(imgEl).toHaveAttribute(
        'src',
        `/api/attachments?path=${encodeURIComponent('.spurolabe/attachments/REQ-API-0001/mock.png')}`,
      )
    } finally {
      vi.unstubAllGlobals()
    }
  })

  // @req REQ-UI-0001
  it('switches target editor from header popover, updates deep links, and persists selection', () => {
    render(<App />)

    fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
    fireEvent.click(screen.getByText('REQ-API-0001').closest('tr')!)

    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(
      within(drawer)
        .getAllByRole('link', { name: 'Open in VS Code' })
        .some(
          (a) => a.getAttribute('href') === 'vscode://file/workspace/task_app/src/task_api.py:12',
        ),
    ).toBe(true)

    // Open header editor menu and choose Cursor.
    fireEvent.click(screen.getByRole('button', { name: /Editor link settings: VS Code/i }))
    const dialog = screen.getByRole('dialog', { name: 'Editor Link Settings' })
    fireEvent.change(within(dialog).getByLabelText('Editor'), { target: { value: 'cursor' } })

    expect(
      within(drawer)
        .getAllByRole('link', { name: 'Open in Cursor' })
        .some(
          (a) => a.getAttribute('href') === 'cursor://file/workspace/task_app/src/task_api.py:12',
        ),
    ).toBe(true)
    expect(JSON.parse(window.localStorage.getItem('spurolabe.editorLink') ?? '{}')).toEqual({
      editor: 'cursor',
      remoteMode: 'auto',
      wslDistro: '',
    })
  })

  // @req REQ-UI-0001
  it('auto-detects WSL2 distro from /api/health in live mode and supports switching to Local', async () => {
    const sample = createSampleIR()
    sample.workspace_root = '/home/dev/task_app'
    window.__SPUROLABE_IR__ = undefined
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/health') {
        return new Response(
          JSON.stringify({
            status: 'ok',
            version: '0.1.0',
            workspace_root: '/home/dev/task_app',
            wsl_distro: 'Ubuntu-24.04',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url === '/api/ir') {
        return new Response(JSON.stringify(sample), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response('not found', { status: 404 })
    })
    vi.stubGlobal('fetch', fetchMock)

    try {
      render(<App />)
      await screen.findByRole('tab', { name: 'Requirements' })
      await waitFor(() => {
        expect(screen.getByRole('button', { name: /VS Code \(WSL\)/i })).toBeInTheDocument()
      })

      fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
      fireEvent.click(screen.getByText('REQ-API-0001').closest('tr')!)

      const drawer = screen.getByRole('complementary', { name: 'Inspector' })
      expect(
        within(drawer)
          .getAllByRole('link', { name: 'Open in VS Code' })
          .some(
            (a) =>
              a.getAttribute('href') ===
              'vscode://vscode-remote/wsl+Ubuntu-24.04/home/dev/task_app/src/task_api.py:12',
          ),
      ).toBe(true)

      // Switch editor to Cursor -> keeps WSL2 remote prefix automatically.
      fireEvent.click(screen.getByRole('button', { name: /VS Code \(WSL\)/i }))
      const dialog = screen.getByRole('dialog', { name: 'Editor Link Settings' })
      fireEvent.change(within(dialog).getByLabelText('Editor'), { target: { value: 'cursor' } })

      expect(
        within(drawer)
          .getAllByRole('link', { name: 'Open in Cursor' })
          .some(
            (a) =>
              a.getAttribute('href') ===
              'cursor://vscode-remote/wsl+Ubuntu-24.04/home/dev/task_app/src/task_api.py:12',
          ),
      ).toBe(true)

      // Switch mode explicitly to Local -> reverts to cursor://file/... even in WSL2.
      fireEvent.click(within(dialog).getByRole('button', { name: 'Local' }))
      expect(
        within(drawer)
          .getAllByRole('link', { name: 'Open in Cursor' })
          .some(
            (a) => a.getAttribute('href') === 'cursor://file/home/dev/task_app/src/task_api.py:12',
          ),
      ).toBe(true)
    } finally {
      vi.unstubAllGlobals()
    }
  })

  // @req REQ-UI-0001
  it('toggles, auto-opens, dismisses with Escape, and resizes the docked Inspector drawer', () => {
    const origInnerWidth = window.innerWidth
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1280 })
    try {
      render(<App />)

      const openRailBtn = screen.getByRole('button', { name: 'Open Inspector' })
      expect(openRailBtn).toHaveAttribute('aria-expanded', 'false')
      expect(screen.queryByRole('complementary', { name: 'Inspector' })).not.toBeInTheDocument()

      // Selecting a Next Action auto-opens the Inspector with the requirement details.
      fireEvent.click(
        screen.getByRole('button', { name: /Add @req verification test for REQ-UI-0002/ }),
      )
      expect(screen.queryByRole('button', { name: 'Open Inspector' })).not.toBeInTheDocument()
      let drawer = screen.getByRole('complementary', { name: 'Inspector' })
      expect(within(drawer).getByText('REQ-UI-0002')).toBeInTheDocument()

      // Close button collapses back to the right rail while preserving selection; clicking rail re-opens it.
      fireEvent.click(within(drawer).getByRole('button', { name: 'Close Inspector' }))
      const reopenRailBtn = screen.getByRole('button', { name: 'Open Inspector' })
      expect(reopenRailBtn).toHaveAttribute('aria-expanded', 'false')
      expect(reopenRailBtn.querySelector('.inspector-toggle-dot')).toBeInTheDocument()
      expect(screen.queryByRole('complementary', { name: 'Inspector' })).not.toBeInTheDocument()

      fireEvent.click(reopenRailBtn)
      expect(screen.queryByRole('button', { name: 'Open Inspector' })).not.toBeInTheDocument()
      drawer = screen.getByRole('complementary', { name: 'Inspector' })
      expect(within(drawer).getByText('REQ-UI-0002')).toBeInTheDocument()

      // Dragging the separator resizes the pane and persists width in localStorage.
      const workspace = screen.getByRole('main')
      const resizer = screen.getByRole('separator', {
        name: 'Resize Inspector panel (double-click to reset)',
      })
      expect(workspace).toHaveStyle({ '--inspector-width': '420px' })

      fireEvent.pointerDown(resizer, { button: 0, clientX: 860 })
      fireEvent.pointerMove(window, { clientX: 760 })
      fireEvent.pointerUp(window)
      expect(workspace).toHaveStyle({ '--inspector-width': '520px' })
      expect(window.localStorage.getItem('spurolabe.inspectorWidth')).toBe('520')

      // Keyboard ArrowLeft / ArrowRight adjust width.
      fireEvent.keyDown(resizer, { key: 'ArrowLeft' })
      expect(workspace).toHaveStyle({ '--inspector-width': '544px' })
      fireEvent.keyDown(resizer, { key: 'ArrowRight' })
      expect(workspace).toHaveStyle({ '--inspector-width': '520px' })

      // Double-click resets width to default 420px.
      fireEvent.doubleClick(resizer)
      expect(workspace).toHaveStyle({ '--inspector-width': '420px' })
      expect(window.localStorage.getItem('spurolabe.inspectorWidth')).toBe('420')

      // Pressing Escape dismisses the open Inspector back to the right rail.
      fireEvent.keyDown(window, { key: 'Escape' })
      expect(screen.getByRole('button', { name: 'Open Inspector' })).toHaveAttribute(
        'aria-expanded',
        'false',
      )
      expect(screen.queryByRole('complementary', { name: 'Inspector' })).not.toBeInTheDocument()
    } finally {
      Object.defineProperty(window, 'innerWidth', { configurable: true, value: origInnerWidth })
    }
  })

  // @req REQ-UI-0001
  it('surfaces actionable OpenSysML HTTP 503 detail message in live error banner', async () => {
    window.__SPUROLABE_IR__ = undefined
    const detail =
      'Failed to start the OpenSysML engine (sysml-grpc): offline\nHint: Set OPENSYSML_BINARY=/path/to/sysml-grpc.'
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/ir') {
        return new Response(JSON.stringify({ detail }), {
          status: 503,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      return new Response('not found', { status: 404 })
    })
    vi.stubGlobal('fetch', fetchMock)

    try {
      render(<App />)
      await waitFor(() => {
        expect(screen.getByText(/OPENSYSML_BINARY=\/path\/to\/sysml-grpc/)).toBeInTheDocument()
      })
      expect(screen.getByText(/Failed to start the OpenSysML engine/)).toBeInTheDocument()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  // @req REQ-UI-0001
  it('supports collapsing snippets in Snapshot mode without showing full-block fetch', () => {
    const sample = createSampleIR()
    sample.requirements[1] = {
      ...sample.requirements[1],
      impl_links: [
        {
          ...sample.requirements[1].impl_links[0],
          snippet: 'def handle_task_crud():\n    return 1',
          snippet_truncated: true,
        },
      ],
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
    fireEvent.click(screen.getByText('REQ-API-0001'))

    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('Truncated (2 lines)')).toBeInTheDocument()
    expect(
      within(drawer).queryByRole('button', { name: 'Show full block' }),
    ).not.toBeInTheDocument()

    const collapseButtons = within(drawer).getAllByRole('button', { name: 'Collapse' })
    expect(collapseButtons.length).toBeGreaterThanOrEqual(1)
    fireEvent.click(collapseButtons[0])
    expect(within(drawer).getByRole('button', { name: 'Expand' })).toHaveAttribute(
      'aria-expanded',
      'false',
    )
    fireEvent.click(within(drawer).getByRole('button', { name: 'Expand' }))
    expect(within(drawer).getAllByRole('button', { name: 'Collapse' })[0]).toHaveAttribute(
      'aria-expanded',
      'true',
    )
  })

  // @req REQ-UI-0001
  it('fetches and toggles full code block via /api/source in Live mode', async () => {
    const sample = createSampleIR()
    sample.requirements[1] = {
      ...sample.requirements[1],
      impl_links: [
        {
          ...sample.requirements[1].impl_links[0],
          snippet: 'def handle_task_crud():\n    step_0 = 0',
          snippet_truncated: true,
        },
      ],
    }
    window.__SPUROLABE_IR__ = undefined

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/ir') {
        return new Response(JSON.stringify(sample), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      }
      if (url === '/api/health') {
        return new Response(
          JSON.stringify({
            status: 'ok',
            version: '0.1.0',
            workspace_root: sample.workspace_root,
            wsl_distro: null,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      if (url.startsWith('/api/source?')) {
        return new Response(
          JSON.stringify({
            file: 'src/task_api.py',
            line: 12,
            end_line: 60,
            total_lines: 49,
            truncated: false,
            content: 'def handle_task_crud():\n    step_0 = 0\n    step_48 = 48',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      return new Response('not found', { status: 404 })
    })
    vi.stubGlobal('fetch', fetchMock)

    try {
      render(<App />)
      await waitFor(() => {
        expect(screen.getByRole('tab', { name: 'Requirements' })).toBeInTheDocument()
      })
      fireEvent.click(screen.getByRole('tab', { name: 'Requirements' }))
      fireEvent.click(screen.getByText('REQ-API-0001'))

      const drawer = screen.getByRole('complementary', { name: 'Inspector' })
      const showFullBtn = within(drawer).getByRole('button', { name: 'Show full block' })
      fireEvent.click(showFullBtn)

      await waitFor(() => {
        expect(within(drawer).getByText('49 lines')).toBeInTheDocument()
      })
      expect(within(drawer).getByText(/step_48/)).toBeInTheDocument()
      expect(fetchMock).toHaveBeenCalledWith('/api/source?path=src%2Ftask_api.py&line=12')

      const showPreviewBtn = within(drawer).getByRole('button', { name: 'Show preview' })
      fireEvent.click(showPreviewBtn)
      expect(within(drawer).getByText('Truncated (2 lines)')).toBeInTheDocument()
      expect(within(drawer).queryByText(/step_48/)).not.toBeInTheDocument()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  // @req REQ-MOD-0016
  it('localizes model text, shows stale banner & summary card, excludes info from alerts, and supports bilingual search', async () => {
    const sample = createSampleIR()
    sample.diagnostics.push({
      severity: 'info',
      source: 'locale_scanner',
      code: 'L1_MISSING_TRANSLATION',
      message: '[ja] Missing requirement translation: REQ-UI-0002',
      location: {
        file: '.spurolabe/locales/ja.yaml',
        line: 1,
        column: null,
        end_line: null,
        end_column: null,
      },
    })
    sample.localization = {
      base_language: 'en',
      locales: {
        ja: {
          file: '.spurolabe/locales/ja.yaml',
          stats: {
            total: 4,
            translated: 3,
            missing: 1,
            stale: 1,
            orphan: 0,
          },
          requirements: {
            'REQ-API-0001': {
              title: 'タスクCRUD API',
              description: 'タスク作成・更新 API（旧訳）',
              stale: true,
            },
          },
          functions: {
            'FUNC-API-0001': {
              title: 'タスクCRUD処理',
              description: 'REST エンドポイント',
              stale: false,
            },
          },
          components: {
            'TaskApp::taskApp::taskApi': {
              name: 'タスクAPI',
              description: 'バックエンド API',
              stale: false,
            },
          },
          activities: {},
          behaviors: {},
        },
      },
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    // Header alert count ignores info-level locale diagnostics (1 warning + 1 orphan = 2).
    const header = screen.getByRole('banner')
    expect(within(header).getByRole('button', { name: /2/ })).toHaveTextContent('2')
    // Summary view renders the Model Localization status card.
    expect(screen.getByText('Model Localization')).toBeInTheDocument()
    expect(screen.getByText('3 / 4 translated (75%)')).toBeInTheDocument()

    // Toggle UI & model language to Japanese.
    fireEvent.click(screen.getByRole('button', { name: 'Toggle language' }))
    expect(screen.getByText('モデル多言語翻訳')).toBeInTheDocument()

    // Switch to Requirements tab: localized title + stale badge, untranslated item falls back to English.
    fireEvent.click(screen.getByRole('tab', { name: '要件一覧' }))
    expect(screen.getByText('タスクCRUD API')).toBeInTheDocument()
    expect(screen.getByText('原文更新あり')).toBeInTheDocument()
    expect(screen.getByText('dueDateFilterUi')).toBeInTheDocument()

    // Bilingual search matches base English title even while viewing Japanese.
    const searchInput = screen.getByRole('searchbox')
    fireEvent.change(searchInput, { target: { value: 'taskCrudApi' } })
    expect(screen.getByText('タスクCRUD API')).toBeInTheDocument()
    expect(screen.queryByText('dueDateFilterUi')).not.toBeInTheDocument()

    // Open Inspector for stale requirement and confirm base-language original text banner appears.
    fireEvent.click(screen.getByText('REQ-API-0001'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('原文が更新されています（en）')).toBeInTheDocument()
    expect(within(drawer).getByText('taskCrudApi')).toBeInTheDocument()
    expect(within(drawer).getByText('CRUD API creates tasks')).toBeInTheDocument()
  })

  // @req REQ-MOD-0016
  it('localizes ADR summary cards and inspector prose with stale banner and fallback', () => {
    const sample = createSampleIR()
    sample.decisions = [
      {
        adr_id: 'ADR-0001',
        title: 'Keep single layer',
        status: 'accepted',
        date: '2026-12-11',
        superseded_by: null,
        linked_req_ids: ['REQ-API-0001'],
        linked_func_ids: ['FUNC-API-0001'],
        linked_uc_ids: [],
        context: 'Multi-layer models add noise.',
        decision: 'Unify Feature and Function.',
        consequences: '- Positive: compact model.',
        file: '.spurolabe/docs/decisions/0001-keep-single-layer.md',
        line: 1,
      },
      {
        adr_id: 'ADR-0002',
        title: 'Use YAML frontmatter',
        status: 'accepted',
        date: '2026-12-13',
        superseded_by: null,
        linked_req_ids: [],
        linked_func_ids: [],
        linked_uc_ids: [],
        context: 'Preserve design rationale.',
        decision: 'Store ADRs as Markdown.',
        consequences: '- Positive: readable diffs.',
        file: '.spurolabe/docs/decisions/0002-use-yaml.md',
        line: 1,
      },
    ]
    sample.localization = {
      base_language: 'en',
      locales: {
        ja: {
          file: '.spurolabe/locales/ja.yaml',
          stats: {
            total: 2,
            translated: 1,
            missing: 1,
            stale: 1,
            orphan: 0,
          },
          requirements: {},
          functions: {},
          components: {},
          activities: {},
          behaviors: {},
          decisions: {
            'ADR-0001': {
              title: '1 層に統合する',
              context: '多層モデルは冗長になる。',
              decision: 'Feature と Function を統合する。',
              consequences: '- 良い点: コンパクト。',
              stale: true,
            },
          },
        },
      },
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Toggle language' }))

    // Translated ADR-0001 and untranslated fallback ADR-0002 appear on SummaryView.
    expect(screen.getByText('1 層に統合する')).toBeInTheDocument()
    expect(screen.getByText('Use YAML frontmatter')).toBeInTheDocument()

    // Opening ADR-0001 shows localized prose plus stale banner with original English text.
    fireEvent.click(screen.getByText('1 層に統合する'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('多層モデルは冗長になる。')).toBeInTheDocument()
    expect(within(drawer).getByText('Feature と Function を統合する。')).toBeInTheDocument()
    expect(within(drawer).getByText('原文が更新されています（en）')).toBeInTheDocument()
    expect(within(drawer).getByText('Keep single layer')).toBeInTheDocument()
  })

  // @req REQ-MOD-0017
  it('renders code attribution KPI, baseline diff, filters, audited ignores, and Live-only source preview', async () => {
    const sample = createSampleIR()
    sample.diagnostics = [
      {
        severity: 'warning',
        source: 'code_attribution',
        code: 'U2_UNMODELED_ENTRYPOINT',
        message: 'Unmodeled entrypoint shadow_cmd',
        location: {
          file: 'src/cli.py',
          line: 12,
          column: null,
          end_line: null,
          end_column: null,
        },
      },
    ]
    sample.code_attribution = {
      policy: { mode: 'reachability', scope: 'all', enforcement: 'warn' },
      metrics: {
        total_files: 3,
        modeled_files: 2,
        unmodeled_files: 1,
        ignored_files: 0,
        total_executable_symbols: 10,
        direct_symbols: 2,
        lexical_symbols: 2,
        transitive_symbols: 4,
        ignored_symbols: 1,
        unmodeled_symbols: 2,
        unmodeled_entrypoints: 1,
        attribution_ratio: 0.8,
      },
      findings: [
        {
          finding_id: 'src/cli.py::shadow_cmd',
          code: 'U2_UNMODELED_ENTRYPOINT',
          kind: 'entrypoint',
          file: 'src/cli.py',
          line: 12,
          end_line: 16,
          symbol: 'shadow_cmd',
          visibility: 'public',
          language: 'python',
          is_changed_in_git: true,
          dynamic_coverage: null,
        },
        {
          finding_id: 'src/stray.py::<file>',
          code: 'U1_UNMODELED_FILE',
          kind: 'file',
          file: 'src/stray.py',
          line: 1,
          end_line: 8,
          symbol: null,
          visibility: 'public',
          language: 'python',
          is_changed_in_git: false,
          dynamic_coverage: null,
        },
      ],
      ignored: [
        {
          file: 'src/fmt.py',
          line: 5,
          symbol: 'debug_fmt',
          scope: 'symbol',
          reason: 'Pure display formatting helper',
        },
      ],
      file_func_map: {},
      dynamic_coverage: { enabled: false, report_paths: [], summary: null },
    }
    sample.diff = {
      baseline_generated_at: '2026-12-09T10:00:00+09:00',
      summary_delta: {
        leaf_requirements_total: 0,
        pass: 0,
        warn: 0,
        fail: 0,
        unlinked: 0,
      },
      requirements: { added: [], removed: [], modified: [] },
      vv_transitions: { regressions: [], improvements: [] },
      functions: { added: [], removed: [] },
      use_cases: { added: [], removed: [], modified: [] },
      test_cases: { added: [], removed: [] },
      architecture: {
        added_nodes: [],
        removed_nodes: [],
        added_connections: [],
        removed_connections: [],
      },
      behaviors: {
        added_states: [],
        removed_states: [],
        added_transitions: [],
        removed_transitions: [],
      },
      code_attribution: {
        added_unmodeled: ['src/stray.py::<file>'],
        resolved_unmodeled: [],
        added_ignored: ['src/fmt.py::debug_fmt'],
        removed_ignored: [],
        attribution_ratio_delta: -0.1,
      },
    }

    // 1. Live mode: KPI card jumps to Verification attribution section and Preview fetches /api/source.
    delete window.__SPUROLABE_IR__
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('/api/ir')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(sample),
        })
      }
      if (url.includes('/api/health')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve({ status: 'ok', wsl_distro: null }),
        })
      }
      if (url.includes('/api/source')) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              file: 'src/cli.py',
              line: 12,
              end_line: 13,
              total_lines: 2,
              truncated: false,
              content: 'def shadow_cmd():\n    return 42',
            }),
        })
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`))
    })
    vi.stubGlobal('fetch', fetchMock)

    const { unmount } = render(<App />)
    await screen.findByText('Code Tracking')
    expect(screen.getByText('80%')).toBeInTheDocument()
    expect(screen.getByText('Code Tracking Changes')).toBeInTheDocument()
    expect(screen.getByText('+ src/stray.py::<file>')).toBeInTheDocument()
    expect(screen.getByText('+ src/fmt.py::debug_fmt')).toBeInTheDocument()

    // Clicking the attribution KPI navigates to Verification tab & Code Tracking section.
    fireEvent.click(screen.getByRole('button', { name: /Code Tracking/i }))
    expect(await screen.findByText('Code Tracking & Untracked Code')).toBeInTheDocument()
    expect(screen.getByText('Pure display formatting helper')).toBeInTheDocument()
    // Raw U1-U4 codes are moved to tooltips rather than visible badge text.
    expect(screen.queryByText('U2_UNMODELED_ENTRYPOINT')).not.toBeInTheDocument()
    const entryBadge = screen.getByText('Untracked Entrypoint').closest('.attr-kind-badge')!
    expect(entryBadge).toHaveAttribute('title', expect.stringContaining('U2_UNMODELED_ENTRYPOINT'))
    expect(entryBadge.querySelector('svg.attr-kind-icon')).toBeInTheDocument()
    const fileBadge = screen.getByText('Untracked File').closest('.attr-kind-badge')!
    expect(fileBadge).toHaveAttribute('title', expect.stringContaining('U1_UNMODELED_FILE'))
    expect(fileBadge.querySelector('svg.attr-kind-icon')).toBeInTheDocument()
    // Filter buttons display Set B icons alongside labels.
    expect(
      screen.getByRole('button', { name: 'Entrypoints (1)' }).querySelector('svg.attr-kind-icon'),
    ).toBeInTheDocument()
    // U2 is deduplicated from generic Diagnostics (shows 0).
    expect(screen.getByRole('heading', { name: 'Diagnostics (0)' })).toBeInTheDocument()

    // Filter to Git Changed Only.
    fireEvent.click(screen.getByRole('button', { name: 'Git Changed Only (1)' }))
    expect(screen.getByText('shadow_cmd')).toBeInTheDocument()
    expect(screen.queryByText('src/stray.py')).not.toBeInTheDocument()

    // Click Live source preview button -> calls /api/source and renders highlighted code.
    fireEvent.click(screen.getByRole('button', { name: 'Preview code' }))
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/source'))
    })
    await waitFor(() => {
      const pre = document.querySelector('.attr-preview-box pre')
      expect(pre?.textContent).toContain('def shadow_cmd():')
    })

    unmount()
    vi.unstubAllGlobals()

    // 2. Snapshot mode: metadata + audited ignores shown, Preview code button hidden.
    window.__SPUROLABE_IR__ = sample
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: /Code Tracking/i }))
    expect(screen.getByText('Code Tracking & Untracked Code')).toBeInTheDocument()
    expect(screen.getByText('Pure display formatting helper')).toBeInTheDocument()
    expect(
      screen.getByText(/Source code preview is unavailable in offline HTML snapshots/i),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Preview code' })).not.toBeInTheDocument()
  })

  // @req REQ-MOD-0017
  it('renders dynamic coverage KPI, baseline uncovered diff, U4 filter, trace pills, and U1-U3 coverage badges', () => {
    const sample = createSampleIR()
    sample.diagnostics = []
    sample.orphan_code_links = []
    sample.code_attribution = {
      policy: {
        mode: 'reachability',
        scope: 'all',
        enforcement: 'warn',
        coverage_enforcement: 'warn',
      },
      metrics: {
        total_files: 2,
        modeled_files: 1,
        unmodeled_files: 1,
        ignored_files: 0,
        total_executable_symbols: 4,
        direct_symbols: 2,
        lexical_symbols: 0,
        transitive_symbols: 1,
        ignored_symbols: 0,
        unmodeled_symbols: 1,
        unmodeled_entrypoints: 0,
        attribution_ratio: 0.75,
      },
      findings: [
        {
          finding_id: 'src/task_api.py::active_stray',
          code: 'U3_UNMODELED_FUNCTION',
          kind: 'function',
          file: 'src/task_api.py',
          line: 40,
          end_line: 44,
          symbol: 'active_stray',
          visibility: 'public',
          language: 'python',
          is_changed_in_git: false,
          dynamic_coverage: {
            status: 'covered',
            hit_lines: 2,
            total_lines: 3,
            reaching_func_ids: [],
            linked_req_ids: [],
          },
        },
        {
          finding_id: 'src/task_api.py::cold_handler::uncovered',
          code: 'U4_UNCOVERED_BEHAVIOR',
          kind: 'uncovered_behavior',
          file: 'src/task_api.py',
          line: 50,
          end_line: 55,
          symbol: 'cold_handler',
          visibility: 'public',
          language: 'python',
          is_changed_in_git: false,
          dynamic_coverage: {
            status: 'uncovered',
            hit_lines: 0,
            total_lines: 4,
            reaching_func_ids: ['FUNC-API-0001'],
            linked_req_ids: ['REQ-API-0001'],
          },
        },
      ],
      ignored: [],
      file_func_map: { 'src/task_api.py': ['FUNC-API-0001'] },
      dynamic_coverage: {
        enabled: true,
        report_paths: ['.spurolabe/reports/coverage/coverage.xml'],
        summary: {
          lines_total: 20,
          lines_covered: 15,
          line_rate: 0.75,
          uncovered_attributed_symbols: 1,
        },
      },
    }
    sample.diff = {
      baseline_generated_at: '2026-12-09T10:00:00+09:00',
      summary_delta: {
        leaf_requirements_total: 0,
        pass: 0,
        warn: 0,
        fail: 0,
        unlinked: 0,
      },
      requirements: { added: [], removed: [], modified: [] },
      vv_transitions: { regressions: [], improvements: [] },
      functions: { added: [], removed: [] },
      use_cases: { added: [], removed: [], modified: [] },
      test_cases: { added: [], removed: [] },
      architecture: {
        added_nodes: [],
        removed_nodes: [],
        added_connections: [],
        removed_connections: [],
      },
      behaviors: {
        added_states: [],
        removed_states: [],
        added_transitions: [],
        removed_transitions: [],
      },
      code_attribution: {
        added_unmodeled: [],
        resolved_unmodeled: [],
        added_uncovered: ['src/task_api.py::cold_handler::uncovered'],
        resolved_uncovered: [],
        added_ignored: [],
        removed_ignored: [],
        attribution_ratio_delta: 0,
        line_rate_delta: -0.1,
      },
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    const coverageCard = screen.getByRole('button', { name: /Line Coverage/i })
    expect(within(coverageCard).getByText('75%')).toBeInTheDocument()
    expect(within(coverageCard).getByText('15 / 20 lines covered')).toBeInTheDocument()
    expect(within(coverageCard).getByText('1 uncovered functions')).toBeInTheDocument()
    const codeTrackingCard = screen.getByRole('button', { name: /Code Tracking/i })
    expect(within(codeTrackingCard).queryByText(/lines covered/i)).not.toBeInTheDocument()
    expect(screen.getByText('+ src/task_api.py::cold_handler::uncovered')).toBeInTheDocument()
    expect(screen.getByText('Line Coverage -10.0%')).toBeInTheDocument()

    // Clicking the Line Coverage card jumps directly to Verification with Uncovered pre-filtered.
    fireEvent.click(coverageCard)
    expect(screen.getByRole('button', { name: 'Uncovered (1)' })).toHaveClass('is-active')
    expect(screen.getByText('cold_handler')).toBeInTheDocument()
    expect(screen.queryByText('active_stray')).not.toBeInTheDocument()

    // Returning to Summary and clicking Code Tracking clears the filter and shows all findings.
    fireEvent.click(screen.getByRole('tab', { name: 'Summary' }))
    fireEvent.click(screen.getByRole('button', { name: /Code Tracking/i }))
    expect(screen.getByText('Line coverage: 75% (15/20 lines)')).toBeInTheDocument()
    expect(screen.getByText('Executed (2/3 lines)')).toBeInTheDocument()
    expect(screen.getByText('0 / 4 lines')).toBeInTheDocument()
    expect(screen.queryByText('U3_UNMODELED_FUNCTION')).not.toBeInTheDocument()
    expect(screen.queryByText('U4_UNCOVERED_BEHAVIOR')).not.toBeInTheDocument()
    const fnBadge = screen.getByText('Untracked Function').closest('.attr-kind-badge')!
    expect(fnBadge).toHaveAttribute('title', expect.stringContaining('U3_UNMODELED_FUNCTION'))
    expect(fnBadge.querySelector('svg.attr-kind-icon')).toBeInTheDocument()
    const covBadge = screen.getByText('Uncovered').closest('.attr-kind-badge')!
    expect(covBadge).toHaveAttribute('title', expect.stringContaining('U4_UNCOVERED_BEHAVIOR'))
    expect(covBadge.querySelector('svg.attr-kind-icon')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Uncovered (1)' }).querySelector('svg.attr-kind-icon'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Uncovered (1)' }))
    expect(screen.getByText('cold_handler')).toBeInTheDocument()
    expect(screen.queryByText('active_stray')).not.toBeInTheDocument()

    // Clicking the linked REQ pill inside the attribution section opens REQ-API-0001 in the Inspector Drawer.
    const attrSection = document.getElementById('code-attribution-section')!
    fireEvent.click(within(attrSection).getByRole('button', { name: 'REQ-API-0001' }))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('REQ-API-0001')).toBeInTheDocument()
  })

  // @req REQ-UI-0003
  it('supports Files reverse-lookup tab with filters, directory selection, Hierarchy/Flat toggle, and file jump', () => {
    const sample = createSampleIR()
    sample.workspace_files = [
      { path: 'src/task_api.py', role: 'impl', ignore_reason: null },
      { path: 'src/unlinked_helper.py', role: 'impl', ignore_reason: null },
      { path: 'src/__init__.py', role: 'impl', ignore_reason: 'config' },
      { path: 'src/types.py', role: 'impl', ignore_reason: 'no_executable_symbols' },
      { path: 'src/styles.css', role: 'asset', ignore_reason: null },
      { path: 'tests/test_task_api.py', role: 'test', ignore_reason: null },
    ]
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Files' }))

    const sidebar = screen.getByLabelText('Workspace file tree')
    expect(within(sidebar).queryByText('.spurolabe/')).not.toBeInTheDocument()
    expect(
      within(sidebar).queryByRole('button', { name: /^system\.sysml/ }),
    ).not.toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /^task_api\.py/ })).toBeInTheDocument()
    expect(
      within(sidebar).getByRole('button', { name: /^unlinked_helper\.py/ }),
    ).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /^__init__\.py/ })).toBeInTheDocument()

    // Non-code asset renders without role or status badges in the tree.
    const assetBtn = within(sidebar).getByRole('button', { name: /^styles\.css/ })
    expect(assetBtn).toHaveClass('is-asset')
    expect(assetBtn.querySelector('.files-role-chip')).not.toBeInTheDocument()
    expect(assetBtn.querySelector('.files-status-badge')).not.toBeInTheDocument()

    // Clicking an asset shows non-code notice and hides KPI strip & Connected Traceability.
    fireEvent.click(assetBtn)
    const detail = document.querySelector('.files-detail') as HTMLElement
    expect(
      within(detail).getByText(
        'Non-code / static asset file; excluded from automatic code tracking.',
      ),
    ).toBeInTheDocument()
    expect(within(detail).queryByText('Connected Traceability')).not.toBeInTheDocument()

    // Clicking a non-executable impl file explains why it is ignored.
    fireEvent.click(within(sidebar).getByRole('button', { name: /^types\.py/ }))
    expect(
      within(detail).getByText(
        'No executable symbols (functions, methods, etc.) found; excluded from code tracking.',
      ),
    ).toBeInTheDocument()

    // Directory ratio excludes ignored files and assets (1 tracked / 2 trackable = 1/2).
    const srcDirBtn = within(sidebar).getByRole('button', { name: /src\// })
    expect(within(srcDirBtn).getByText('1/2')).toBeInTheDocument()

    // Directory chevron toggle collapses/expands independently of directory selection.
    const srcChevron = within(sidebar).getByRole('button', { name: 'src' })
    expect(srcChevron).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(srcChevron)
    expect(srcChevron).toHaveAttribute('aria-expanded', 'false')
    expect(within(sidebar).queryByRole('button', { name: /^task_api\.py/ })).not.toBeInTheDocument()
    fireEvent.click(srcChevron)
    expect(srcChevron).toHaveAttribute('aria-expanded', 'true')

    // Selecting the directory itself aggregates breakdown and lists untracked files.
    fireEvent.click(srcDirBtn)
    expect(within(detail).getByText('Directory Breakdown')).toBeInTheDocument()
    expect(within(detail).getByText('Untracked Files (1)')).toBeInTheDocument()
    expect(within(detail).getByText('Assets (1)')).toBeInTheDocument()
    expect(within(detail).getByText('Direct (1)')).toHaveAttribute(
      'title',
      expect.stringContaining('Directly tracked via @func / @req tags'),
    )
    expect(within(detail).getByText('Untracked (1)')).toHaveAttribute(
      'title',
      expect.stringContaining('Not tracked by any @func / @req tag'),
    )

    // Toggle between Hierarchy and Flat views.
    expect(screen.getByRole('button', { name: 'Hierarchy' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Flat' }))
    expect(screen.getByRole('button', { name: 'Flat' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('Functions (1)')).toBeInTheDocument()

    // Filter to Unlinked status via compact select dropdown and verify only unlinked_helper.py remains.
    const statusSelect = within(sidebar).getByLabelText('Status') as HTMLSelectElement
    fireEvent.change(statusSelect, { target: { value: 'unlinked' } })
    expect(
      within(sidebar).getByRole('button', { name: /^unlinked_helper\.py/ }),
    ).toBeInTheDocument()
    expect(within(sidebar).queryByRole('button', { name: /^task_api\.py/ })).not.toBeInTheDocument()

    // Jumping to a linked test file clears the filter, selects the test file, and shows reverse links.
    fireEvent.click(within(detail).getByRole('button', { name: 'Select file' }))
    expect(statusSelect.value).toBe('all')
    expect(within(detail).getByText('tests/test_task_api.py')).toBeInTheDocument()
    expect(within(sidebar).getByRole('button', { name: /^task_api\.py/ })).toBeInTheDocument()

    // Clicking a linked requirement opens InspectorDrawer.
    fireEvent.click(within(detail).getAllByRole('button', { name: 'REQ-API-0001' })[0])
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('REQ-API-0001')).toBeInTheDocument()

    // Resize the file tree sidebar via keyboard and double-click reset, persisting to localStorage.
    const filesView = document.querySelector('.files-view') as HTMLElement
    const resizer = screen.getByRole('separator', { name: 'Resize file tree sidebar' })
    expect(resizer).toHaveAttribute('aria-valuenow', '340')
    fireEvent.keyDown(resizer, { key: 'ArrowRight' })
    expect(resizer).toHaveAttribute('aria-valuenow', '364')
    expect(filesView.style.getPropertyValue('--files-sidebar-width')).toBe('364px')
    expect(window.localStorage.getItem('spurolabe.filesSidebarWidth')).toBe('364')
    fireEvent.keyDown(resizer, { key: 'ArrowLeft', shiftKey: true })
    expect(resizer).toHaveAttribute('aria-valuenow', '300')
    fireEvent.doubleClick(resizer)
    expect(resizer).toHaveAttribute('aria-valuenow', '340')
    expect(window.localStorage.getItem('spurolabe.filesSidebarWidth')).toBe('340')
  })

  // @req REQ-UI-0003
  it('shows Partial badge for tracked impl files with unmodeled findings and excludes them from directory numerator', () => {
    const sample = createSampleIR()
    sample.workspace_files = [
      { path: 'src/task_api.py', role: 'impl', ignore_reason: null },
      { path: 'tests/test_task_api.py', role: 'test', ignore_reason: null },
    ]
    sample.code_attribution = {
      policy: { mode: 'reachability', scope: 'all', enforcement: 'warn' },
      metrics: {
        total_files: 1,
        modeled_files: 1,
        unmodeled_files: 0,
        ignored_files: 0,
        total_executable_symbols: 2,
        direct_symbols: 1,
        lexical_symbols: 0,
        transitive_symbols: 0,
        ignored_symbols: 0,
        unmodeled_symbols: 1,
        unmodeled_entrypoints: 0,
        attribution_ratio: 0.5,
      },
      findings: [
        {
          finding_id: 'src/task_api.py::stray_helper',
          code: 'U3_UNMODELED_FUNCTION',
          kind: 'function',
          file: 'src/task_api.py',
          line: 20,
          end_line: 25,
          symbol: 'stray_helper',
          visibility: 'public',
          language: 'python',
          is_changed_in_git: false,
          dynamic_coverage: null,
        },
      ],
      ignored: [],
      file_func_map: { 'src/task_api.py': ['FUNC-API-0001'] },
      dynamic_coverage: { enabled: false, report_paths: [], summary: null },
    }
    window.__SPUROLABE_IR__ = sample

    render(<App />)
    fireEvent.click(screen.getByRole('tab', { name: 'Files' }))

    const sidebar = screen.getByLabelText('Workspace file tree')
    const fileBtn = within(sidebar).getByRole('button', { name: /^task_api\.py/ })
    expect(within(fileBtn).getByText('Partial')).toBeInTheDocument()

    // Directory ratio keeps partial in denominator (0/1).
    const srcDirBtn = within(sidebar).getByRole('button', { name: /src\// })
    expect(within(srcDirBtn).getByText('0/1')).toBeInTheDocument()

    fireEvent.click(srcDirBtn)
    const detail = document.querySelector('.files-detail') as HTMLElement
    expect(within(detail).getByText('Partially Tracked Files (1)')).toBeInTheDocument()
  })

  // @req REQ-MOD-0014
  it('renders UseCase diagram/list, actor filtering, Inspector, Summary KPI, Diff, Impact, and ja localization', () => {
    const sample = createSampleIR()
    sample.summary.counts.use_cases_total = 2
    sample.actors = [
      {
        id: 'TaskApp::Developer',
        qname: 'TaskApp::Developer',
        name: 'Developer',
        description: 'Software engineer managing tasks.',
        use_case_ids: ['UC-API-0001', 'UC-UI-0001'],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 5,
          column: 5,
          end_line: 7,
          end_column: 6,
        },
      },
      {
        id: 'TaskApp::Scheduler',
        qname: 'TaskApp::Scheduler',
        name: 'Scheduler',
        description: 'Automated background scheduler.',
        use_case_ids: ['UC-API-0001'],
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 8,
          column: 5,
          end_line: 10,
          end_column: 6,
        },
      },
    ]
    sample.activities = [
      {
        id: 'TaskApp::ManageTasksFlow',
        qname: 'TaskApp::ManageTasksFlow',
        name: 'ManageTasksFlow',
        description: 'Task creation and update workflow.',
        review_status: 'confirmed',
        inferred_source: null,
        owner_component_id: 'TaskApp::taskApp::taskApi',
        nodes: [
          {
            id: 'TaskApp::ManageTasksFlow::start',
            qname: 'TaskApp::ManageTasksFlow::start',
            name: 'start',
            node_kind: 'start',
            func_id: null,
            owner_component_id: null,
            allocated_req_ids: [],
            status: 'none',
            location: null,
          },
          {
            id: 'TaskApp::ManageTasksFlow::handle',
            qname: 'TaskApp::ManageTasksFlow::handle',
            name: 'handleTaskCrud',
            node_kind: 'action',
            func_id: 'FUNC-API-0001',
            owner_component_id: 'TaskApp::taskApp::taskApi',
            allocated_req_ids: ['REQ-API-0001'],
            status: 'pass',
            location: null,
          },
        ],
        edges: [
          {
            id: 'e1',
            from_node_id: 'TaskApp::ManageTasksFlow::start',
            to_node_id: 'TaskApp::ManageTasksFlow::handle',
            edge_kind: 'control',
            guard: null,
            item_label: null,
            location: null,
          },
        ],
        mermaid: null,
        location: null,
      },
    ]
    sample.use_cases = [
      {
        uc_id: 'UC-API-0001',
        qname: 'TaskApp::manageTasks',
        title: 'Manage Tasks',
        description: 'Create and update tasks via API.',
        objective: 'Keep task status accurate across teams.',
        review_status: 'confirmed',
        inferred_source: null,
        subject_id: 'TaskApp::taskApp::taskApi',
        subject_name: 'taskApi',
        actor_ids: ['TaskApp::Developer', 'TaskApp::Scheduler'],
        included_uc_ids: ['UC-UI-0001'],
        activity_ids: ['TaskApp::ManageTasksFlow'],
        allocated_req_ids: ['REQ-API-0001'],
        decision_ids: [],
        overall_status: 'unlinked',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 70,
          column: 5,
          end_line: 78,
          end_column: 6,
        },
      },
      {
        uc_id: 'UC-UI-0001',
        qname: 'TaskApp::filterTasks',
        title: 'Filter Tasks',
        description: 'Narrow visible tasks by due date.',
        objective: 'Focus on urgent deadlines.',
        review_status: 'inferred',
        inferred_source: 'docs/ui.md',
        subject_id: 'TaskApp::taskApp::webClient',
        subject_name: 'webClient',
        actor_ids: ['TaskApp::Developer'],
        included_uc_ids: [],
        activity_ids: [],
        allocated_req_ids: ['REQ-UI-0002'],
        decision_ids: [],
        overall_status: 'unlinked',
        location: {
          file: '.spurolabe/model/system.sysml',
          line: 80,
          column: 5,
          end_line: 86,
          end_column: 6,
        },
      },
    ]
    sample.diff = {
      baseline_generated_at: '2026-12-09T10:00:00+09:00',
      summary_delta: { leaf_requirements_total: 0, pass: 0, warn: 0, fail: 0, unlinked: 0 },
      requirements: { added: [], removed: [], modified: [] },
      vv_transitions: { regressions: [], improvements: [] },
      functions: { added: [], removed: [] },
      use_cases: {
        added: ['UC-UI-0001'],
        removed: [],
        modified: [{ uc_id: 'UC-API-0001', changed_fields: ['objective'], before: {}, after: {} }],
      },
      test_cases: { added: [], removed: [] },
      architecture: {
        added_nodes: [],
        removed_nodes: [],
        added_connections: [],
        removed_connections: [],
      },
      behaviors: {
        added_states: [],
        removed_states: [],
        added_transitions: [],
        removed_transitions: [],
      },
    }
    sample.localization = {
      base_language: 'en',
      locales: {
        ja: {
          file: '.spurolabe/locales/ja.yaml',
          stats: { total: 4, translated: 2, missing: 2, stale: 0, orphan: 0 },
          requirements: {},
          functions: {},
          components: {},
          activities: {},
          behaviors: {},
          actors: {
            'TaskApp::Developer': {
              name: '開発者',
              description: 'タスクを管理するエンジニア。',
              stale: false,
            },
          },
          use_cases: {
            'UC-API-0001': {
              title: 'タスク管理',
              description: 'API 経由でタスクを作成・更新する。',
              objective: 'チーム全体のタスク状態を正確に保つ。',
              stale: false,
            },
          },
        },
      },
    }
    const ucLayoutKey = '/workspace/task_app::uc::UC-API-0001'
    saveLayoutOverrides(ucLayoutKey, {
      'actor:TaskApp::Developer': { x: 120, y: 80 },
    })
    window.__SPUROLABE_IR__ = sample

    render(<App />)

    // Summary shows Use Cases KPI card and BaselineDiffPanel UseCase delta.
    expect(screen.getByText('Use Cases +1 / -0 / ~1')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Use Cases.*2 actors/ }))

    // Lands directly on Architecture -> Use Cases subtab in per-UseCase focus Diagram mode.
    expect(screen.getByRole('button', { name: 'Use Cases (2)' })).toHaveClass('is-active')
    expect(screen.getByRole('button', { name: 'Select use case' })).toHaveTextContent(
      'UC-API-0001 · Manage Tasks',
    )
    const ucResetBtn = screen.getByRole('button', { name: 'Reset Layout' })
    expect(ucResetBtn).toBeEnabled()
    fireEvent.click(ucResetBtn)
    expect(ucResetBtn).toBeDisabled()
    expect(loadLayoutOverrides(ucLayoutKey)).toEqual({})
    clearLayoutOverrides(ucLayoutKey)
    expect(screen.getByText('Keep task status accurate across teams.')).toBeInTheDocument()
    expect(screen.getByText('Developer')).toBeInTheDocument()
    expect(screen.getByText('Scheduler')).toBeInTheDocument()
    expect(screen.getByText('Filter Tasks')).toBeInTheDocument()
    expect(screen.getByText('taskCrudApi')).toBeInTheDocument()
    expect(screen.getByText('ManageTasksFlow')).toBeInTheDocument()

    // Clicking a linked Requirement node opens InspectorDrawer for that requirement.
    fireEvent.click(screen.getByText('taskCrudApi'))
    const drawer = screen.getByRole('complementary', { name: 'Inspector' })
    expect(within(drawer).getByText('REQ-API-0001')).toBeInTheDocument()

    // Stepping to next UseCase via DiagramPicker switches the focused diagram and Inspector.
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('button', { name: 'Select use case' })).toHaveTextContent(
      'UC-UI-0001 · Filter Tasks',
    )
    expect(within(drawer).getByText('Focus on urgent deadlines.')).toBeInTheDocument()
    expect(screen.getAllByText('Focus on urgent deadlines.')).toHaveLength(2)
    expect(screen.queryByText('Scheduler')).not.toBeInTheDocument()

    // Switch to List mode, filter by Actor dropdown, search, and jump back via "View diagram".
    fireEvent.click(screen.getByRole('button', { name: 'List' }))
    const listTable = screen.getByRole('table')
    const actorSelect = screen.getByLabelText('Filter use cases by actor')
    fireEvent.change(actorSelect, { target: { value: 'TaskApp::Scheduler' } })
    expect(within(listTable).getByText('Manage Tasks')).toBeInTheDocument()
    expect(within(listTable).queryByText('Filter Tasks')).not.toBeInTheDocument()

    fireEvent.change(actorSelect, { target: { value: '' } })
    const searchInput = screen.getByPlaceholderText('Search by UC ID, title, or objective...')
    fireEvent.change(searchInput, { target: { value: 'urgent' } })
    expect(within(listTable).queryByText('Manage Tasks')).not.toBeInTheDocument()
    expect(within(listTable).getByText('Filter Tasks')).toBeInTheDocument()
    fireEvent.change(searchInput, { target: { value: '' } })

    const manageRow = screen.getByText('Manage Tasks').closest('tr')!
    fireEvent.click(within(manageRow).getByRole('button', { name: 'View diagram' }))
    expect(screen.getByRole('button', { name: 'Select use case' })).toHaveTextContent(
      'UC-API-0001 · Manage Tasks',
    )
    expect(within(drawer).getByText('Keep task status accurate across teams.')).toBeInTheDocument()
    expect(within(drawer).getByRole('button', { name: 'Developer' })).toBeInTheDocument()
    expect(within(drawer).getByRole('button', { name: /UC-UI-0001/ })).toBeInTheDocument()
    expect(within(drawer).getByRole('button', { name: /REQ-API-0001/ })).toBeInTheDocument()

    // Clicking Actor button switches Inspector to Actor view.
    fireEvent.click(within(drawer).getByRole('button', { name: 'Developer' }))
    expect(within(drawer).getByText('Software engineer managing tasks.')).toBeInTheDocument()

    // ImpactView surfaces affected Use Cases and supports Use Case What-If targets.
    fireEvent.click(screen.getByRole('tab', { name: 'Impact' }))
    fireEvent.click(screen.getByRole('button', { name: 'Use Case (2)' }))
    const targetList = screen.getByRole('listbox')
    fireEvent.click(within(targetList).getByRole('option', { name: /UC-API-0001/ }))
    expect(screen.getByText('Affected Use Cases')).toBeInTheDocument()
    expect(screen.getByText('Affected Actors:')).toBeInTheDocument()

    // Switch locale to Japanese and verify Actor/UseCase localization projection.
    fireEvent.click(screen.getByRole('button', { name: 'Toggle language' }))
    expect(within(drawer).getByText('開発者')).toBeInTheDocument()
    expect(within(drawer).getByText('タスク管理')).toBeInTheDocument()
  })
})
