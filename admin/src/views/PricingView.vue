<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { WEEKDAYS, money } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const rules = ref([])
const holidays = ref([])
const courts = ref([])
const loading = ref(true)
const loadError = ref('')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const newHoliday = ref({ date: '', name: '' })
const holidayError = ref('')

const venueId = computed(() => auth.activeVenue?.venue)
const bases = computed(() => rules.value.filter((r) => r.kind === 'base'))
const surcharges = computed(() => rules.value.filter((r) => r.kind === 'surcharge'))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [r, h, c] = await Promise.all([
      api(`/admin/venues/${venueId.value}/price-rules/`),
      api(`/admin/venues/${venueId.value}/holidays/`),
      api(`/admin/venues/${venueId.value}/courts/`).catch(() => []),
    ])
    rules.value = r
    holidays.value = h
    courts.value = c
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

function edit(rule, kind = 'base') {
  formError.value = ''
  fieldErrors.value = {}
  editing.value = rule
    ? { ...rule, weekdays: [...(rule.weekdays || [])] }
    : {
        id: null,
        name: '',
        kind,
        applies_on: 'always',
        weekdays: [],
        starts_at: '',
        ends_at: '',
        amount: '',
        multiplier: '',
        court: null,
        is_active: true,
      }
}

function toggleDay(day) {
  const days = editing.value.weekdays
  const at = days.indexOf(day)
  if (at === -1) days.push(day)
  else days.splice(at, 1)
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const r = editing.value
  const body = {
    name: r.name,
    kind: r.kind,
    applies_on: r.applies_on,
    weekdays: r.applies_on === 'weekdays' ? r.weekdays : [],
    starts_at: r.starts_at || null,
    ends_at: r.ends_at || null,
    amount: r.kind === 'base' ? r.amount : null,
    multiplier: r.kind === 'surcharge' ? r.multiplier : null,
    court: r.court || null,
    is_active: r.is_active,
  }
  try {
    await api(
      r.id
        ? `/admin/venues/${venueId.value}/price-rules/${r.id}/`
        : `/admin/venues/${venueId.value}/price-rules/`,
      { method: r.id ? 'PUT' : 'POST', body },
    )
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function removeRule(rule) {
  await api(`/admin/venues/${venueId.value}/price-rules/${rule.id}/`, { method: 'DELETE' })
  await load()
}

async function addHoliday() {
  holidayError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/holidays/`, {
      method: 'POST',
      body: newHoliday.value,
    })
    newHoliday.value = { date: '', name: '' }
    await load()
  } catch (e) {
    holidayError.value = e.message
  }
}

async function removeHoliday(h) {
  await api(`/admin/venues/${venueId.value}/holidays/${h.id}/`, { method: 'DELETE' })
  await load()
}
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Pricing</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading pricing" />

    <template v-else>
      <div class="block">
        <header>
          <h2>Hourly rates</h2>
          <AppButton variant="secondary" @click="edit(null, 'base')">Add rate</AppButton>
        </header>
        <p class="lead">
          What a court costs per hour. When two rates overlap, the more specific one
          wins: a single court beats all courts, and a timed window beats all day.
        </p>

        <p v-if="!bases.length" class="empty">
          No rates set. Until you add one, bookings are recorded without a price.
        </p>
        <ul v-else class="list">
          <li v-for="r in bases" :key="r.id" :class="{ off: !r.is_active }">
            <div>
              <p class="name">{{ r.name || 'Rate' }}</p>
              <p class="meta">{{ r.summary }}</p>
            </div>
            <div class="actions">
              <AppButton variant="secondary" @click="edit(r)">Edit</AppButton>
              <AppButton variant="ghost" @click="removeRule(r)">Remove</AppButton>
            </div>
          </li>
        </ul>
      </div>

      <div class="block">
        <header>
          <h2>Surcharges</h2>
          <AppButton variant="secondary" @click="edit(null, 'surcharge')">
            Add surcharge
          </AppButton>
        </header>
        <p class="lead">
          Multiply the hourly rate on certain days. Surcharges stack, so a holiday
          that falls on a Saturday applies both.
        </p>

        <p v-if="!surcharges.length" class="empty">No surcharges.</p>
        <ul v-else class="list">
          <li v-for="r in surcharges" :key="r.id" :class="{ off: !r.is_active }">
            <div>
              <p class="name">{{ r.name || 'Surcharge' }}</p>
              <p class="meta">{{ r.summary }}</p>
            </div>
            <div class="actions">
              <AppButton variant="secondary" @click="edit(r)">Edit</AppButton>
              <AppButton variant="ghost" @click="removeRule(r)">Remove</AppButton>
            </div>
          </li>
        </ul>
      </div>

      <div class="block">
        <header><h2>Public holidays</h2></header>
        <p class="lead">
          Dates your holiday surcharge applies to. These are yours alone, so you decide
          which festivals you charge more for.
        </p>

        <form class="inline" @submit.prevent="addHoliday">
          <AppField v-model="newHoliday.date" label="Date" type="date" required />
          <AppField v-model="newHoliday.name" label="Name" placeholder="Dashain" />
          <AppButton type="submit" variant="secondary">Add</AppButton>
        </form>
        <p v-if="holidayError" class="alert" role="alert">{{ holidayError }}</p>

        <ul v-if="holidays.length" class="list">
          <li v-for="h in holidays" :key="h.id">
            <div>
              <p class="name mono">{{ h.date }}</p>
              <p class="meta">{{ h.name || 'Public holiday' }}</p>
            </div>
            <div class="actions">
              <AppButton variant="ghost" @click="removeHoliday(h)">Remove</AppButton>
            </div>
          </li>
        </ul>
      </div>
    </template>

    <AppDialog
      :open="!!editing"
      :title="editing?.kind === 'surcharge' ? 'Surcharge' : 'Hourly rate'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.name"
          label="Name"
          :placeholder="editing.kind === 'surcharge' ? 'Public holiday' : 'Evening'"
          :error="fieldErrors.name?.[0] || ''"
        />

        <AppField
          v-if="editing.kind === 'base'"
          v-model="editing.amount"
          label="Rate per hour"
          type="number"
          min="0"
          step="50"
          :hint="editing.amount ? `${money(editing.amount)} an hour` : 'In rupees.'"
          :error="fieldErrors.amount?.[0] || ''"
          required
        />
        <AppField
          v-else
          v-model="editing.multiplier"
          label="Multiplier"
          type="number"
          min="0"
          step="0.25"
          hint="2 doubles the rate. 1.5 adds half again."
          :error="fieldErrors.multiplier?.[0] || ''"
          required
        />

        <label class="select">
          <span>Applies on</span>
          <select v-model="editing.applies_on">
            <option value="always">Every day</option>
            <option value="weekdays">Chosen days</option>
            <option value="holiday">Public holidays</option>
          </select>
        </label>

        <div v-if="editing.applies_on === 'weekdays'" class="days">
          <button
            v-for="(label, i) in WEEKDAYS"
            :key="label"
            type="button"
            :aria-pressed="editing.weekdays.includes(i)"
            @click="toggleDay(i)"
          >
            {{ label }}
          </button>
          <p v-if="fieldErrors.weekdays" class="err">{{ fieldErrors.weekdays[0] }}</p>
        </div>

        <div class="times">
          <AppField v-model="editing.starts_at" label="From" type="time" />
          <AppField
            v-model="editing.ends_at"
            label="Until"
            type="time"
            :error="fieldErrors.ends_at?.[0] || ''"
          />
        </div>
        <p class="hint">Leave both blank to apply all day.</p>

        <label class="select">
          <span>Court</span>
          <select v-model="editing.court">
            <option :value="null">All courts</option>
            <option v-for="c in courts" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>

        <p v-if="formError" class="alert" role="alert">{{ formError }}</p>

        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  margin-bottom: 24px;
}

h1 {
  margin: 0;
  font-size: 22px;
  letter-spacing: -0.02em;
}

.sub {
  margin: 2px 0 0;
  font-size: 13.5px;
  color: var(--ink-2);
}

.block {
  margin-bottom: 34px;
}

.block > header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 6px;
}

h2 {
  margin: 0;
  margin-right: auto;
  font-size: 15px;
  font-weight: 600;
}

.lead {
  margin: 0 0 14px;
  max-width: 62ch;
  font-size: 13px;
  color: var(--ink-2);
}

.list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

.list li {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 11px 14px;
  background: var(--surface);
}

.list li.off {
  color: var(--ink-2);
}

.name {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
}

.meta {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.actions {
  margin-left: auto;
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}

.inline {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.inline :deep(.btn) {
  width: auto;
}

.times {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.hint {
  margin: -10px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.select {
  display: grid;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

.select select {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.days {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.days button {
  padding: 7px 11px;
  font-size: 12.5px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  cursor: pointer;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out);
}

.days button:active {
  transform: scale(0.97);
}

.days button[aria-pressed='true'] {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}

.err {
  width: 100%;
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--danger);
}

.alert {
  margin: 0;
  padding: 9px 11px;
  font-size: 13px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.empty {
  padding: 24px 16px;
  text-align: center;
  color: var(--ink-2);
  font-size: 13.5px;
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.skeleton {
  height: 300px;
  border-radius: var(--r-md);
  background: linear-gradient(90deg, var(--surface-2), var(--surface), var(--surface-2));
  background-size: 200% 100%;
  animation: shimmer 1.2s linear infinite;
}

@keyframes shimmer {
  to {
    background-position: -200% 0;
  }
}
</style>
