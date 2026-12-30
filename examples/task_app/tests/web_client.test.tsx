// Vitest suite verifying WebClient UI requirements.
import { describe, expect, it } from 'vitest'
import { renderReminderBanner, renderTaskBoard } from '../src/web_client'

describe('WebClient', () => {
  // @req REQ-UI-0001
  it('renders task board with status badges', () => {
    const labels = renderTaskBoard([
      { id: '1', title: 'Review IR', status: 'open', dueDate: '2026-12-31' },
    ])
    expect(labels).toEqual(['[open] Review IR (2026-12-31)'])
  })

  // @req REQ-UI-0003
  it('renders reminder delivery banner', () => {
    expect(renderReminderBanner(2)).toBe('2 reminder(s) scheduled')
    expect(renderReminderBanner(0)).toBeNull()
  })
})
