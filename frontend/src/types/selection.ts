/**
 * Navigation tab and Inspector Drawer selection state types.
 */

export type DashboardTab =
  'summary' | 'impact' | 'overview' | 'requirements' | 'verification' | 'files'

export type Selection =
  | { kind: 'component'; partId: string }
  | { kind: 'feature'; funcId: string }
  | { kind: 'requirement'; reqId: string }
  | { kind: 'testCase'; testId: string }
  | { kind: 'state'; machineId: string; stateId: string }
  | { kind: 'activityNode'; activityId: string; nodeId: string }
  | { kind: 'decision'; adrId: string }
  | { kind: 'useCase'; ucId: string }
  | { kind: 'actor'; actorId: string }
