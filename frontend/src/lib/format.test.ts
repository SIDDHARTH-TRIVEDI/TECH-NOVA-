import { afterEach, describe, expect, it, vi } from 'vitest'
import { ago, count, defang, defangText, fileKind, formatSize, shortHash, words } from './format'

afterEach(() => void vi.useRealTimers())

describe('format', () => {
  it('writes counts with the right noun', () => {
    expect([count(0, 'task'), count(1, 'task'), count(2, 'task')]).toEqual(['0 tasks', '1 task', '2 tasks'])
  })
  it('turns keys into labels', () => {
    expect(words('data_breach')).toBe('Data breach')
    expect([fileKind('pdf'), fileKind('image')]).toEqual(['PDF', 'Image'])
  })
  it('makes harmful addresses unclickable', () => {
    expect(defang('https://bad.example/a')).toBe('hxxps://bad[.]example/a')
    expect(defang('203.0.113.45')).toBe('203[.]0[.]113[.]45')
  })
  it('keeps sentences readable while it does so', () => {
    expect(defangText('It is waiting. Go to https://pay.bad.example/a now.')).toBe('It is waiting. Go to hxxps://pay[.]bad[.]example/a now.')
  })
  it('shortens a hash but keeps both ends', () => {
    expect(shortHash('0123456789abcdef0123456789abcdef')).toBe('0123456789…abcdef')
  })
  it('formats sizes', () => {
    expect([formatSize(83), formatSize(2048), formatSize(5 * 1024 * 1024)]).toEqual(['83 bytes', '2.0 KB', '5.0 MB'])
  })
  it('describes how long ago something was', () => {
    vi.useFakeTimers({ now: new Date('2026-12-25T12:00:00Z') })
    expect(ago('2026-12-25T11:59:40Z')).toBe('just now')
    expect(ago('2026-12-25T10:00:00Z')).toMatch(/^2 hr\.? ago$/)
    expect(ago('2026-12-24T12:00:00Z')).toBe('yesterday')
  })
})
