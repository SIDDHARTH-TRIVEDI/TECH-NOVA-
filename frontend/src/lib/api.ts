import { useCallback, useEffect, useRef, useState } from 'react'

export const SIGNED_OUT = 'sentinel:signed-out'
const CHANGED = 'sentinel:changed'

export class ApiError extends Error {
  readonly status: number
  readonly fields: Record<string, string>
  constructor(status: number, message: string, fields: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

async function send(path: string, options: RequestInit = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, { credentials: 'same-origin', ...options })
  } catch (reason) {
    if (options.signal?.aborted) throw reason
    throw new ApiError(0, 'The server cannot be reached. Check that it is running, then try again.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const message = typeof body?.detail === 'string' ? body.detail : `The request failed (${response.status}). Try again.`
    if (response.status === 401 && !path.startsWith('/auth/login')) window.dispatchEvent(new Event(SIGNED_OUT))
    throw new ApiError(response.status, message, body?.fields)
  }
  return response
}

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  return (await send(path, { signal })).json()
}

/** Makes every visible view load itself again. */
export const refresh = () => void window.dispatchEvent(new Event(CHANGED))

/** Any change to data. Afterwards every visible view loads itself again. */
export async function change<T = unknown>(method: 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown, quiet = false): Promise<T> {
  const form = body instanceof FormData
  const response = await send(path, {
    method,
    body: body === undefined ? undefined : form ? body : JSON.stringify(body),
    headers: body === undefined || form ? undefined : { 'Content-Type': 'application/json' },
  })
  if (!quiet) refresh()
  return response.status === 204 ? (undefined as T) : response.json()
}

export async function download(path: string, name: string, method: 'GET' | 'POST' = 'GET'): Promise<Blob> {
  const response = await send(path, { method })
  const blob = await response.blob()
  if (method === 'POST') window.dispatchEvent(new Event(CHANGED))
  if (name) {
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
  }
  return blob
}

export function query(values: Record<string, string | number | boolean | undefined>): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) if (value !== '' && value !== undefined && value !== 0) params.set(key, String(value))
  const text = params.toString()
  return text ? `?${text}` : ''
}

interface State<T> { path: string | null; data?: T; error?: ApiError }

/** Loads data, and again after every change made on this page, or on an interval. */
export function useApi<T>(path: string | null, interval = 0) {
  const [state, setState] = useState<State<T>>({ path: null })
  const [turn, setTurn] = useState(0)
  const reload = useCallback(() => setTurn((n) => n + 1), [])

  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    get<T>(path, controller.signal).then(
      (data) => setState({ path, data }),
      (error) => {
        // Keep showing the last good data when a background refresh fails.
        if (!controller.signal.aborted) setState((old) => (old.path === path && old.data ? old : { path, error }))
      },
    )
    return () => controller.abort()
  }, [path, turn])

  useEffect(() => {
    window.addEventListener(CHANGED, reload)
    const timer = interval ? setInterval(() => document.visibilityState === 'visible' && reload(), interval) : undefined
    return () => {
      window.removeEventListener(CHANGED, reload)
      clearInterval(timer)
    }
  }, [interval, reload])

  // While a filter changes the path, the previous result stays until the next one arrives.
  const current = state.path === path
  return { data: path ? state.data : undefined, error: current ? state.error : undefined, loading: !!path && !current, reload }
}

/** Runs one action at a time and keeps its error message. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const running = useRef(false)
  const run = useCallback(async <T,>(action: () => Promise<T>): Promise<T | undefined> => {
    if (running.current) return undefined
    running.current = true
    setBusy(true)
    setError(null)
    try {
      return await action()
    } catch (reason) {
      setError(reason instanceof ApiError ? reason : new ApiError(0, 'Something went wrong on this page. Reload and try again.'))
      return undefined
    } finally {
      running.current = false
      setBusy(false)
    }
  }, [])
  return { busy, error, run, clear: useCallback(() => setError(null), []) }
}
