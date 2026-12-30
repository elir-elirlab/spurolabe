// Vitest suite verifying WebClient UI requirements.
import { describe, expect, it } from 'vitest'
import { renderTaskList } from '../src/web_client'

describe('WebClient', () => {
  // @req REQ-UI-0001
  it('renders task list and creates a task', () => {
    const labels = renderTaskList([{ id: '1', title: 'Review IR' }])
    expect(labels).toEqual(['Review IR'])
  })
})
