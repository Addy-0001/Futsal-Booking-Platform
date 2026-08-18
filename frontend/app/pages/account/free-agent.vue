<script setup>
definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Your free agent listing | Booksal', robots: 'noindex' })

const { public: cfg } = useRuntimeConfig()
const api = useApi()

const { data: sports } = await useFetch('/sports/', { baseURL: cfg.apiBase, default: () => [] })

const form = reactive({
  areas: '',
  availability: '',
  position: '',
  level: 'any',
  note: '',
  sports: [],
  is_active: true,
})
const exists = ref(false)
const busy = ref(false)
const saved = ref(false)
const error = ref('')

const current = await api('/free-agents/me/').catch(() => null)
if (current) {
  exists.value = true
  Object.assign(form, {
    areas: current.areas,
    availability: current.availability,
    position: current.position,
    level: current.level,
    note: current.note,
    sports: current.sports,
    is_active: current.is_active,
  })
}

async function save() {
  busy.value = true
  error.value = ''
  saved.value = false
  try {
    await api('/free-agents/me/', { method: 'PUT', body: { ...form } })
    exists.value = true
    saved.value = true
  } catch (e) {
    error.value = e.fields?.areas?.[0] || e.fields?.availability?.[0] || e.message
  } finally {
    busy.value = false
  }
}

async function remove() {
  await api('/free-agents/me/', { method: 'DELETE' })
  await navigateTo('/games')
}
</script>

<template>
  <main>
    <h1>List yourself</h1>
    <p class="sub">
      Tell hosts where you can get to and when you are free, so they can find you when
      they are short.
    </p>

    <form novalidate @submit.prevent="save">
      <AppField
        v-model="form.areas"
        label="Areas you can get to"
        placeholder="Bhaktapur, Thimi"
        required
      />
      <AppField
        v-model="form.availability"
        label="When you are free"
        placeholder="Tuesday and Thursday evenings"
        required
      />
      <AppField v-model="form.position" label="Position" placeholder="Defence" />

      <fieldset class="sports">
        <legend>Sports</legend>
        <label v-for="s in sports" :key="s.id">
          <input v-model="form.sports" type="checkbox" :value="s.id" />
          <span>{{ s.name }}</span>
        </label>
      </fieldset>

      <label class="select">
        <span>Level</span>
        <select v-model="form.level">
          <option value="any">Any level</option>
          <option value="casual">Casual</option>
          <option value="intermediate">Intermediate</option>
          <option value="competitive">Competitive</option>
        </select>
      </label>

      <AppField v-model="form.note" label="Anything else" />

      <label class="check">
        <input v-model="form.is_active" type="checkbox" />
        <span>Show me on the board</span>
      </label>

      <p class="hint">
        Hosts who are signed in can see your number, so they can call you about a game.
      </p>

      <p v-if="error" class="alert" role="alert">{{ error }}</p>
      <p v-if="saved" class="ok" role="status">Saved. You are on the board.</p>

      <AppButton type="submit" :loading="busy">Save</AppButton>
      <AppButton v-if="exists" variant="secondary" @click="remove">
        Take me off the board
      </AppButton>
    </form>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 460px;
  margin: 0 auto;
  padding: 40px 20px;
}

h1 {
  margin: 0 0 8px;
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

form :deep(.btn) {
  width: 100%;
}

.sports {
  margin: 0;
  padding: 0;
  border: 0;
  display: grid;
  gap: 8px;
}

.sports legend {
  padding: 0;
  margin-bottom: 8px;
  font-size: 13.5px;
  font-weight: 500;
}

.sports label,
.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
}

.select {
  display: grid;
  gap: 6px;
  font-size: 13.5px;
  font-weight: 500;
}

.select select {
  padding: 12px 14px;
  font-size: 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-weight: 400;
}

.hint {
  margin: 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.alert {
  margin: 0;
  padding: 11px 13px;
  font-size: 14px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.ok {
  margin: 0;
  padding: 11px 13px;
  font-size: 14px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}
</style>
