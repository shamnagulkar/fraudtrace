/**
 * The one place that talks to the backend. Adds the JWT, turns error bodies
 * ({timestamp,status,error,message,path}) into ApiError, and tells the app when the
 * analysis service is down (HTTP 503) or the login has expired (HTTP 401).
 */
export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

const TOKEN_KEY = 'fraudtrace.token'

/** sessionStorage: the token disappears when the browser tab is closed. */
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

type Listener = () => void
const unauthorizedListeners = new Set<Listener>()
const serviceListeners = new Set<(down: boolean) => void>()
export const onUnauthorized = (l: Listener) => { unauthorizedListeners.add(l); return () => { unauthorizedListeners.delete(l) } }
export const onServiceState = (l: (down: boolean) => void) => { serviceListeners.add(l); return () => { serviceListeners.delete(l) } }

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let response: Response
  try {
    response = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch {
    throw new ApiError(0, 'The FraudTrace server cannot be reached. Is the backend running (make run-backend)?')
  }
  const text = await response.text()
  const data = text ? safeJson(text) : null
  if (!response.ok) {
    const message = messageOf(data) ?? response.statusText
    if (response.status === 401 && path !== '/auth/login') unauthorizedListeners.forEach((l) => l())
    if (response.status === 503 && /analytics service/i.test(message)) serviceListeners.forEach((l) => l(true))
    throw new ApiError(response.status, message)
  }
  if (path.startsWith('/cases') || path.startsWith('/traces') || path.startsWith('/transactions')) {
    serviceListeners.forEach((l) => l(false))
  }
  return data as T
}

function messageOf(data: unknown): string | null {
  if (data && typeof data === 'object' && 'message' in data && data.message) return String(data.message)
  return null
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return { message: text }
  }
}

/** Downloads a file (e.g. a report PDF) with the JWT and hands it to the browser as a download. */
export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const token = tokenStore.get()
  const response = await fetch(`/api${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!response.ok) {
    const text = await response.text()
    throw new ApiError(response.status, messageOf(text ? safeJson(text) : null) ?? response.statusText)
  }
  const name = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? fallbackName
  const url = URL.createObjectURL(await response.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
