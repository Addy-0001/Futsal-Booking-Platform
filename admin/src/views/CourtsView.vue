<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const courts = ref([])
const sports = ref([])
const loading = ref(true)
const loadError = ref('')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const venueId = computed(() => auth.activeVenue?.venue)
const byId = computed(() => new Map(courts.value.map((c) => [c.id, c])))

// Only a top-level court can be a parent, and a court cannot parent itself.
const parentOptions = computed(() =>
  courts.value.filter((c) => !c.parent && c.id !== editing.value?.id),
)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [c, s] = await Promise.all([
      api(`/admin/venues/${venueId.value}/courts/`),
      api('/sports/', { auth: false }),
    ])
    courts.value = c
    sports.value = s
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

function edit(court) {
  formError.value = ''
  fieldErrors.value = {}
  editing.value = court
    ? { ...court }
    : {
        id: null,
        name: '',
        format: '',
        sport: sports.value[0]?.id ?? null,
        parent: null,
        slot_minutes: null,
        is_bookable: true,
        is_active: true,
        sort_order: courts.value.length + 1,
      }
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const c = editing.value
  const body = {
    name: c.name,
    format: c.format,
    sport: c.sport,
    parent: c.parent || null,
    slot_minutes: c.slot_minutes || null,
    is_bookable: c.is_bookable,
    is_active: c.is_active,
    sort_order: c.sort_order,
  }
  try {
    await api(
      c.id
        ? `/admin/venues/${venueId.value}/courts/${c.id}/`
        : `/admin/venues/${venueId.value}/courts/`,
      { method: c.id ? 'PUT' : 'POST', body },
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

async function retire(court) {
  await api(`/admin/venues/${venueId.value}/courts/${court.id}/`, { method: 'DELETE' })
  await load()
}
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Courts</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
      <AppButton @click="edit(null)">Add court</AppButton>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading courts" />

    <p v-else-if="!courts.length" class="empty">
      No courts yet. Add the first one to start taking bookings.
    </p>

    <ul v-else class="list">
      <li v-for="court in courts" :key="court.id" :class="{ off: !court.is_active }">
        <div>
          <p class="name">
            {{ court.name }}
            <span v-if="court.parent" class="tag">
              part of {{ byId.get(court.parent)?.name }}
            </span>
            <span v-if="!court.is_bookable" class="tag warn">not bookable</span>
            <span v-if="!court.is_active" class="tag warn">retired</span>
          </p>
          <p class="meta">
            {{ court.sport_name }}
            <template v-if="court.format"> &middot; {{ court.format }}</template>
            &middot; {{ court.booking_minutes }} min blocks
          </p>
        </div>
        <div class="actions">
          <AppButton variant="secondary" @click="edit(court)">Edit</AppButton>
          <AppButton v-if="court.is_active" variant="ghost" @click="retire(court)">
            Retire
          </AppButton>
        </div>
      </li>
    </ul>

    <p class="note">
      Retiring keeps a court's booking history. A court listed as "part of" another shares
      the same ground, so booking one makes the other unavailable.
    </p>

    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit court' : 'Add court'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.name"
          label="Name"
          placeholder="Court 1"
          :error="fieldErrors.name?.[0] || ''"
          required
        />
        <AppField
          v-model="editing.format"
          label="Format"
          placeholder="5-a-side"
          :error="fieldErrors.format?.[0] || ''"
        />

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
          <small>
            Pick the full-size court this one is carved out of. Booking either will make the
            other unavailable.
          </small>
        </label>

        <label class="check">
          <input v-model="editing.is_bookable" type="checkbox" />
          <span>Takes bookings</span>
        </label>
        <small class="hint">
          Turn this off for something you want listed but not booked, like a pool.
        </small>

        <p v-if="formError" class="alert" role="alert">{{ formError }}</p>

        <AppButton type="submit" :loading="saving">Save court</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: flex-end;
  gap: 16px;
  margin-bottom: 22px;
}

.bar > div {
  margin-right: auto;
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
  padding: 12px 14px;
  background: var(--surface);
}

.list li.off {
  color: var(--ink-2);
}

.name {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.tag {
  padding: 2px 7px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--brand-soft);
  color: var(--brand);
}

.tag.warn {
  background: var(--surface-2);
  color: var(--ink-2);
}

.meta {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.actions {
  margin-left: auto;
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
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

.select small,
.hint {
  font-weight: 400;
  font-size: 12.5px;
  color: var(--ink-2);
}

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 500;
}

.hint {
  margin: -10px 0 0;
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
  padding: 40px 16px;
  text-align: center;
  color: var(--ink-2);
  font-size: 14px;
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.note {
  margin-top: 16px;
  max-width: 60ch;
  font-size: 13px;
  color: var(--ink-2);
}

.skeleton {
  height: 180px;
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
