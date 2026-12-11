// Thin fetch wrapper. All calls are relative ("api/...") so the app works at any base path.

export class ApiError extends Error {
  status: number
  detail: any
  constructor(status: number, detail: any) {
    super(typeof detail === 'string' ? detail : detail?.message ?? `Request failed (${status})`)
    this.status = status
    this.detail = detail
  }
  get errors(): string[] {
    if (Array.isArray(this.detail?.errors)) return this.detail.errors
    if (Array.isArray(this.detail)) {
      return this.detail.map((e: any) => `${(e.loc ?? []).slice(1).join('.')}: ${e.msg}`)
    }
    return [this.message]
  }
}

let currentUser = localStorage.getItem('pike.user') ?? 'sam.designer'

export function setApiUser(user: string) {
  currentUser = user
  localStorage.setItem('pike.user', user)
}

export function getApiUser() {
  return currentUser
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('X-Pike-User', currentUser)
  let body = init.body
  if (init.json !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(init.json)
  }
  const res = await fetch(`api/${path.replace(/^\//, '')}`, { ...init, headers, body })
  if (res.status === 204) return undefined as T
  const type = res.headers.get('content-type') ?? ''
  const data = type.includes('application/json') ? await res.json() : await res.text()
  if (!res.ok) throw new ApiError(res.status, typeof data === 'string' ? data : data.detail ?? data)
  return data as T
}

export const get = <T = any>(path: string) => api<T>(path)
export const post = <T = any>(path: string, json?: unknown) => api<T>(path, { method: 'POST', json: json ?? {} })
export const put = <T = any>(path: string, json: unknown) => api<T>(path, { method: 'PUT', json })
export const del = <T = any>(path: string) => api<T>(path, { method: 'DELETE' })
