// Sample React component for the Spurolabe TaskApp fixture.

export interface TaskItem {
  id: string
  title: string
  dueDate?: string
}

// @func FUNC-UI-0001
export function renderTaskList(tasks: TaskItem[]): string[] {
  // Return formatted task labels for UI rendering.
  return tasks.map((task) => (task.dueDate ? `${task.title} (${task.dueDate})` : task.title))
}
