import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api, tokens } from '@/lib/api'

export const useAuth = defineStore('auth', () => {
  const user = ref(null)
  const ready = ref(false)
  const activeVenueId = ref(Number(localStorage.getItem('booksal.venue')) || null)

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

  async function load() {
    if (!tokens.access && !tokens.refresh) {
      ready.value = true
      return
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
