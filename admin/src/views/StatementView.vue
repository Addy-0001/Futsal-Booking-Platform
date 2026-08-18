<script setup>
import { computed, ref, watch } from 'vue'

import { day, money } from '@/lib/format'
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
    data.value = await api(`/admin/venues/${venueId.value}/statement/`)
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
    <h1>Platform fees</h1>
    <p class="sub">{{ auth.activeVenue?.venue_name }}</p>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading statement" />

    <template v-else-if="data">
      <dl class="totals">
        <div>
          <dt>Your rate</dt>
          <dd class="mono">{{ data.commission_percent }}%</dd>
          <p>On bookings made through Booksal</p>
        </div>
        <div :class="{ warn: Number(data.outstanding) > 0 }">
          <dt>Not yet invoiced</dt>
          <dd class="mono">{{ money(data.outstanding) }}</dd>
          <p>Since your last settlement</p>
        </div>
      </dl>

      <p class="note">
        You are only charged on bookings players made through Booksal. Anything you
        booked at your own counter is yours, and never appears here.
      </p>

      <h2>Settlements</h2>
      <p v-if="!data.settlements.length" class="empty">Nothing invoiced yet.</p>
      <ul v-else class="list">
        <li v-for="s in data.settlements" :key="s.id">
          <div>
            <p class="name mono">{{ money(s.total) }}</p>
            <p class="meta mono">{{ s.period_start }} to {{ s.period_end }}</p>
          </div>
          <span class="tag" :class="s.status">{{ s.status }}</span>
        </li>
      </ul>

      <h2>Since your last settlement</h2>
      <p v-if="!data.recent_entries.length" class="empty">Nothing owing.</p>
      <table v-else>
        <thead>
          <tr>
            <th scope="col">Booking</th>
            <th scope="col" class="num">Value</th>
            <th scope="col" class="num">Rate</th>
            <th scope="col" class="num">Fee</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in data.recent_entries" :key="e.id">
            <th scope="row">
              {{ e.who || 'Adjustment' }}
              <p v-if="e.booked_for" class="meta">{{ day(e.booked_for) }}</p>
              <p v-if="e.note" class="meta">{{ e.note }}</p>
            </th>
            <td class="num mono">{{ money(e.basis_amount) }}</td>
            <td class="num mono">{{ e.rate_percent }}%</td>
            <td class="num mono" :class="{ credit: Number(e.amount) < 0 }">
              {{ money(e.amount) }}
            </td>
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
  margin: 2px 0 22px;
  font-size: 13.5px;
  color: var(--ink-2);
}

h2 {
  margin: 28px 0 12px;
  font-size: 14px;
  font-weight: 600;
}

.totals {
  margin: 0;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

.totals > div {
  padding: 14px 16px;
  background: var(--surface);
}

.totals .warn dd {
  color: var(--accent);
}

dt {
  font-size: 12.5px;
  color: var(--ink-2);
}

dd {
  margin: 4px 0 0;
  font-size: 22px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.totals p {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: var(--ink-2);
}

.note {
  margin: 14px 0 0;
  max-width: 62ch;
  font-size: 13px;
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

.name {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}

.meta {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.tag {
  margin-left: auto;
  padding: 2px 9px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.tag.paid {
  background: var(--brand-soft);
  color: var(--brand);
}

.tag.issued {
  background: var(--danger-soft);
  color: var(--danger);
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

.num {
  text-align: right;
  width: 1%;
  white-space: nowrap;
}

.credit {
  color: var(--brand);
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
  padding: 28px 16px;
  text-align: center;
  color: var(--ink-2);
  font-size: 13.5px;
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.skeleton {
  height: 200px;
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
