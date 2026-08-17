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
    const user = await auth.login(phone.value, password.value)
    if (!user.memberships.length && user.platform_role !== 'admin') {
      await auth.logout()
      error.value = 'This account is not linked to a venue. Ask your owner for an invite.'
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
        <p class="mark">Booksal</p>
        <h1>Venue sign in</h1>
        <p class="sub">Manage bookings, courts, and staff for your venue.</p>
      </header>

      <form novalidate @submit.prevent="submit">
        <AppField
          v-model="phone"
          label="Mobile number"
          type="tel"
          inputmode="numeric"
          autocomplete="tel"
          placeholder="98XXXXXXXX"
          hint="Nepali mobile number registered with your venue."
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
  background: var(--surface-2);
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
