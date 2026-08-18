<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { useRouter } from 'vue-router'

import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const router = useRouter()

const auth = useAuth()

const venues = ref([])
const loading = ref(true)
const loadError = ref('')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const impersonating = ref(null)
const reason = ref('')
const handoff = ref(null)
const impError = ref('')

const ADMIN_URL = import.meta.env.VITE_ADMIN_URL || 'http://localhost:5173'

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    venues.value = await api('/platform/venues/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

function edit(venue) {
  formError.value = ''
  fieldErrors.value = {}
  editing.value = venue
    ? { ...venue }
    : {
        id: null,
        name: '',
        city: '',
        address: '',
        phone: '',
        description: '',
        commission_percent: '10',
      }
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const v = editing.value
  const body = {
    name: v.name,
    city: v.city,
    address: v.address,
    phone: v.phone,
    description: v.description,
    commission_percent: v.commission_percent,
  }
  try {
    await api(v.id ? `/platform/venues-manage/${v.id}/` : '/platform/venues-manage/', {
      method: v.id ? 'PATCH' : 'POST',
      body,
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

async function setActive(venue, active) {
  await api(
    active
      ? `/platform/venues-manage/${venue.id}/activate/`
      : `/platform/venues-manage/${venue.id}/`,
    { method: active ? 'POST' : 'DELETE' },
  )
  await load()
}

function askImpersonate(venue) {
  impersonating.value = venue
  reason.value = ''
  handoff.value = null
  impError.value = ''
}

async function startImpersonation() {
  impError.value = ''
  try {
    handoff.value = await api('/platform/impersonate/', {
      method: 'POST',
      body: { venue: impersonating.value.id, reason: reason.value },
    })
  } catch (e) {
    impError.value = e.message
  }
}

/** Hand the short-lived token to the venue admin panel in a new tab. */
function openAdminPanel() {
  const url = `${ADMIN_URL}/login?impersonate=${encodeURIComponent(handoff.value.access)}`
  window.open(url, '_blank', 'noopener')
  impersonating.value = null
}

const totals = computed(() => ({
  venues: venues.value.length,
  courts: venues.value.reduce((n, v) => n + v.court_count, 0),
  bookings: venues.value.reduce((n, v) => n + v.upcoming_bookings, 0),
  staff: venues.value.reduce((n, v) => n + v.staff_count, 0),
}))

onMounted(load)
</script>

<template>
  <section>
    <div class="ops-bar">
      <div class="grow">
        <h1 class="ops-h1">Venues</h1>
        <p class="ops-sub">Every venue on the platform, active or not.</p>
      </div>
      <AppButton @click="edit(null)">Add venue</AppButton>
    </div>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading venues" />

    <template v-else>
      <dl class="totals">
        <div>
          <dt>Venues</dt>
          <dd class="mono">{{ totals.venues }}</dd>
        </div>
        <div>
          <dt>Courts</dt>
          <dd class="mono">{{ totals.courts }}</dd>
        </div>
        <div>
          <dt>Upcoming bookings</dt>
          <dd class="mono">{{ totals.bookings }}</dd>
        </div>
        <div>
          <dt>Staff accounts</dt>
          <dd class="mono">{{ totals.staff }}</dd>
        </div>
      </dl>

      <table>
        <thead>
          <tr>
            <th scope="col">Venue</th>
            <th scope="col">City</th>
            <th scope="col">Sports</th>
            <th scope="col" class="num">Courts</th>
            <th scope="col" class="num">Staff</th>
            <th scope="col" class="num">Upcoming</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="v in venues" :key="v.id" :class="{ off: !v.is_active }">
            <th scope="row">
              <button type="button" class="link" @click="router.push(`/venues/${v.id}`)">
                {{ v.name }}
              </button>
              <span v-if="!v.is_active" class="tag">inactive</span>
            </th>
            <td>{{ v.city || '—' }}</td>
            <td class="sports">{{ v.sports.join(', ') || '—' }}</td>
            <td class="num mono">{{ v.court_count }}</td>
            <td class="num mono">{{ v.staff_count }}</td>
            <td class="num mono">{{ v.upcoming_bookings }}</td>
            <td class="act">
              <AppButton variant="secondary" @click="edit(v)">Edit</AppButton>
              <AppButton
                v-if="auth.canSeeRevenue && v.is_active"
                variant="ghost"
                @click="askImpersonate(v)"
              >
                Act as
              </AppButton>
              <AppButton variant="ghost" @click="setActive(v, !v.is_active)">
                {{ v.is_active ? 'Suspend' : 'Restore' }}
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit venue' : 'Add venue'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.name"
          label="Name"
          placeholder="Dhanyentari Futsal"
          :error="fieldErrors.name?.[0] || ''"
          required
        />
        <AppField v-model="editing.city" label="City" :error="fieldErrors.city?.[0] || ''" />
        <AppField v-model="editing.address" label="Address" />
        <AppField v-model="editing.phone" label="Phone" type="tel" />
        <AppField v-model="editing.description" label="Description" />
        <AppField
          v-model="editing.commission_percent"
          label="Commission rate"
          type="number"
          min="0"
          max="100"
          step="0.5"
          hint="Percent of an online booking. Counter bookings are never charged."
          :error="fieldErrors.commission_percent?.[0] || ''"
        />

        <p v-if="formError" class="ops-alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save venue</AppButton>
      </form>
    </AppDialog>

    <AppDialog
      :open="!!impersonating"
      title="Act as this venue"
      @update:open="(v) => !v && (impersonating = null)"
    >
      <template v-if="impersonating">
        <template v-if="!handoff">
          <p class="detail">
            You will open {{ impersonating.name }}'s own admin panel as its owner, to fix
            something on their behalf. The session lasts 30 minutes, cannot be extended,
            and everything you do is recorded against your name.
          </p>
          <form novalidate @submit.prevent="startImpersonation">
            <AppField
              v-model="reason"
              label="Why"
              placeholder="Owner cannot cancel a booking"
              hint="Recorded in the activity log."
            />
            <p v-if="impError" class="ops-alert" role="alert">{{ impError }}</p>
            <AppButton type="submit">Continue</AppButton>
          </form>
        </template>

        <template v-else>
          <p class="detail">
            Ready to act as <strong>{{ handoff.acting_as.name }}</strong>.
            Expires in {{ Math.round(handoff.expires_in / 60) }} minutes.
          </p>
          <AppButton @click="openAdminPanel">Open their admin panel</AppButton>
        </template>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.link {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  font-weight: 500;
  color: var(--brand);
  cursor: pointer;
  text-align: left;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

.detail {
  margin: 0 0 14px;
  font-size: 13.5px;
  line-height: 1.6;
}

.totals {
  margin: 0 0 24px;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

.totals > div {
  padding: 14px 16px;
  background: var(--surface);
}

dt {
  font-size: 12.5px;
  color: var(--ink-2);
}

dd {
  margin: 4px 0 0;
  font-size: 24px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

table {
  width: 100%;
  border-collapse: collapse;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
  font-size: 14px;
}

th,
td {
  padding: 11px 14px;
  text-align: left;
  border-bottom: 1px solid var(--line);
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

tbody tr.off {
  color: var(--ink-2);
}

.num {
  text-align: right;
  width: 1%;
  white-space: nowrap;
}

.sports {
  color: var(--ink-2);
  font-size: 13px;
}

.tag {
  margin-left: 8px;
  padding: 2px 7px;
  font-size: 11.5px;
  font-weight: 400;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.alert {
  margin: 0;
  padding: 9px 11px;
  font-size: 13px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.skeleton {
  height: 220px;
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
