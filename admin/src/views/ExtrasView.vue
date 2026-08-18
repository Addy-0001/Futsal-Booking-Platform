<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { money } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const items = ref([])
const sports = ref([])
const loading = ref(false)
const loadError = ref('')
const actionError = ref('')

const editing = ref(null)
const saving = ref(false)
const fieldErrors = ref({})

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    const [rows, venue] = await Promise.all([
      api(`/admin/venues/${venueId.value}/addons/`),
      api(`/venues/${auth.activeVenue.venue_slug}/`, { auth: false }),
    ])
    items.value = rows
    // Only sports this venue actually has courts for; the API refuses others.
    const ids = new Set(venue.courts.map((c) => c.sport))
    sports.value = (await api('/sports/', { auth: false })).filter((s) => ids.has(s.id))
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => auth.activeVenueId, load, { immediate: true })

const live = computed(() => items.value.filter((i) => i.is_active))
const retired = computed(() => items.value.filter((i) => !i.is_active))

function edit(item) {
  fieldErrors.value = {}
  actionError.value = ''
  editing.value = item
    ? { ...item }
    : {
        id: null,
        name: '',
        description: '',
        price: '',
        unit: '',
        sport: null,
        max_per_booking: 20,
        is_active: true,
        sort_order: items.value.length,
      }
}

async function save() {
  saving.value = true
  fieldErrors.value = {}
  const i = editing.value
  try {
    await api(
      i.id
        ? `/admin/venues/${venueId.value}/addons/${i.id}/`
        : `/admin/venues/${venueId.value}/addons/`,
      {
        method: i.id ? 'PATCH' : 'POST',
        body: {
          name: i.name,
          description: i.description,
          price: i.price,
          unit: i.unit,
          sport: i.sport || null,
          max_per_booking: i.max_per_booking,
          is_active: i.is_active,
          sort_order: i.sort_order,
        },
      },
    )
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    actionError.value = e.message
  } finally {
    saving.value = false
  }
}

async function remove(item) {
  actionError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/addons/${item.id}/`, { method: 'DELETE' })
    await load()
  } catch (e) {
    actionError.value = e.message
  }
}

async function revive(item) {
  actionError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/addons/${item.id}/`, {
      method: 'PATCH',
      body: { is_active: true },
    })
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
        <h1>Extras</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
      <AppButton @click="edit(null)">Add an extra</AppButton>
    </header>

    <p class="lede">
      Bibs, boots, water. Players can add these when they book, and your staff can add
      them at the counter. Charged once per booking, however long the game runs.
    </p>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <template v-else>
      <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>

      <p v-if="!live.length" class="empty">
        Nothing on offer yet. Add bibs or bottled water to start.
      </p>

      <table v-else>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Applies to</th>
            <th scope="col" class="num">Price</th>
            <th scope="col" class="num">Max</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="i in live" :key="i.id">
            <th scope="row">
              {{ i.name }}
              <span v-if="i.unit" class="unit">per {{ i.unit }}</span>
              <p v-if="i.description" class="meta">{{ i.description }}</p>
            </th>
            <td>{{ i.sport_name || 'Every sport' }}</td>
            <td class="num mono">{{ money(i.price) }}</td>
            <td class="num mono">{{ i.max_per_booking }}</td>
            <td class="act">
              <AppButton variant="ghost" @click="edit(i)">Edit</AppButton>
              <AppButton variant="ghost" @click="remove(i)">Remove</AppButton>
            </td>
          </tr>
        </tbody>
      </table>

      <section v-if="retired.length" class="block">
        <h2>Retired</h2>
        <p class="meta">
          Kept because they appear on past bills. Bring one back to offer it again.
        </p>
        <ul class="quiet">
          <li v-for="i in retired" :key="i.id">
            <span>{{ i.name }} &middot; {{ money(i.price) }}</span>
            <AppButton variant="ghost" @click="revive(i)">Offer again</AppButton>
          </li>
        </ul>
      </section>
    </template>

    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit extra' : 'New extra'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.name"
          label="Name"
          placeholder="Bibs"
          :error="fieldErrors.name?.[0] || ''"
          required
        />
        <div class="two">
          <AppField
            v-model="editing.price"
            label="Price per unit"
            type="number"
            min="0"
            :error="fieldErrors.price?.[0] || ''"
            required
          />
          <AppField
            v-model="editing.unit"
            label="One unit is"
            placeholder="set of 6"
            hint="Shown as 'per set of 6'."
          />
        </div>
        <label class="select">
          <span>Applies to</span>
          <select v-model="editing.sport">
            <option :value="null">Every sport</option>
            <option v-for="s in sports" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>
        <AppField
          v-model.number="editing.max_per_booking"
          label="Most per booking"
          type="number"
          min="1"
          hint="Stops a typo ordering two hundred bibs."
          :error="fieldErrors.max_per_booking?.[0] || ''"
        />
        <AppField v-model="editing.description" label="Description" />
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
  max-width: 62ch;
  font-size: 14px;
  color: var(--ink-2);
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

.unit {
  margin-left: 6px;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-2);
}

.meta {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.num {
  text-align: right;
  width: 1%;
  white-space: nowrap;
}

.act {
  width: 1%;
  white-space: nowrap;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

.block {
  margin-top: 28px;
}

h2 {
  margin: 0 0 6px;
  font-size: 15px;
}

.quiet {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
  opacity: 0.75;
}

.quiet li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  background: var(--surface);
  font-size: 13.5px;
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
  height: 180px;
  border-radius: var(--r-md);
  background: var(--surface-2);
}

form {
  display: grid;
  gap: 14px;
}

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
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
