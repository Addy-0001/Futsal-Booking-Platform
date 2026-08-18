<script setup>
import { computed, onMounted, ref, watch } from 'vue'

import { money } from '@/lib/format'
import { api } from '@/lib/api'

const rows = ref([])
const days = ref(30)
const loading = ref(true)
const loadError = ref('')

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const r = await api(`/platform/analytics/?days=${days.value}`)
    rows.value = r.venues
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(days, load)

const totals = computed(() => ({
  bookings: rows.value.reduce((n, r) => n + r.bookings, 0),
  value: rows.value.reduce((n, r) => n + Number(r.booked_value), 0),
  collected: rows.value.reduce((n, r) => n + Number(r.collected), 0),
}))
</script>

<template>
  <section>
    <h1 class="ops-h1">Analytics</h1>
    <p class="ops-sub">
      Every venue side by side. {{ totals.bookings }} games worth
      {{ money(totals.value) }}, {{ money(totals.collected) }} collected. Worked out from
      bookings and payments on read, so nothing here can drift from the ledger.
    </p>

    <div class="ops-bar">
      <label class="pick">
        <span>Window</span>
        <select v-model.number="days">
          <option :value="7">Last 7 days</option>
          <option :value="30">Last 30 days</option>
          <option :value="90">Last 90 days</option>
          <option :value="365">Last year</option>
        </select>
      </label>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <p v-else-if="!rows.length" class="ops-empty">No active venues.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Venue</th>
          <th scope="col" class="num">Games</th>
          <th scope="col" class="num">Booked</th>
          <th scope="col" class="num">Collected</th>
          <th scope="col" class="num">Cancelled</th>
          <th scope="col" class="num">Via Booksal</th>
          <th scope="col" class="num">Rating</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in rows" :key="r.venue">
          <th scope="row">{{ r.venue_name }}</th>
          <td class="num mono">{{ r.bookings }}</td>
          <td class="num mono">{{ money(r.booked_value) }}</td>
          <td class="num mono">{{ money(r.collected) }}</td>
          <td class="num mono" :class="{ bad: r.cancellation_rate > 20 }">
            {{ r.cancellation_rate }}%
          </td>
          <td class="num mono">{{ r.online_share }}%</td>
          <td class="num mono">{{ r.rating ?? '—' }}</td>
        </tr>
      </tbody>
    </table>

    <p class="ops-sub">
      <strong>Via Booksal</strong> is the share of each venue's games that came through the
      platform rather than their counter. It is the number that justifies the commission.
    </p>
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

.bad {
  color: var(--danger);
  font-weight: 600;
}
</style>
