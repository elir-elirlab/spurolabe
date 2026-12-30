import { beforeEach, describe, expect, it } from 'vitest'
import {
  clampInspectorWidth,
  DEFAULT_INSPECTOR_WIDTH,
  getMaxInspectorWidth,
  INSPECTOR_WIDTH_STORAGE_KEY,
  loadInspectorWidth,
  MAX_INSPECTOR_WIDTH,
  MIN_INSPECTOR_WIDTH,
  saveInspectorWidth,
} from './inspectorLayout'

describe('inspectorLayout', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  // @req REQ-UI-0001
  it('clamps inspector width to min, max, viewport ratio, and falls back on non-finite values', () => {
    expect(clampInspectorWidth(100, 1440)).toBe(MIN_INSPECTOR_WIDTH)
    expect(clampInspectorWidth(1200, 1600)).toBe(MAX_INSPECTOR_WIDTH)
    expect(getMaxInspectorWidth(1000)).toBe(650)
    expect(clampInspectorWidth(700, 1000)).toBe(650)
    expect(clampInspectorWidth(Number.NaN, 1280)).toBe(DEFAULT_INSPECTOR_WIDTH)
    expect(clampInspectorWidth(432.6, 1280)).toBe(433)
  })

  // @req REQ-UI-0001
  it('persists and loads inspector width safely from localStorage', () => {
    expect(loadInspectorWidth(1440)).toBe(DEFAULT_INSPECTOR_WIDTH)

    saveInspectorWidth(512.4)
    expect(window.localStorage.getItem(INSPECTOR_WIDTH_STORAGE_KEY)).toBe('512')
    expect(loadInspectorWidth(1440)).toBe(512)
    expect(loadInspectorWidth(700)).toBe(455)

    window.localStorage.setItem(INSPECTOR_WIDTH_STORAGE_KEY, 'not-a-number')
    expect(loadInspectorWidth(1440)).toBe(DEFAULT_INSPECTOR_WIDTH)
  })
})
