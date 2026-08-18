<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { money } from '@/lib/format'
import { api } from '@/lib/api'

const items = ref([])
const sales = ref([])
const venues = ref([])
const sports = ref([])
const loading = ref(true)
const loadError = ref('')
const actionError = ref('')
const tab = ref('catalogue')
const venueFilter = ref('')

const editing = ref(null)
const saving = ref(false)
const fieldErrors = ref({})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [rows, sold, vs, sp] = await Promise.all([
      api('/platform/addons/'),
      api('/platform/addons/sales/'),
      api('/platform/venues/'),
      api('/sports/'),
    ])
    items.value = rows
    sales.value = sold
    venues.value = vs
    sports.value = sp
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

const shown = computed(() =>
  venueFilter.value
    ? items.value.filter((i) => String(i.venue) === venueFilter.value)
    : items.value,
)

const totals = computed(() => ({
  items: items.value.filter((i) => i.is_active).length,
  venues: new Set(items.value.map((i) => i.venue)).size,
  value: sales.value.reduce((n, r) => n + Number(r.value), 0),
}))

function edit(item) {
  fieldErrors.value = {}
  actionError.value = ''
  editing.value = item
    ? { ...item }
    : {
        id: null,
        venue: venues.value[0]?.id,
        sport: null,
        name: '',
        description: '',
        price: '',
        unit: '',
        max_per_booking: 20,
        is_active: true,
        sort_order: 0,
      }
}

async function save() {
  saving.value = true
  fieldErrors.value = {}
  const i = editing.value
  try {
    await api(i.id ? `/platform/addons/${i.id}/` : '/platform/addons/', {
      method: i.id ? 'PATCH' : 'POST',
      body: {
        venue: i.venue,
        sport: i.sport || null,
        name: i.name,
        description: i.description,
        price: i.price,
        unit: i.unit,
        max_per_booking: i.max_per_booking,
        is_active: i.is_active,
        sort_order: i.sort_order,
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

async function remove(item) {
  actionError.value = ''
  try {
    await api(`/platform/addons/${item.id}/`, { method: 'DELETE' })
    await load()
  } catch (e) {
    actionError.value = e.message
  }
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Extras</h1>
    <p class="ops-sub">
      What venues sell alongside the pitch. {{ totals.items }} items across
      {{ totals.venues }} venues, {{ money(totals.value) }} sold to date. Extras are
      never part of the commission base.
    </p>

    <nav class="tabs">
      <button type="button" :aria-current="tab === 'catalogue'" @click="tab = 'catalogue'">
        Catalogue
      </button>
      <button type="button" :aria-current="tab === 'sales'" @click="tab = 'sales'">
        Sales
      </button>
    </nav>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <p v-else-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
    <div v-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <template v-else-if="tab === 'catalogue'">
      <div class="ops-bar">
        <label class="pick">
          <span>Venue</span>
          <select v-model="venueFilter">
            <option value="">Every venue</option>
            <option v-for="v in venues" :key="v.id" :value="String(v.id)">
              {{ v.name }}
            </option>
          </select>
        </label>
        <span class="grow" />
        <AppButton @click="edit(null)">Add an item</AppButton>
      </div>

      <p v-if="!shown.length" class="ops-empty">Nothing in the catalogue.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Venue</th>
            <th scope="col">Applies to</th>
            <th scope="col" class="num">Price</th>
            <th scope="col" class="num">Max</th>
            <th scope="col">Status</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="i in shown" :key="i.id">
            <th scope="row">
              {{ i.name }}
              <p v-if="i.unit" class="ops-muted">per {{ i.unit }}</p>
            </th>
            <td>{{ i.venue_name }}</td>
            <td>{{ i.sport_name || 'Every sport' }}</td>
            <td class="num mono">{{ money(i.price) }}</td>
            <td class="num mono">{{ i.max_per_booking }}</td>
            <td>
              <span class="ops-tag" :class="i.is_active ? 'good' : ''">
                {{ i.is_active ? 'on offer' : 'retired' }}
              </span>
            </td>
            <td class="act">
              <AppButton variant="secondary" @click="edit(i)">Edit</AppButton>
              <AppButton v-if="i.is_active" variant="ghost" @click="remove(i)">
                Retire
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <template v-else>
      <p v-if="!sales.length" class="ops-empty">Nothing sold yet.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">Venue</th>
            <th scope="col" class="num">Units</th>
            <th scope="col" class="num">Value</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in sales" :key="r.venue">
            <th scope="row">{{ r.venue_name }}</th>
            <td class="num mono">{{ r.units }}</td>
            <td class="num mono">{{ money(r.value) }}</td>
          </tr>
        </tbody>
      </table>
      <p class="ops-sub">
        The venue keeps all of this. Shown here so support can answer a question about a
        bill without opening the venue's own panel.
      </p>
    </template>

    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit item' : 'New item'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <label class="pick block">
          <span>Venue</span>
          <select v-model="editing.venue">
            <option v-for="v in venues" :key="v.id" :value="v.id">{{ v.name }}</option>
          </select>
        </label>
        <AppField
          v-model="editing.name"
          label="Name"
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
          <AppField v-model="editing.unit" label="One unit is" placeholder="set of 6" />
        </div>
        <label class="pick block">
          <span>Applies to</span>
          <select v-model="editing.sport">
            <option :value="null">Every sport</option>
            <option v-for="s in sports" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>
        <p v-if="fieldErrors.sport" class="ops-alert" role="alert">
          {{ fieldErrors.sport[0] }}
        </p>
        <AppField
          v-model.number="editing.max_per_booking"
          label="Most per booking"
          type="number"
          min="1"
        />
        <AppField v-model="editing.description" label="Description" />
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 4px;
  margin: 18px 0 16px;
}

.tabs button {
  padding: 7px 12px;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink-2);
  background: none;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  cursor: pointer;
}

.tabs button[aria-current='true'] {
  color: var(--ink);
  background: var(--surface);
  border-color: var(--line);
}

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

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
</style>
