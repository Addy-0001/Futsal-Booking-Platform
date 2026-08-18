<script setup>
definePageMeta({ middleware: 'guest' })
useSeoMeta({
  title: 'Create your account | Booksal',
  description: 'Create a Booksal account to book futsal, badminton, and basketball courts.',
  robots: 'noindex',
})

const { register } = useAuth()
const api = useApi()

const form = reactive({ full_name: '', phone: '', email: '', password: '' })
const loading = ref(false)
const error = ref('')
const fieldErrors = ref({})

// Verification is offered after the account exists, not before it. Blocking
// signup on an SMS that might not arrive would cost real players.
const created = ref(false)
const code = ref('')
const verifying = ref(false)
const verifyError = ref('')
const resent = ref(false)

async function submit() {
  loading.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    await register({ ...form, email: form.email || undefined })
    created.value = true
    // Fire off a code. A failure here is not fatal: they are already signed in.
    try {
      await api('/auth/otp/request/', {
        method: 'POST',
        body: { phone: form.phone },
        auth: false,
      })
    } catch {
      verifyError.value = 'We could not send a code just now. You can verify later.'
    }
  } catch (e) {
    fieldErrors.value = e.fields || {}
    error.value = e.fields?.non_field_errors?.[0] || e.message
  } finally {
    loading.value = false
  }
}

async function verify() {
  verifying.value = true
  verifyError.value = ''
  try {
    await api('/auth/otp/verify/', {
      method: 'POST',
      body: { phone: form.phone, code: code.value },
      auth: false,
    })
    await navigateTo('/account')
  } catch (e) {
    verifyError.value = e.fields?.code?.[0] || e.message
  } finally {
    verifying.value = false
  }
}

async function resend() {
  verifyError.value = ''
  resent.value = false
  try {
    await api('/auth/otp/request/', {
      method: 'POST',
      body: { phone: form.phone },
      auth: false,
    })
    resent.value = true
  } catch (e) {
    verifyError.value = e.message
  }
}
</script>

<template>
  <main>
    <div class="panel">
      <template v-if="created">
        <h1>Check your phone</h1>
        <p class="sub">
          We sent a code to <span class="mono">{{ form.phone }}</span>. Entering it
          confirms the number we text your bookings to.
        </p>

        <form novalidate @submit.prevent="verify">
          <AppField
            v-model="code"
            label="Six digit code"
            inputmode="numeric"
            autocomplete="one-time-code"
            maxlength="6"
            :error="verifyError"
            required
          />
          <p v-if="resent" class="ok" role="status">Sent again.</p>
          <AppButton type="submit" :loading="verifying">Verify my number</AppButton>
        </form>

        <p class="alt">
          Did not get it?
          <button type="button" class="link" @click="resend">Send it again</button>
          &middot;
          <NuxtLink to="/account">Skip for now</NuxtLink>
        </p>
      </template>

      <template v-else>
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
      </template>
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

.link {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  color: var(--brand);
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.ok {
  margin: 0;
  padding: 9px 12px;
  font-size: 13.5px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}
</style>
