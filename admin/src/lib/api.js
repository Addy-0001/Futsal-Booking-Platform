const BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000/api'

// ponytail: tokens in localStorage. Readable by XSS, but the alternative
// (httpOnly cookies) needs a same-site proxy in front of the API. Revisit if
// we ever host the panel on a domain we do not control end to end.
const ACCESS = 'booksal.access'
const REFRESH = 'booksal.refresh'

export const tokens = {
  get access() {
    return localStorage.getItem(ACCESS)
  },
  get refresh() {
    return localStorage.getItem(REFRESH)
  },
  set({ access, refresh }) {
    if (access) localStorage.setItem(ACCESS, access)
    if (refresh) localStorage.setItem(REFRESH, refresh)
  },
  clear() {
    localStorage.removeItem(ACCESS)
    localStorage.removeItem(REFRESH)
  },
  /** An impersonation session: access only, so it expires and cannot renew. */
  setImpersonation(access) {
    localStorage.setItem(ACCESS, access)
    localStorage.removeItem(REFRESH)
  },
}

export class ApiError extends Error {
  constructor(status, data) {
    super(ApiError.readable(data))
    this.status = status
    this.data = data
    this.fields = data && typeof data === 'object' && !Array.isArray(data) ? data : {}
  }

  // DRF returns {field: [msg]} or {detail: msg} or [msg]. Surface something a
  // human can act on rather than "[object Object]".
  static readable(data) {
    if (!data) return 'Something went wrong. Try again.'
    if (typeof data === 'string') return data
    if (Array.isArray(data)) return String(data[0])
    if (data.detail) return String(data.detail)
    const first = Object.values(data)[0]
    return Array.isArray(first) ? String(first[0]) : String(first)
  }
}

// A single in-flight refresh, shared by every 401 that arrives while it runs.
// Without this, five parallel requests each burn a refresh token and rotation
// invalidates the other four.
let refreshing = null

async function refreshAccess() {
  if (!tokens.refresh) return false
  if (!refreshing) {
    refreshing = fetch(`${BASE}/auth/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: tokens.refresh }),
    })
      .then(async (r) => {
        if (!r.ok) return false
        tokens.set(await r.json())
        return true
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null
      })
  }
  return refreshing
}

export async function api(path, { method = 'GET', body, auth = true, retry = true } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (auth && tokens.access) headers.Authorization = `Bearer ${tokens.access}`

  // Omit the key entirely rather than passing undefined: a GET carrying a body
  // key is invalid per the fetch spec.
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })

  if (res.status === 401 && auth && retry && (await refreshAccess())) {
    return api(path, { method, body, auth, retry: false })
  }

  if (res.status === 204 || res.status === 205) return null

  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(res.status, data)
  return data
}
