<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, isoDate } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const records = ref([])
const noShows = ref([])
const loading = ref(false)
const loadError = ref('')
const actionError = ref('')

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

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    const [rows, ns] = await Promise.all([
      api(`/admin/venues/${venueId.value}/conduct/`),
      api(`/admin/venues/${venueId.value}/conduct/no-shows/`),
    ])
    records.value = rows
    noShows.value = ns
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => auth.activeVenueId, load, { immediate: true })

const live = computed(() => records.value.filter((r) => r.is_active))
const past = computed(() => records.value.filter((r) => !r.is_active))

function add(phone = '', reason = 'other') {
  fieldErrors.value = {}
  actionError.value = ''
  editing.value = { phone, severity: 'flag', reason, note: '', expires_at: '' }
}

async function save() {
  saving.value = true
  fieldErrors.value = {}
  try {
    await api(`/admin/venues/${venueId.value}/conduct/`, {
      method: 'POST',
      body: {
        ...editing.value,
        // A blank date means no end. Only the platform sets those, so a venue
        // banning somebody has to say how long for.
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
    await api(`/admin/venues/${venueId.value}/conduct/${record.id}/lift/`, { method: 'POST' })
    await load()
  } catch (e) {
    actionError.value = e.message
  }
}
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Problem numbers</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
      <AppButton @click="add()">Flag a number</AppButton>
    </header>

    <p class="lede">
      A <strong>flag</strong> is a note your staff see; the number can still book. A
      <strong>ban</strong> stops it booking here until the date you set. Either way it
      applies at this venue only — Booksal will not lock somebody out of other pitches on
      your say-so.
    </p>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <template v-else>
      <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>

      <section v-if="noShows.length" class="block">
        <h2>Kept not turning up</h2>
        <p class="note">
          Numbers with three or more no-shows here. Nothing has been done about them.
        </p>
        <ul class="rows">
          <li v-for="n in noShows" :key="n.phone">
            <div>
              <p class="who">{{ n.name || 'No name on file' }}</p>
              <p class="meta mono">{{ n.phone }} &middot; last {{ day(n.last) }}</p>
            </div>
            <span class="count">{{ n.no_shows }} no-shows</span>
            <AppButton
              v-if="!n.already_flagged"
              variant="secondary"
              @click="add(n.phone, 'no_show')"
            >
              Flag
            </AppButton>
            <span v-else class="tag">already flagged</span>
          </li>
        </ul>
      </section>

      <section class="block">
        <h2>In force</h2>
        <p v-if="!live.length" class="empty">Nothing flagged. Good sign.</p>
        <table v-else>
          <thead>
            <tr>
              <th scope="col">Number</th>
              <th scope="col">Reason</th>
              <th scope="col">Until</th>
              <th scope="col">Set by</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in live" :key="r.id">
              <th scope="row" class="mono">
                {{ r.phone }}
                <span class="tag" :class="r.severity">{{ r.severity }}</span>
              </th>
              <td>
                {{ r.reason_label }}
                <p v-if="r.note" class="meta">{{ r.note }}</p>
              </td>
              <td>{{ r.expires_at ? day(r.expires_at) : 'No end date' }}</td>
              <td>{{ r.scope === 'platform' ? 'Booksal' : 'You' }}</td>
              <td class="act">
                <AppButton v-if="r.scope === 'venue'" variant="ghost" @click="liftRecord(r)">
                  Lift
                </AppButton>
                <span v-else class="meta">Contact support</span>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section v-if="past.length" class="block">
        <h2>Expired and lifted</h2>
        <ul class="rows quiet">
          <li v-for="r in past" :key="r.id">
            <span class="mono">{{ r.phone }}</span>
            <span class="meta">{{ r.reason_label }}</span>
          </li>
        </ul>
      </section>
    </template>

    <AppDialog
      :open="!!editing"
      title="Flag a number"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.phone"
          label="Mobile number"
          type="tel"
          inputmode="numeric"
          :error="fieldErrors.phone?.[0] || ''"
          required
        />
        <label class="select">
          <span>What happens</span>
          <select v-model="editing.severity">
            <option value="flag">Flag — staff see a note, booking still works</option>
            <option value="ban">Ban — cannot book here</option>
          </select>
        </label>
        <label class="select">
          <span>Reason</span>
          <select v-model="editing.reason">
            <option v-for="[value, label] in REASONS" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
        </label>
        <AppField
          v-if="editing.severity === 'ban'"
          v-model="editing.expires_at"
          label="Until"
          type="date"
          :min="isoDate()"
          hint="Leave blank only if you mean indefinitely."
          :error="fieldErrors.expires_at?.[0] || ''"
        />
        <AppField v-model="editing.note" label="Note for your staff" />
        <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 8px;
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

.lede {
  margin: 0 0 22px;
  max-width: 66ch;
  font-size: 14px;
  color: var(--ink-2);
}

.block {
  margin-bottom: 28px;
}

h2 {
  margin: 0 0 8px;
  font-size: 15px;
}

.note {
  margin: 0 0 10px;
  font-size: 13px;
  color: var(--ink-2);
}

.rows {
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

.rows li {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 11px 14px;
  background: var(--surface);
  font-size: 13.5px;
}

.rows li > div {
  flex: 1;
}

.who {
  margin: 0;
  font-weight: 500;
}

.meta {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.count {
  font-weight: 600;
  color: var(--accent);
}

.quiet {
  opacity: 0.7;
}

table {
  width: 100%;
  border-collapse: collapse;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
  font-size: 14px;
  background: var(--surface);
}

th,
td {
  padding: 10px 14px;
  text-align: left;
  border-bottom: 1px solid var(--line);
  vertical-align: top;
}

thead th {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-2);
  background: var(--surface-2);
}

tbody tr:last-child th,
tbody tr:last-child td {
  border-bottom: 0;
}

tbody th {
  font-weight: 500;
}

.tag {
  margin-left: 6px;
  padding: 1px 8px;
  font-size: 11px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.tag.ban {
  background: var(--danger-soft);
  color: var(--danger);
}

.act {
  width: 1%;
  white-space: nowrap;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

.empty {
  margin: 0;
  padding: 18px;
  font-size: 14px;
  color: var(--ink-2);
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.alert {
  margin: 0 0 16px;
  padding: 10px 12px;
  font-size: 13.5px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.skeleton {
  height: 200px;
  border-radius: var(--r-md);
  background: var(--surface-2);
}

form {
  display: grid;
  gap: 14px;
}

.select {
  display: grid;
  gap: 6px;
}

.select span {
  font-size: 13px;
  font-weight: 500;
}

.select select {
  padding: 9px 11px;
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}
</style>
