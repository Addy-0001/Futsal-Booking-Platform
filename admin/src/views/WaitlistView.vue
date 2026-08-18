<script setup>
import { computed, ref, watch } from 'vue'

import { day, time } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const data = ref(null)
const loading = ref(false)
const loadError = ref('')

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    data.value = await api(`/admin/venues/${venueId.value}/waitlist/`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => auth.activeVenueId, load, { immediate: true })
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Waitlist</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
    </header>

    <p class="lede">
      Players waiting on slots that are already taken. If one of those bookings is
      cancelled, everyone on the list is texted at once and the first to book gets it.
      Nothing here holds a slot.
    </p>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <template v-else-if="data">
      <section class="block">
        <h2>Most wanted</h2>
        <p v-if="!data.demand.length" class="empty">
          Nobody is waiting. When your popular slots fill up, this is where the demand
          shows.
        </p>
        <ul v-else class="demand">
          <li v-for="d in data.demand" :key="`${d.court}-${d.start_at}`">
            <span class="mono when">{{ day(d.start_at) }} {{ time(d.start_at) }}</span>
            <span class="court">{{ d.court_name }}</span>
            <span class="count">{{ d.waiting }} waiting</span>
          </li>
        </ul>
      </section>

      <section v-if="data.entries.length" class="block">
        <h2>Everyone waiting</h2>
        <table>
          <thead>
            <tr>
              <th scope="col">Player</th>
              <th scope="col">Slot</th>
              <th scope="col">Court</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in data.entries" :key="e.id">
              <th scope="row">{{ e.who }}</th>
              <td class="mono">{{ day(e.start_at) }} {{ time(e.start_at) }}</td>
              <td>{{ e.court_name }}</td>
              <td>
                <span class="tag">{{ e.status === 'notified' ? 'told it is free' : e.status }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>
  </section>
</template>

<style scoped>
.bar {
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

.block {
  margin-bottom: 28px;
}

h2 {
  margin: 0 0 10px;
  font-size: 15px;
}

.demand {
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

.demand li {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 11px 14px;
  background: var(--surface);
  font-size: 14px;
}

.when {
  min-width: 150px;
}

.court {
  flex: 1;
  color: var(--ink-2);
}

.count {
  font-weight: 600;
  color: var(--accent);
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
  padding: 2px 9px;
  font-size: 11.5px;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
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
  height: 160px;
  border-radius: var(--r-md);
  background: var(--surface-2);
}
</style>
