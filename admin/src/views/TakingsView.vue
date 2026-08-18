<script setup>
import { computed, ref, watch } from 'vue'

import { isoDate, money, relativeDay, time } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const date = ref(isoDate())
const data = ref(null)
const loading = ref(false)
const loadError = ref('')

const venueId = computed(() => auth.activeVenue?.venue)

const METHODS = {
  cash: 'Cash',
  esewa: 'eSewa',
  khalti: 'Khalti',
  bank: 'Bank transfer',
  other: 'Other',
}

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    data.value = await api(`/admin/venues/${venueId.value}/takings/?date=${date.value}`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch([date, () => auth.activeVenueId], load, { immediate: true })

const methodRows = computed(() =>
  Object.entries(data.value?.by_method ?? {}).map(([key, total]) => ({
    label: METHODS[key] ?? key,
    total,
  })),
)
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Takings</h1>
        <p class="sub">{{ relativeDay(date) }}</p>
      </div>
      <label class="date">
        <span class="sr">Date</span>
        <input v-model="date" type="date" class="mono" />
      </label>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading takings" />

    <template v-else-if="data">
      <dl class="totals">
        <div>
          <dt>Booked</dt>
          <dd class="mono">{{ money(data.expected) }}</dd>
          <p v-if="Number(data.addons_value) > 0">
            {{ money(data.court_value) }} court, {{ money(data.addons_value) }} extras
          </p>
          <p v-else>Value of the games played today</p>
        </div>
        <div>
          <dt>Collected</dt>
          <dd class="mono">{{ money(data.collected) }}</dd>
          <p>Against today's games, advances included</p>
        </div>
        <div :class="{ warn: Number(data.outstanding_total) > 0 }">
          <dt>Outstanding</dt>
          <dd class="mono">{{ money(data.outstanding_total) }}</dd>
          <p>Still to collect</p>
        </div>
        <div>
          <dt>Through the counter</dt>
          <dd class="mono">{{ money(data.taken_today) }}</dd>
          <p>Everything taken today, any game</p>
        </div>
      </dl>

      <div class="cols">
        <section class="panel">
          <h2>By method</h2>
          <p v-if="!methodRows.length" class="empty">Nothing collected yet.</p>
          <ul v-else class="rows">
            <li v-for="m in methodRows" :key="m.label">
              <span>{{ m.label }}</span>
              <span class="mono">{{ money(m.total) }}</span>
            </li>
          </ul>
        </section>

        <section class="panel">
          <h2>Still to collect</h2>
          <p v-if="!data.outstanding.length" class="empty ok">Everything is settled.</p>
          <ul v-else class="rows">
            <li v-for="o in data.outstanding" :key="o.id">
              <div>
                <p class="who">{{ o.who }}</p>
                <p class="meta mono">
                  {{ time(o.start_at) }} &middot; {{ o.court }}
                  <template v-if="Number(o.addons_total) > 0">
                    &middot; incl. {{ money(o.addons_total) }} extras
                  </template>
                </p>
              </div>
              <span class="mono owed">{{ money(o.balance) }}</span>
            </li>
          </ul>
        </section>
      </div>

      <p class="note">
        Record payments from the Bookings screen. Booksal does not process money, so
        these figures are what your staff logged.
      </p>
    </template>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: center;
  gap: 14px;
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

.date input {
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.totals {
  margin: 0 0 22px;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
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
  font-size: 22px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.totals p {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: var(--ink-2);
}

.cols {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
}

.panel {
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
  overflow: hidden;
}

h2 {
  margin: 0;
  padding: 12px 14px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-2);
  border-bottom: 1px solid var(--line);
}

.rows {
  margin: 0;
  padding: 0;
  list-style: none;
}

.rows li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--line);
  font-size: 14px;
}

.rows li:last-child {
  border-bottom: 0;
}

.rows li > span:last-child {
  margin-left: auto;
  font-weight: 500;
}

.who {
  margin: 0;
  font-size: 14px;
}

.meta {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--ink-2);
}

.owed {
  margin-left: auto;
  color: var(--danger);
  font-weight: 500;
}

.empty {
  margin: 0;
  padding: 24px 14px;
  text-align: center;
  font-size: 13.5px;
  color: var(--ink-2);
}

.empty.ok {
  color: var(--brand);
}

.note {
  margin-top: 20px;
  max-width: 60ch;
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
  height: 260px;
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

.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
</style>
