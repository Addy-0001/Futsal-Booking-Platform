<script setup>
definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Verify your number | Booksal', robots: 'noindex' })

const { user, fetchUser } = useAuth()
const api = useApi()

const sent = ref(false)
const code = ref('')
const busy = ref(false)
const error = ref('')

async function send() {
  busy.value = true
  error.value = ''
  try {
    await api('/auth/otp/request/', {
      method: 'POST',
      body: { phone: user.value.phone },
      auth: false,
    })
    sent.value = true
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function verify() {
  busy.value = true
  error.value = ''
  try {
    await api('/auth/otp/verify/', {
      method: 'POST',
      body: { phone: user.value.phone, code: code.value },
      auth: false,
    })
    // Refresh so the account page reflects the new state immediately.
    await fetchUser()
    await navigateTo('/account')
  } catch (e) {
    error.value = e.fields?.code?.[0] || e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main>
    <h1>Verify your number</h1>

    <p v-if="user.phone_verified" class="ok">
      <span class="mono">{{ user.phone }}</span> is already verified.
      <NuxtLink to="/account">Back to your account</NuxtLink>
    </p>

    <template v-else>
      <p class="sub">
        We text booking confirmations and reminders to
        <span class="mono">{{ user.phone }}</span>. Verifying confirms we have the
        right number.
      </p>

      <form v-if="sent" novalidate @submit.prevent="verify">
        <AppField
          v-model="code"
          label="Six digit code"
          inputmode="numeric"
          autocomplete="one-time-code"
          maxlength="6"
          :error="error"
          required
        />
        <AppButton type="submit" :loading="busy">Verify</AppButton>
      </form>

      <template v-else>
        <p v-if="error" class="alert" role="alert">{{ error }}</p>
        <AppButton :loading="busy" @click="send">Send me a code</AppButton>
      </template>
    </template>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 420px;
  margin: 0 auto;
  padding: 40px 20px;
}

h1 {
  margin: 0 0 10px;
  font-size: 26px;
  letter-spacing: -0.03em;
}

.sub {
  margin: 0 0 24px;
  font-size: 14.5px;
  color: var(--ink-2);
}

form {
  display: grid;
  gap: 16px;
}

form :deep(.btn),
main > :deep(.btn) {
  width: 100%;
}

.ok {
  padding: 12px 14px;
  font-size: 14px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}

.alert {
  margin: 0 0 14px;
  padding: 11px 13px;
  font-size: 14px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}
</style>
