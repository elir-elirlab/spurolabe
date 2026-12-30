// Sample React UI helpers for the Spurolabe TaskApp showcase example.

export interface TaskItem {
  id: string
  title: string
  status: 'draft' | 'open' | 'in_progress' | 'completed' | 'archived'
  dueDate?: string
}

// @func FUNC-UI-0001
export function renderTaskBoard(tasks: TaskItem[]): string[] {
  return tasks.map((task) => {
    const suffix = task.dueDate ? ` (${task.dueDate})` : ''
    return `[${task.status}] ${task.title}${suffix}`
  })
}

// @func FUNC-UI-0002
export function filterByDueDate(tasks: TaskItem[], targetDueDate: string): TaskItem[] {
  return tasks.filter((task) => task.dueDate === targetDueDate)
}

// @func FUNC-UI-0003
export function renderReminderBanner(queuedCount: number): string | null {
  if (queuedCount <= 0) {
    return null
  }
  return `${queuedCount} reminder(s) scheduled`
}
