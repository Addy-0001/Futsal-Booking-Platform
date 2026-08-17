import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api, tokens } from '@/lib/api'

export const useAuth = defineStore('auth', () => {
  const user = ref(null)
  const ready = ref(false)

  const isAuthenticated = computed(() => !!user.value)
  const isPlatformAdmin = computed(() =>
    ['admin', 'support'].includes(user.value?.platform_role),
  )
  // Support staff handle tickets; only admins touch money and business config.
  const canSeeRevenue = computed(() => user.value?.platform_role === 'admin')

  async function load() {
    if (!tokens.access && !tokens.refresh) {
      ready.value = true
      return
    }
    try {
      user.value = await api('/auth/me/')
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
    return user.value
  }

  async function logout() {
    try {
      if (tokens.refresh)
        await api('/auth/logout/', { method: 'POST', body: { refresh: tokens.refresh } })
    } finally {
      tokens.clear()
      user.value = null
    }
  }

  return { user, ready, isAuthenticated, isPlatformAdmin, canSeeRevenue, load, login, logout }
})
