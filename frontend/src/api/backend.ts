export const DEFAULT_BACKEND = 'http://127.0.0.1:8000'

export interface StartResponse {
  ok: boolean
  message: string
}

export interface StopResponse {
  ok: boolean
  message: string
}

export interface StatusResponse {
  running: boolean
  log_line_count: number
}

export interface LogResponse {
  text: string
  line_count: number
}

export interface HealthResponse {
  status: string
  auth_required: boolean
}

export interface LoginResponse {
  token: string
  token_type: string
  expires_in: number
}

// Kept in memory only: reloading the page asks for the password again
let authToken: string | null = null
let onUnauthorized: () => void = () => {}

export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

export async function login(username: string, password: string) {
  const result = await backendRequest<LoginResponse>('POST', '/api/login', {
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (result.data) authToken = result.data.token
  return result
}

function getBaseUrl(): string {
  const envUrl = import.meta.env.VITE_BACKEND_URL?.trim()
  if (envUrl) return envUrl.replace(/\/$/, '')
  if (import.meta.env.DEV) return ''
  return DEFAULT_BACKEND
}

async function backendRequest<T>(
  method: string,
  path: string,
  init?: RequestInit,
): Promise<{ data: T | null; error: string | null }> {
  const base = getBaseUrl()
  const url = `${base}${path}`

  const controller = new AbortController()
  // Stop can take more than 10 seconds
  const timeoutId = window.setTimeout(() => controller.abort(), 20000)

  const headers = new Headers(init?.headers)
  if (authToken) headers.set('Authorization', `Bearer ${authToken}`)

  try {
    const response = await fetch(url, {
      method,
      ...init,
      headers,
      signal: controller.signal,
    })
    window.clearTimeout(timeoutId)

    if (response.status === 401 && path !== '/api/login') {
      authToken = null
      onUnauthorized()
    }

    if (!response.ok) {
      return { data: null, error: `Request failed (${response.status})` }
    }

    const data = (await response.json()) as T
    return { data, error: null }
  } catch (err) {
    window.clearTimeout(timeoutId)
    const message = err instanceof Error ? err.message : 'Unknown error'
    return { data: null, error: `Backend request failed: ${message}` }
  }
}

export async function checkHealth() {
  return backendRequest<HealthResponse>('GET', '/api/health')
}

export async function startProcessing() {
  return backendRequest<StartResponse>('POST', '/api/start')
}

export async function stopProcessing() {
  return backendRequest<StopResponse>('POST', '/api/stop')
}

export async function getStatus() {
  return backendRequest<StatusResponse>('GET', '/api/status')
}

export async function getLog() {
  return backendRequest<LogResponse>('GET', '/api/log')
}
