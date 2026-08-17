<script setup>
definePageMeta({ middleware: 'guest' })
useSeoMeta({
  title: 'Sign in | Booksal',
  description: 'Sign in to Booksal to manage your court bookings.',
  robots: 'noindex',
})

const { login } = useAuth()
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
    await login(phone.value, password.value)
    await navigateTo(route.query.next || '/account')
  } catch (e) {
    fieldErrors.value = e.fields || {}
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main>
    <div class="panel">
      <h1>Sign in</h1>
      <p class="sub">Your bookings, in one place.</p>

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

      <p class="alt">
        New here? <NuxtLink to="/register">Create an account</NuxtLink>
      </p>
    </div>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  display: grid;
  place-items: center;
  padding: 32px 20px;
}

.panel {
  width: 100%;
  max-width: 380px;
}

h1 {
  margin: 0;
  font-size: 28px;
  letter-spacing: -0.03em;
}

.sub {
  margin: 6px 0 26px;
  color: var(--ink-2);
  font-size: 14.5px;
}

form {
  display: grid;
  gap: 18px;
}

form :deep(.btn) {
  width: 100%;
}

.alert {
  margin: 0;
  padding: 10px 12px;
  font-size: 13.5px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.alt {
  margin-top: 22px;
  font-size: 14px;
  color: var(--ink-2);
}
</style>
