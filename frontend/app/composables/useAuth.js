// Tokens live in cookies so the server render already knows who is signed in.
// ponytail: not httpOnly, because a client-side SPA needs to read them to set
// the Authorization header. Move to a server-route proxy with httpOnly cookies
// before we handle card data.
const COOKIE = {
  sameSite: 'lax',
  secure: !import.meta.dev,
  path: '/',
  maxAge: 60 * 60 * 24 * 30,
}

export function useTokens() {
  return {
    access: useCookie('bs_access', COOKIE),
    refresh: useCookie('bs_refresh', COOKIE),
  }
}

function readable(data) {
  if (!data) return 'Something went wrong. Try again.'
  if (typeof data === 'string') return data
  if (data.detail) return String(data.detail)
  const first = Object.values(data)[0]
  return Array.isArray(first) ? String(first[0]) : String(first)
}

export function useApi() {
  const { public: cfg } = useRuntimeConfig()
  const { access, refresh } = useTokens()

  async function renew() {
    if (!refresh.value) return false
    try {
      const data = await $fetch('/auth/refresh/', {
        baseURL: cfg.apiBase,
        method: 'POST',
        body: { refresh: refresh.value },
      })
      access.value = data.access
      if (data.refresh) refresh.value = data.refresh
      return true
    } catch {
      access.value = null
      refresh.value = null
      return false
    }
  }

  return async function api(path, opts = {}) {
    const { auth = true, retry = true, ...rest } = opts
    try {
      return await $fetch(path, {
        baseURL: cfg.apiBase,
        ...rest,
        headers: {
          ...(rest.headers || {}),
          ...(auth && access.value ? { Authorization: `Bearer ${access.value}` } : {}),
        },
      })
    } catch (e) {
      if (e.statusCode === 401 && auth && retry && (await renew())) {
        return api(path, { ...opts, retry: false })
      }
      const err = new Error(readable(e.data))
      err.fields = e.data && typeof e.data === 'object' ? e.data : {}
      err.statusCode = e.statusCode
      throw err
    }
  }
}

export function useAuth() {
  const user = useState('auth.user', () => null)
  const api = useApi()
  const { access, refresh } = useTokens()

  async function fetchUser() {
    if (!access.value && !refresh.value) {
      user.value = null
      return null
    }
    try {
      user.value = await api('/auth/me/')
    } catch {
      user.value = null
    }
    return user.value
  }

  function store(data) {
    access.value = data.access
    refresh.value = data.refresh
    user.value = data.user
  }

  async function login(phone, password) {
    store(await api('/auth/login/', { method: 'POST', body: { phone, password }, auth: false }))
    return user.value
  }

  async function register(payload) {
    store(await api('/auth/register/', { method: 'POST', body: payload, auth: false }))
    return user.value
  }

  async function logout() {
    try {
      if (refresh.value) {
        await api('/auth/logout/', { method: 'POST', body: { refresh: refresh.value } })
      }
    } finally {
      access.value = null
      refresh.value = null
      user.value = null
    }
  }

  return {
    user,
    isAuthenticated: computed(() => !!user.value),
    fetchUser,
    login,
    register,
    logout,
  }
}
