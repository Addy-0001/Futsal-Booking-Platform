<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import { day, time } from '@/lib/format'
import { api } from '@/lib/api'

const entries = ref([])
const loading = ref(true)
const loadError = ref('')
const filter = ref('')

const STATUS_CLASS = { waiting: 'warn', notified: 'good', booked: 'good', expired: '', left: '' }

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    entries.value = await api('/platform/waitlist/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

const shown = computed(() =>
  filter.value ? entries.value.filter((e) => e.status === filter.value) : entries.value,
)

const counts = computed(() => ({
  open: entries.value.filter((e) => e.is_open).length,
  converted: entries.value.filter((e) => e.status === 'booked').length,
}))

async function remove(entry) {
  await api(`/platform/waitlist/${entry.id}/`, { method: 'DELETE' })
  await load()
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Waitlist</h1>
    <p class="ops-sub">
      Players queueing for slots somebody else has. {{ counts.open }} open,
      {{ counts.converted }} have converted into bookings. An entry reserves nothing.
    </p>

    <div class="ops-bar">
      <label class="pick">
        <span>Show</span>
        <select v-model="filter">
          <option value="">Everything</option>
          <option value="waiting">Waiting</option>
          <option value="notified">Told it is free</option>
          <option value="booked">Booked it</option>
          <option value="expired">Expired</option>
          <option value="left">Left</option>
        </select>
      </label>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <p v-else-if="!shown.length" class="ops-empty">Nothing here.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Player</th>
          <th scope="col">Slot</th>
          <th scope="col">Venue</th>
          <th scope="col">Status</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="e in shown" :key="e.id">
          <th scope="row">{{ e.who }}</th>
          <td class="mono">
            {{ day(e.start_at) }} {{ time(e.start_at) }}
            <p class="ops-muted">{{ e.court_name }}</p>
          </td>
          <td>{{ e.venue_name }}</td>
          <td>
            <span class="ops-tag" :class="STATUS_CLASS[e.status]">{{ e.status }}</span>
          </td>
          <td class="act">
            <AppButton v-if="e.is_open" variant="ghost" @click="remove(e)">Remove</AppButton>
          </td>
        </tr>
      </tbody>
    </table>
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

.pick select {
  padding: 7px 10px;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}
</style>
