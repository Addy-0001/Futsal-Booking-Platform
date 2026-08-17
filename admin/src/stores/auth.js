import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api, tokens } from '@/lib/api'

/** Read the impersonation claim without pulling in a JWT library. */
function claims(token) {
  try {
    return JSON.parse(atob(token.split('.')[1]))
  } catch {
    return {}
  }
}

export const useAuth = defineStore('auth', () => {
  const user = ref(null)
  const ready = ref(false)
  const activeVenueId = ref(Number(localStorage.getItem('booksal.venue')) || null)

  const impersonatedBy = ref(null)
  const memberships = computed(() => user.value?.memberships ?? [])
  const isAuthenticated = computed(() => !!user.value)
  const activeVenue = computed(
    () => memberships.value.find((m) => m.venue === activeVenueId.value) ?? memberships.value[0],
  )

  /** Can the signed-in user do `code` at the active venue? */
  function can(code) {
    if (user.value?.platform_role === 'admin') return true
    return !!activeVenue.value?.permissions.includes(code)
  }

  function setVenue(id) {
    activeVenueId.value = id
    localStorage.setItem('booksal.venue', String(id))
  }

  /** Accept a handoff token from the platform panel, once, then clean the URL. */
  function acceptImpersonation(token) {
    tokens.setImpersonation(token)
    impersonatedBy.value = claims(token).imp_by_name || 'a platform operator'
  }

  async function load() {
    if (!tokens.access && !tokens.refresh) {
      ready.value = true
      return
    }
    if (tokens.access) {
      const c = claims(tokens.access)
      impersonatedBy.value = c.imp_by ? c.imp_by_name || 'a platform operator' : null
    }
    try {
      user.value = await api('/auth/me/')
      if (!activeVenueId.value && memberships.value.length) setVenue(memberships.value[0].venue)
    } catch {
      tokens.clear()
      user.value = null
    } finally {
      ready.value = true
    }
  }

  async function login(phone, password) {
    const data = await api('/auth/login/', {
      method: 'POST',
      body: { phone, password },
      auth: false,
    })
    tokens.set(data)
    user.value = data.user
    if (memberships.value.length) setVenue(memberships.value[0].venue)
    return user.value
  }

  async function logout() {
    try {
      if (tokens.refresh) await api('/auth/logout/', { method: 'POST', body: { refresh: tokens.refresh } })
    } finally {
      tokens.clear()
      localStorage.removeItem('booksal.venue')
      user.value = null
      activeVenueId.value = null
    }
  }

  return {
    user,
    ready,
    impersonatedBy,
    acceptImpersonation,
    memberships,
    isAuthenticated,
    activeVenue,
    activeVenueId,
    can,
    setVenue,
    load,
    login,
    logout,
  }
})
