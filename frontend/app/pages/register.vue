<script setup>
definePageMeta({ middleware: 'guest' })
useSeoMeta({
  title: 'Create your account | Booksal',
  description: 'Create a Booksal account to book futsal, badminton, and basketball courts.',
  robots: 'noindex',
})

const { register } = useAuth()

const form = reactive({ full_name: '', phone: '', email: '', password: '' })
const loading = ref(false)
const error = ref('')
const fieldErrors = ref({})

async function submit() {
  loading.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    await register({ ...form, email: form.email || undefined })
    await navigateTo('/account')
  } catch (e) {
    fieldErrors.value = e.fields || {}
    error.value = e.fields?.non_field_errors?.[0] || e.message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main>
    <div class="panel">
      <h1>Create your account</h1>
      <p class="sub">One account for every venue on Booksal.</p>

      <form novalidate @submit.prevent="submit">
        <AppField
          v-model="form.full_name"
          label="Full name"
          autocomplete="name"
          :error="fieldErrors.full_name?.[0] || ''"
        />
        <AppField
          v-model="form.phone"
          label="Mobile number"
          type="tel"
          inputmode="numeric"
          autocomplete="tel"
          placeholder="98XXXXXXXX"
          hint="We text your booking confirmations here."
          :error="fieldErrors.phone?.[0] || ''"
          required
        />
        <AppField
          v-model="form.email"
          label="Email (optional)"
          type="email"
          autocomplete="email"
          :error="fieldErrors.email?.[0] || ''"
        />
        <AppField
          v-model="form.password"
          label="Password"
          type="password"
          autocomplete="new-password"
          hint="At least 8 characters."
          :error="fieldErrors.password?.[0] || ''"
          required
        />

        <p v-if="error" class="alert" role="alert">{{ error }}</p>

        <AppButton type="submit" :loading="loading">Create account</AppButton>
      </form>

      <p class="alt">
        Already have an account? <NuxtLink to="/login">Sign in</NuxtLink>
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
