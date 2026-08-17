<script setup>
import { computed, onMounted, ref } from 'vue'

import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const rows = ref([])
const loading = ref(true)
const loadError = ref('')

const money = (v) =>
  `Rs. ${Number(v ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`

const totals = computed(() => ({
  booked: rows.value.reduce((n, r) => n + Number(r.booked_value), 0),
  collected: rows.value.reduce((n, r) => n + Number(r.collected), 0),
  outstanding: rows.value.reduce((n, r) => n + Number(r.outstanding), 0),
}))

// Venues taking bookings with no rates set are the ones to chase: their
// bookings are recorded with no price at all.
const unpriced = computed(() => rows.value.filter((r) => !r.has_pricing && r.bookings > 0))

onMounted(async () => {
  try {
    rows.value = await api('/platform/revenue/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section>
    <h1>Revenue</h1>
    <p class="sub">Booked value against what venues report collecting.</p>

    <p v-if="!auth.canSeeRevenue" class="alert">
      Revenue is restricted to platform admins.
    </p>

    <template v-else>
      <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
      <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading revenue" />

      <template v-else>
        <dl class="totals">
          <div>
            <dt>Booked</dt>
            <dd class="mono">{{ money(totals.booked) }}</dd>
          </div>
          <div>
            <dt>Collected</dt>
            <dd class="mono">{{ money(totals.collected) }}</dd>
          </div>
          <div :class="{ warn: totals.outstanding > 0 }">
            <dt>Outstanding</dt>
            <dd class="mono">{{ money(totals.outstanding) }}</dd>
          </div>
        </dl>

        <p v-if="unpriced.length" class="notice">
          {{ unpriced.map((v) => v.name).join(', ') }}
          {{ unpriced.length === 1 ? 'is' : 'are' }} taking bookings with no rates set, so
          those bookings carry no price.
        </p>

        <table>
          <thead>
            <tr>
              <th scope="col">Venue</th>
              <th scope="col">City</th>
              <th scope="col" class="num">Bookings</th>
              <th scope="col" class="num">Booked</th>
              <th scope="col" class="num">Collected</th>
              <th scope="col" class="num">Outstanding</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.id">
              <th scope="row">
                {{ r.name }}
                <span v-if="!r.has_pricing" class="tag">no rates</span>
              </th>
              <td>{{ r.city || '—' }}</td>
              <td class="num mono">{{ r.bookings }}</td>
              <td class="num mono">{{ money(r.booked_value) }}</td>
              <td class="num mono">{{ money(r.collected) }}</td>
              <td class="num mono" :class="{ owed: Number(r.outstanding) > 0 }">
                {{ money(r.outstanding) }}
              </td>
            </tr>
          </tbody>
        </table>

        <p class="note">
          Booksal does not process payments. These figures come from what venue staff
          recorded, so they reflect reported cash rather than settled funds.
        </p>
      </template>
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
  margin: 0 0 20px;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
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
  color: var(--danger);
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

.notice {
  margin: 0 0 18px;
  padding: 10px 13px;
  font-size: 13px;
  background: var(--surface-2);
  border-radius: var(--r-sm);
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

.num {
  text-align: right;
  width: 1%;
  white-space: nowrap;
}

.owed {
  color: var(--danger);
}

.tag {
  margin-left: 8px;
  padding: 2px 7px;
  font-size: 11.5px;
  font-weight: 400;
  border-radius: var(--r-full);
  background: var(--danger-soft);
  color: var(--danger);
}

.note {
  margin-top: 18px;
  max-width: 62ch;
  font-size: 13px;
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
