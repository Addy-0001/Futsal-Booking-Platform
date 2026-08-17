<script setup>
import { computed, onMounted, ref } from 'vue'

import { api } from '@/lib/api'

const venues = ref([])
const loading = ref(true)
const loadError = ref('')

const totals = computed(() => ({
  venues: venues.value.length,
  courts: venues.value.reduce((n, v) => n + v.court_count, 0),
  bookings: venues.value.reduce((n, v) => n + v.upcoming_bookings, 0),
  staff: venues.value.reduce((n, v) => n + v.staff_count, 0),
}))

onMounted(async () => {
  try {
    venues.value = await api('/platform/venues/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section>
    <h1>Venues</h1>
    <p class="sub">Every venue on the platform, active or not.</p>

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
          </tr>
        </thead>
        <tbody>
          <tr v-for="v in venues" :key="v.id" :class="{ off: !v.is_active }">
            <th scope="row">
              {{ v.name }}
              <span v-if="!v.is_active" class="tag">inactive</span>
            </th>
            <td>{{ v.city || '—' }}</td>
            <td class="sports">{{ v.sports.join(', ') || '—' }}</td>
            <td class="num mono">{{ v.court_count }}</td>
            <td class="num mono">{{ v.staff_count }}</td>
            <td class="num mono">{{ v.upcoming_bookings }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

<style scoped>
h1 {
  margin: 0;
  font-size: 22px;
  letter-spacing: -0.02em;
}

.sub {
  margin: 3px 0 24px;
  font-size: 13.5px;
  color: var(--ink-2);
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
