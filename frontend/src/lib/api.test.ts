import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, change, get, query } from './api'

const events: string[] = []
beforeEach(() => {
  events.length = 0
  vi.stubGlobal('window', { dispatchEvent: (event: Event) => events.push(event.type) })
})
afterEach(() => void vi.unstubAllGlobals())
const answer = (status: number, body: unknown) => vi.stubGlobal('fetch', vi.fn(async () => new Response(body === undefined ? null : JSON.stringify(body), { status })))

describe('api', () => {
  it('builds a query without empty filters', () => {
    expect(query({ state: 'Gujarat', q: '', days: 0, severity: undefined })).toBe('?state=Gujarat')
    expect(query({})).toBe('')
  })
  it('shows the message and fields the server sent', async () => {
    answer(422, { detail: 'Check the form', fields: { title: 'Too short' } })
    const error = await get('/incidents').catch((reason: unknown) => reason)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 422, message: 'Check the form', fields: { title: 'Too short' } })
  })
  it('announces an ended session, but not a wrong password', async () => {
    answer(401, { detail: 'Sign in' })
    await get('/auth/me').catch(() => null)
    expect(events).toEqual(['sentinel:signed-out'])
    await change('POST', '/auth/login', {}).catch(() => null)
    expect(events).toHaveLength(1)
  })
  it('tells every view to reload after a change', async () => {
    answer(204, undefined)
    await expect(change('DELETE', '/incidents/1')).resolves.toBeUndefined()
    expect(events).toEqual(['sentinel:changed'])
  })
  it('explains when the server is down', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('failed') }))
    await expect(get('/health')).rejects.toThrow('cannot be reached')
  })
})
