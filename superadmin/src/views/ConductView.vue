<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day } from '@/lib/format'
import { api } from '@/lib/api'

const records = ref([])
const venues = ref([])
const loading = ref(true)
const loadError = ref('')
const actionError = ref('')
const scope = ref('')

const editing = ref(null)
const saving = ref(false)
const fieldErrors = ref({})

const REASONS = [
  ['no_show', 'Repeated no-shows'],
  ['damage', 'Damage to property'],
  ['unpaid', 'Left without paying'],
  ['behaviour', 'Behaviour'],
  ['other', 'Other'],
]

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [rows, vs] = await Promise.all([
      api('/platform/conduct/'),
      api('/platform/venues/'),
    ])
    records.value = rows
    venues.value = vs
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

const shown = computed(() => {
  if (scope.value === 'platform') return records.value.filter((r) => r.scope === 'platform')
  if (scope.value === 'active') return records.value.filter((r) => r.is_active)
  return records.value
})

const counts = computed(() => ({
  active: records.value.filter((r) => r.is_active).length,
  platform: records.value.filter((r) => r.scope === 'platform' && r.is_active).length,
}))

function add() {
  fieldErrors.value = {}
  actionError.value = ''
  editing.value = { phone: '', severity: 'ban', reason: 'damage', note: '', venue: null, expires_at: '' }
}

async function save() {
  saving.value = true
  fieldErrors.value = {}
  try {
    await api('/platform/conduct/', {
      method: 'POST',
      body: {
        ...editing.value,
        venue: editing.value.venue || null,
        expires_at: editing.value.expires_at
          ? new Date(`${editing.value.expires_at}T23:59:00`).toISOString()
          : null,
      },
    })
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    actionError.value = e.message
  } finally {
    saving.value = false
  }
}

async function liftRecord(record) {
  actionError.value = ''
  try {
    await api(`/platform/conduct/${record.id}/lift/`, { method: 'POST' })
    await load()
  } catch (e) {
    actionError.value = e.message
  }
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Problem numbers</h1>
    <p class="ops-sub">
      {{ counts.active }} restrictions in force, {{ counts.platform }} of them
      platform-wide. A venue can only flag or ban at its own venue; locking somebody out of
      every pitch on Booksal is yours alone, and every action here is audited.
    </p>

    <div class="ops-bar">
      <label class="pick">
        <span>Show</span>
        <select v-model="scope">
          <option value="">Everything</option>
          <option value="active">In force</option>
          <option value="platform">Platform-wide only</option>
        </select>
      </label>
      <span class="grow" />
      <AppButton @click="add">Add a restriction</AppButton>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <p v-else-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
    <div v-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <p v-else-if="!shown.length" class="ops-empty">Nothing here.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Number</th>
          <th scope="col">Scope</th>
          <th scope="col">Reason</th>
          <th scope="col">Until</th>
          <th scope="col">Status</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in shown" :key="r.id">
          <th scope="row" class="mono">{{ r.phone }}</th>
          <td>{{ r.scope === 'platform' ? 'Every venue' : r.venue_name }}</td>
          <td>
            {{ r.reason_label }}
            <p v-if="r.note" class="ops-muted">{{ r.note }}</p>
          </td>
          <td>{{ r.expires_at ? day(r.expires_at) : '—' }}</td>
          <td>
            <span class="ops-tag" :class="r.is_active ? (r.severity === 'ban' ? 'bad' : 'warn') : ''">
              {{ r.is_active ? r.severity : 'lifted' }}
            </span>
          </td>
          <td class="act">
            <AppButton v-if="r.is_active" variant="ghost" @click="liftRecord(r)">Lift</AppButton>
          </td>
        </tr>
      </tbody>
    </table>

    <AppDialog
      :open="!!editing"
      title="Add a restriction"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.phone"
          label="Mobile number"
          type="tel"
          :error="fieldErrors.phone?.[0] || ''"
          required
        />
        <label class="pick block">
          <span>Applies to</span>
          <select v-model="editing.venue">
            <option :value="null">Every venue on Booksal</option>
            <option v-for="v in venues" :key="v.id" :value="v.id">{{ v.name }}</option>
          </select>
        </label>
        <label class="pick block">
          <span>What happens</span>
          <select v-model="editing.severity">
            <option value="flag">Flag — visible to staff, booking still works</option>
            <option value="ban">Ban — cannot book</option>
          </select>
        </label>
        <label class="pick block">
          <span>Reason</span>
          <select v-model="editing.reason">
            <option v-for="[value, label] in REASONS" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
        </label>
        <AppField
          v-model="editing.expires_at"
          label="Until"
          type="date"
          hint="Blank means until somebody lifts it."
          :error="fieldErrors.expires_at?.[0] || ''"
        />
        <AppField v-model="editing.note" label="Note" />
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.pick {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-2);
}

.pick.block {
  display: grid;
  gap: 6px;
}

.pick select {
  padding: 7px 10px;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.grow {
  flex: 1;
}

form {
  display: grid;
  gap: 14px;
}
</style>
