<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { WEEKDAYS, money } from '@/lib/format'
import { api } from '@/lib/api'

const route = useRoute()
const router = useRouter()

const venueId = computed(() => Number(route.params.id))
const tab = computed(() => route.query.tab || 'courts')

const venue = ref(null)
const courts = ref([])
const hours = ref([])
const rules = ref([])
const holidays = ref([])
const staff = ref([])
const sports = ref([])
const people = ref([])

const loading = ref(true)
const loadError = ref('')

const editing = ref(null)
const editKind = ref('')
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const TABS = [
  ['courts', 'Courts'],
  ['hours', 'Opening hours'],
  ['pricing', 'Pricing'],
  ['holidays', 'Holidays'],
  ['staff', 'Staff'],
  ['settings', 'Settings'],
]

async function load() {
  loading.value = true
  loadError.value = ''
  const v = venueId.value
  try {
    const [ven, c, h, r, hol, m, sp] = await Promise.all([
      api(`/platform/venues-manage/${v}/`),
      api(`/platform/courts/?venue=${v}`),
      api(`/platform/hours/?venue=${v}`),
      api(`/platform/price-rules/?venue=${v}`),
      api(`/platform/holidays/?venue=${v}`),
      api(`/platform/memberships/?venue=${v}`),
      api('/platform/sports/'),
    ])
    venue.value = ven
    courts.value = c
    hours.value = h
    rules.value = r
    holidays.value = hol
    staff.value = m
    sports.value = sp
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(venueId, load)

function setTab(next) {
  router.replace({ query: { ...route.query, tab: next } })
}

/** One dialog drives every kind of row on this page. */
function open(kind, row) {
  editKind.value = kind
  formError.value = ''
  fieldErrors.value = {}

  const blank = {
    court: { name: '', format: '', sport: sports.value[0]?.id, parent: null, is_bookable: true },
    hours: { weekday: 0, opens_at: '06:00', closes_at: '22:00' },
    rule: {
      name: '',
      kind: 'base',
      applies_on: 'always',
      weekdays: [],
      starts_at: '',
      ends_at: '',
      amount: '',
      multiplier: '',
      court: null,
    },
    holiday: { date: '', name: '' },
    staff: { user: null, role: 'staff', is_active: true },
  }[kind]

  editing.value = row ? { ...row, weekdays: [...(row.weekdays || [])] } : { id: null, ...blank }
  if (kind === 'staff' && !people.value.length) loadPeople()
}

const notifySettings = ref(null)

function openNotifySettings() {
  notifySettings.value = {
    notifications_enabled: venue.value.notifications_enabled,
    reminder_hours: venue.value.reminder_hours,
    notify_staff_on_booking: venue.value.notify_staff_on_booking,
  }
  formError.value = ''
}

async function saveNotifySettings() {
  saving.value = true
  formError.value = ''
  try {
    await api(`/platform/venues-manage/${venueId.value}/`, {
      method: 'PATCH',
      body: notifySettings.value,
    })
    notifySettings.value = null
    await load()
  } catch (e) {
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function loadPeople() {
  people.value = await api('/platform/users/')
}

const ENDPOINTS = {
  court: 'courts',
  hours: 'hours',
  rule: 'price-rules',
  holiday: 'holidays',
  staff: 'memberships',
}

function payloadFor(kind, e) {
  const venuePart = { venue: venueId.value }
  if (kind === 'court') {
    return {
      ...venuePart,
      name: e.name,
      format: e.format,
      sport: e.sport,
      parent: e.parent || null,
      is_bookable: e.is_bookable,
      is_active: e.is_active ?? true,
      sort_order: e.sort_order ?? 0,
    }
  }
  if (kind === 'hours') {
    return { ...venuePart, weekday: e.weekday, opens_at: e.opens_at, closes_at: e.closes_at }
  }
  if (kind === 'rule') {
    return {
      ...venuePart,
      name: e.name,
      kind: e.kind,
      applies_on: e.applies_on,
      weekdays: e.applies_on === 'weekdays' ? e.weekdays : [],
      starts_at: e.starts_at || null,
      ends_at: e.ends_at || null,
      amount: e.kind === 'surcharge' ? null : e.amount,
      multiplier: e.kind === 'surcharge' ? e.multiplier : null,
      court: e.court || null,
      is_active: e.is_active ?? true,
    }
  }
  if (kind === 'holiday') return { ...venuePart, date: e.date, name: e.name }
  return { ...venuePart, user: e.user, role: e.role, is_active: e.is_active }
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const kind = editKind.value
  const base = `/platform/${ENDPOINTS[kind]}/`
  try {
    await api(editing.value.id ? `${base}${editing.value.id}/` : base, {
      method: editing.value.id ? 'PUT' : 'POST',
      body: payloadFor(kind, editing.value),
    })
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function remove(kind, row) {
  await api(`/platform/${ENDPOINTS[kind]}/${row.id}/`, { method: 'DELETE' })
  await load()
}

function toggleDay(day) {
  const days = editing.value.weekdays
  const i = days.indexOf(day)
  if (i === -1) days.push(day)
  else days.splice(i, 1)
}

// Only top-level courts can be a parent, and nothing can parent itself.
const parentOptions = computed(() =>
  courts.value.filter((c) => !c.parent && c.id !== editing.value?.id),
)
const missingDays = computed(() =>
  WEEKDAYS.map((label, i) => ({ label, i })).filter(
    (d) => !hours.value.some((h) => h.weekday === d.i),
  ),
)
</script>

<template>
  <section>
    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading venue" />

    <template v-else-if="venue">
      <div class="ops-bar">
        <div class="grow">
          <h1 class="ops-h1">
            {{ venue.name }}
            <span v-if="!venue.is_active" class="ops-tag bad">suspended</span>
          </h1>
          <p class="ops-sub">{{ venue.address || venue.city }}</p>
        </div>
        <AppButton variant="secondary" @click="router.push('/venues')">All venues</AppButton>
      </div>

      <nav class="tabs">
        <button
          v-for="[key, label] in TABS"
          :key="key"
          type="button"
          :aria-current="tab === key"
          @click="setTab(key)"
        >
          {{ label }}
        </button>
      </nav>

      <!-- Courts -->
      <template v-if="tab === 'courts'">
        <div class="ops-bar">
          <p class="ops-sub grow">
            A court listed as part of another shares the same ground, so booking one
            makes the other unavailable.
          </p>
          <AppButton @click="open('court', null)">Add court</AppButton>
        </div>
        <p v-if="!courts.length" class="ops-empty">No courts yet.</p>
        <table v-else class="ops-table">
          <thead>
            <tr>
              <th scope="col">Court</th>
              <th scope="col">Sport</th>
              <th scope="col">Part of</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in courts" :key="c.id">
              <th scope="row">
                {{ c.name }}
                <span v-if="!c.is_bookable" class="ops-tag">not bookable</span>
                <span v-if="!c.is_active" class="ops-tag bad">retired</span>
                <p class="ops-muted">{{ c.format || '—' }} · {{ c.booking_minutes }} min</p>
              </th>
              <td>{{ c.sport_name }}</td>
              <td class="ops-muted">
                {{ courts.find((p) => p.id === c.parent)?.name || '—' }}
              </td>
              <td class="act">
                <AppButton variant="secondary" @click="open('court', c)">Edit</AppButton>
                <AppButton v-if="c.is_active" variant="ghost" @click="remove('court', c)">
                  Retire
                </AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Opening hours -->
      <template v-else-if="tab === 'hours'">
        <div class="ops-bar">
          <p class="ops-sub grow">
            A day with no row is closed, and takes no bookings at all.
          </p>
          <AppButton :disabled="!missingDays.length" @click="open('hours', null)">
            Add a day
          </AppButton>
        </div>
        <p v-if="!hours.length" class="ops-empty">
          No opening hours set, so this venue accepts no bookings.
        </p>
        <table v-else class="ops-table">
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">Opens</th>
              <th scope="col">Closes</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in hours" :key="h.id">
              <th scope="row">{{ h.weekday_name }}</th>
              <td class="mono">{{ h.opens_at.slice(0, 5) }}</td>
              <td class="mono">{{ h.closes_at.slice(0, 5) }}</td>
              <td class="act">
                <AppButton variant="secondary" @click="open('hours', h)">Edit</AppButton>
                <AppButton variant="ghost" @click="remove('hours', h)">Close this day</AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Pricing -->
      <template v-else-if="tab === 'pricing'">
        <div class="ops-bar">
          <p class="ops-sub grow">
            Base rates set the hourly price. Surcharges multiply them. A fixed price
            replaces the rate and ignores surcharges.
          </p>
          <AppButton @click="open('rule', null)">Add rule</AppButton>
        </div>
        <p v-if="!rules.length" class="ops-empty">
          No rates set, so bookings here are recorded without a price.
        </p>
        <table v-else class="ops-table">
          <thead>
            <tr>
              <th scope="col">Rule</th>
              <th scope="col">Applies</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rules" :key="r.id">
              <th scope="row">
                {{ r.name || 'Rule' }}
                <span class="ops-tag" :class="r.kind === 'override' ? 'good' : ''">
                  {{ r.kind === 'override' ? 'fixed' : r.kind }}
                </span>
              </th>
              <td class="ops-muted">{{ r.summary }}</td>
              <td class="act">
                <AppButton variant="secondary" @click="open('rule', r)">Edit</AppButton>
                <AppButton variant="ghost" @click="remove('rule', r)">Remove</AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Holidays -->
      <template v-else-if="tab === 'holidays'">
        <div class="ops-bar">
          <p class="ops-sub grow">Dates this venue's holiday rates apply to.</p>
          <AppButton @click="open('holiday', null)">Add date</AppButton>
        </div>
        <p v-if="!holidays.length" class="ops-empty">No holidays set.</p>
        <table v-else class="ops-table">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Name</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in holidays" :key="h.id">
              <th scope="row" class="mono">{{ h.date }}</th>
              <td>{{ h.name || 'Public holiday' }}</td>
              <td class="act">
                <AppButton variant="ghost" @click="remove('holiday', h)">Remove</AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Staff -->
      <template v-else-if="tab === 'staff'">
        <div class="ops-bar">
          <p class="ops-sub grow">
            Owners hold every permission. Managers hold all but payouts. Staff handle
            bookings, slots, and payments.
          </p>
          <AppButton @click="open('staff', null)">Add staff</AppButton>
        </div>
        <p v-if="!staff.length" class="ops-empty">Nobody works here yet.</p>
        <table v-else class="ops-table">
          <thead>
            <tr>
              <th scope="col">Person</th>
              <th scope="col">Role</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in staff" :key="m.id">
              <th scope="row">{{ m.user }}</th>
              <td>
                <span class="ops-tag">{{ m.role }}</span>
                <span v-if="!m.is_active" class="ops-tag bad">inactive</span>
              </td>
              <td class="act">
                <AppButton variant="secondary" @click="open('staff', m)">Edit</AppButton>
                <AppButton variant="ghost" @click="remove('staff', m)">Remove</AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Settings -->
      <template v-else>
        <div class="ops-bar">
          <p class="ops-sub grow">
            Notification settings take effect on the next booking.
          </p>
          <AppButton @click="openNotifySettings()">Edit notifications</AppButton>
        </div>
        <dl class="settings">
          <div>
            <dt>Notifications</dt>
            <dd>{{ venue.notifications_enabled ? 'On' : 'Off' }}</dd>
          </div>
          <div>
            <dt>Reminder</dt>
            <dd>
              <template v-if="venue.reminder_hours">
                {{ venue.reminder_hours }}h before
              </template>
              <template v-else>None</template>
            </dd>
          </div>
          <div>
            <dt>Tell staff</dt>
            <dd>{{ venue.notify_staff_on_booking ? 'Yes' : 'No' }}</dd>
          </div>
          <div>
            <dt>Advance policy</dt>
            <dd>
              <template v-if="venue.advance_type === 'none'">Pay after the game</template>
              <template v-else-if="venue.advance_type === 'flat'">
                {{ money(venue.advance_value) }} up front
              </template>
              <template v-else>{{ venue.advance_value }}% up front</template>
            </dd>
          </div>
          <div>
            <dt>Commission</dt>
            <dd class="mono">{{ venue.commission_percent }}%</dd>
          </div>
          <div>
            <dt>Slug</dt>
            <dd class="mono">{{ venue.slug }}</dd>
          </div>
          <div>
            <dt>Phone</dt>
            <dd class="mono">{{ venue.phone || '—' }}</dd>
          </div>
        </dl>
        <p class="ops-sub">
          Venue details and the advance policy are edited from the Venues list.
        </p>
      </template>
    </template>

    <AppDialog
      :open="!!notifySettings"
      title="Notification settings"
      @update:open="(v) => !v && (notifySettings = null)"
    >
      <form v-if="notifySettings" novalidate @submit.prevent="saveNotifySettings">
        <label class="check">
          <input v-model="notifySettings.notifications_enabled" type="checkbox" />
          <span>Send texts to this venue's players</span>
        </label>
        <AppField
          v-model.number="notifySettings.reminder_hours"
          label="Reminder"
          type="number"
          min="0"
          max="72"
          hint="Hours before kickoff. 0 sends no reminder."
        />
        <label class="check">
          <input v-model="notifySettings.notify_staff_on_booking" type="checkbox" />
          <span>Text staff when a booking comes in</span>
        </label>
        <p v-if="formError" class="ops-alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>

    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit' : 'Add'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <template v-if="editKind === 'court'">
          <AppField
            v-model="editing.name"
            label="Name"
            :error="fieldErrors.name?.[0] || ''"
            required
          />
          <AppField v-model="editing.format" label="Format" placeholder="5-a-side" />
          <label class="select">
            <span>Sport</span>
            <select v-model="editing.sport">
              <option v-for="s in sports" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </label>
          <label class="select">
            <span>Part of a larger court</span>
            <select v-model="editing.parent">
              <option :value="null">Stands alone</option>
              <option v-for="p in parentOptions" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </label>
          <label class="check">
            <input v-model="editing.is_bookable" type="checkbox" />
            <span>Takes bookings</span>
          </label>
        </template>

        <template v-else-if="editKind === 'hours'">
          <label class="select">
            <span>Day</span>
            <select v-model.number="editing.weekday" :disabled="!!editing.id">
              <option v-for="(label, i) in WEEKDAYS" :key="label" :value="i">{{ label }}</option>
            </select>
          </label>
          <AppField v-model="editing.opens_at" label="Opens" type="time" required />
          <AppField
            v-model="editing.closes_at"
            label="Closes"
            type="time"
            :error="fieldErrors.closes_at?.[0] || ''"
            required
          />
        </template>

        <template v-else-if="editKind === 'rule'">
          <AppField v-model="editing.name" label="Name" placeholder="Evening" />
          <label class="select">
            <span>Kind</span>
            <select v-model="editing.kind">
              <option value="base">Base rate</option>
              <option value="surcharge">Surcharge, multiplies the base</option>
              <option value="override">Fixed price, ignores surcharges</option>
            </select>
          </label>
          <AppField
            v-if="editing.kind !== 'surcharge'"
            v-model="editing.amount"
            label="Rate per hour"
            type="number"
            :error="fieldErrors.amount?.[0] || ''"
            required
          />
          <AppField
            v-else
            v-model="editing.multiplier"
            label="Multiplier"
            type="number"
            step="0.25"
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
          </div>
          <div class="two">
            <AppField v-model="editing.starts_at" label="From" type="time" />
            <AppField
              v-model="editing.ends_at"
              label="Until"
              type="time"
              :error="fieldErrors.ends_at?.[0] || ''"
            />
          </div>
          <label class="select">
            <span>Court</span>
            <select v-model="editing.court">
              <option :value="null">All courts</option>
              <option v-for="c in courts" :key="c.id" :value="c.id">{{ c.name }}</option>
            </select>
          </label>
        </template>

        <template v-else-if="editKind === 'holiday'">
          <AppField v-model="editing.date" label="Date" type="date" required />
          <AppField v-model="editing.name" label="Name" placeholder="Dashain" />
        </template>

        <template v-else>
          <label class="select">
            <span>Person</span>
            <select v-model="editing.user" :disabled="!!editing.id">
              <option :value="null">Choose someone</option>
              <option v-for="p in people" :key="p.id" :value="p.id">
                {{ p.full_name || p.phone }} — {{ p.phone }}
              </option>
            </select>
            <small>Add them under People first if they have no account.</small>
          </label>
          <label class="select">
            <span>Role</span>
            <select v-model="editing.role">
              <option value="owner">Owner</option>
              <option value="manager">Manager</option>
              <option value="staff">Staff</option>
            </select>
          </label>
        </template>

        <p v-if="formError" class="ops-alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 2px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--line);
  overflow-x: auto;
}

.tabs button {
  flex-shrink: 0;
  padding: 9px 14px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: none;
  font-size: 13.5px;
  color: var(--ink-2);
  cursor: pointer;
  transition: color var(--dur-fast) var(--ease-out);
}

.tabs button[aria-current='true'] {
  color: var(--ink);
  font-weight: 500;
  border-bottom-color: var(--brand);
}

.ops-table p {
  margin: 3px 0 0;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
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

.select small {
  font-weight: 400;
  font-size: 12.5px;
  color: var(--ink-2);
}

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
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
}

.days button[aria-pressed='true'] {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}

.settings {
  margin: 0 0 16px;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

.settings > div {
  padding: 14px 16px;
  background: var(--surface);
}

dt {
  font-size: 12.5px;
  color: var(--ink-2);
}

dd {
  margin: 4px 0 0;
  font-size: 15px;
  font-weight: 500;
}
</style>
