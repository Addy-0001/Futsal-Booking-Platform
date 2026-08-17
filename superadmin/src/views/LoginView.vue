<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import AppField from '@/components/AppField.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const router = useRouter()
const route = useRoute()

const phone = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')
const fieldErrors = ref({})

async function submit() {
  loading.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    await auth.login(phone.value, password.value)
    if (!auth.isPlatformAdmin) {
      await auth.logout()
      // Same wording whether the account exists or simply lacks the role, so
      // this page cannot be used to enumerate staff accounts.
      error.value = 'This account does not have platform access.'
      return
    }
    router.replace(route.query.next || '/')
  } catch (e) {
    fieldErrors.value = e.fields || {}
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="page">
    <div class="card">
      <header>
        <p class="mark">Booksal Platform</p>
        <h1>Staff sign in</h1>
        <p class="sub">Support, venue oversight, and platform operations.</p>
      </header>

      <form novalidate @submit.prevent="submit">
        <AppField
          v-model="phone"
          label="Mobile number"
          type="tel"
          inputmode="numeric"
          autocomplete="tel"
          placeholder="98XXXXXXXX"
          :error="fieldErrors.phone?.[0] || ''"
          required
        />
        <AppField
          v-model="password"
          label="Password"
          type="password"
          autocomplete="current-password"
          :error="fieldErrors.password?.[0] || ''"
          required
        />

        <p v-if="error" class="alert" role="alert">{{ error }}</p>

        <AppButton type="submit" :loading="loading">Sign in</AppButton>
      </form>
    </div>
  </main>
</template>

<style scoped>
.page {
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: 24px;
  background: var(--ink);
}

.card {
  width: 100%;
  max-width: 380px;
  padding: 28px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-md);
}

.mark {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--brand);
}

h1 {
  margin: 10px 0 4px;
  font-size: 22px;
  letter-spacing: -0.02em;
}

.sub {
  margin: 0 0 22px;
  font-size: 13.5px;
  color: var(--ink-2);
}

form {
  display: grid;
  gap: 16px;
}

form :deep(.btn) {
  width: 100%;
  margin-top: 4px;
}

.alert {
  margin: 0;
  padding: 9px 11px;
  font-size: 13px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}
</style>
