import { describe, expect, it } from 'vitest'
import { NAV, navFor, neededFor } from './nav'

const labels = (permissions: string[]) => navFor(permissions).flatMap((group) => group.items.map((item) => item.label))

describe('navigation', () => {
  it('hides modules a role cannot use, and empty groups', () => {
    const legal = labels(['investigation.view', 'evidence.view', 'evidence.open', 'evidence.verify', 'demo.run'])
    expect(legal).toContain('Chain of Custody')
    expect(legal).not.toContain('Audit Logs')
    expect(labels([])).not.toContain('Evidence Vault')
    expect(navFor([]).every((group) => group.items.length > 0)).toBe(true)
  })
  it('finds the permission of a page, also for a single record', () => {
    expect(neededFor('/app/evidence/123')).toBe('evidence.view')
    expect(neededFor('/app/organizations')).toBe('org.manage')
    expect(neededFor('/app')).toBeUndefined()
    expect(neededFor('/app/incidents/1')).toBeUndefined()
  })
  it('has one entry per address', () => {
    const all = NAV.flatMap((group) => group.items.map((item) => item.to))
    expect(new Set(all).size).toBe(all.length)
  })
})
