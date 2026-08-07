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
  const timeoutId = window.setTimeout(() => controller.abort(), 10000)

  try {
    const response = await fetch(url, {
      method,
      ...init,
      signal: controller.signal,
    })
    window.clearTimeout(timeoutId)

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
