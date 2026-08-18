<script setup>
import { computed, ref, watch } from 'vue'

import { day, money } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const data = ref(null)
const days = ref(30)
const loading = ref(false)
const loadError = ref('')

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    data.value = await api(`/admin/venues/${venueId.value}/analytics/?days=${days.value}`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch([days, () => auth.activeVenueId], load, { immediate: true })

/** Busiest cell in the grid, so every other cell can be shaded against it. */
const busiest = computed(() =>
  Math.max(1, ...(data.value?.peak.rows ?? []).flatMap((r) => r.counts)),
)

const peakWeeks = computed(() => Math.max(1, ...(data.value?.trend ?? []).map((b) => Number(b.value))))

const hourLabel = (h) => `${String(h).padStart(2, '0')}`
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Analytics</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
      <label class="pick">
        <span class="sr">Window</span>
        <select v-model.number="days">
          <option :value="7">Last 7 days</option>
          <option :value="30">Last 30 days</option>
          <option :value="90">Last 90 days</option>
          <option :value="365">Last year</option>
        </select>
      </label>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <template v-else-if="data">
      <dl class="totals">
        <div>
          <dt>Games played</dt>
          <dd>{{ data.headline.bookings }}</dd>
          <p>{{ data.headline.online_share }}% booked through Booksal</p>
        </div>
        <div>
          <dt>Booked value</dt>
          <dd class="mono">{{ money(data.headline.booked_value) }}</dd>
          <p>{{ money(data.headline.collected) }} collected</p>
        </div>
        <div :class="{ warn: Number(data.headline.outstanding) > 0 }">
          <dt>Outstanding</dt>
          <dd class="mono">{{ money(data.headline.outstanding) }}</dd>
          <p>Still to collect</p>
        </div>
        <div :class="{ warn: data.headline.cancellation_rate > 20 }">
          <dt>Cancellations</dt>
          <dd>{{ data.headline.cancellation_rate }}%</dd>
          <p>{{ data.headline.cancelled }} cancelled, {{ data.headline.no_shows }} no-shows</p>
        </div>
        <div>
          <dt>Rating</dt>
          <dd>{{ data.rating.average ?? '—' }}</dd>
          <p>{{ data.rating.count }} review{{ data.rating.count === 1 ? '' : 's' }}</p>
        </div>
      </dl>

      <section class="block">
        <h2>When people play</h2>
        <p v-if="!data.peak.busiest" class="empty">
          Not enough games yet to see a pattern.
        </p>
        <template v-else>
          <p class="note">
            Busiest is <strong>{{ data.peak.busiest.weekday }} at
            {{ hourLabel(data.peak.busiest.hour) }}:00</strong>, {{ data.peak.busiest.bookings }}
            games over the last 90 days. Darker means busier.
          </p>
          <div class="grid" role="table" aria-label="Bookings by weekday and hour">
            <div class="ghead" role="row">
              <span />
              <span v-for="h in data.peak.hours" :key="h" class="hour">{{ hourLabel(h) }}</span>
            </div>
            <div v-for="row in data.peak.rows" :key="row.weekday" class="grow" role="row">
              <span class="dayname">{{ row.name.slice(0, 3) }}</span>
              <span
                v-for="(count, i) in row.counts"
                :key="i"
                class="cell"
                :style="{ opacity: count ? 0.15 + (count / busiest) * 0.85 : 0 }"
                :title="`${row.name} ${hourLabel(data.peak.hours[i])}:00 — ${count}`"
              >
                <span class="sr">{{ count }}</span>
              </span>
            </div>
          </div>
        </template>
      </section>

      <section class="block">
        <h2>Revenue by week</h2>
        <ul class="trend">
          <li v-for="b in data.trend" :key="b.week_of">
            <span
              class="bar2"
              :style="{ height: `${Math.max(2, (Number(b.value) / peakWeeks) * 100)}%` }"
              :title="`${b.week_of}: ${money(b.value)}`"
            />
            <span class="wk">{{ b.week_of.slice(5) }}</span>
          </li>
        </ul>
      </section>

      <div class="cols">
        <section class="block">
          <h2>Who keeps coming back</h2>
          <p v-if="!data.loyal.length" class="empty">No named players yet.</p>
          <ul v-else class="rows">
            <li v-for="p in data.loyal" :key="p.user">
              <div>
                <p class="who">{{ p.name }}</p>
                <p class="meta mono">
                  {{ p.phone }} &middot; last played {{ day(p.last_played) }}
                </p>
              </div>
              <span class="mono">{{ p.bookings }} games &middot; {{ money(p.spend) }}</span>
            </li>
          </ul>
        </section>

        <section class="block">
          <h2>Court use</h2>
          <p v-if="!data.courts.length" class="empty">Nothing booked yet.</p>
          <ul v-else class="rows">
            <li v-for="c in data.courts" :key="c.court">
              <span>{{ c.name }}</span>
              <span class="mono">{{ c.bookings }} games &middot; {{ money(c.value) }}</span>
            </li>
          </ul>
        </section>
      </div>

      <p class="note">
        Every figure here is worked out from your bookings and payments when you open the
        page, so it can never disagree with your takings.
      </p>
    </template>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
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

.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}

.pick select {
  padding: 8px 11px;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.totals {
  margin: 0 0 26px;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 1px;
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
  margin: 3px 0 0;
  font-size: 12px;
  color: var(--ink-2);
}

.block {
  margin-bottom: 28px;
}

h2 {
  margin: 0 0 10px;
  font-size: 15px;
}

.note {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--ink-2);
}

.grid {
  display: grid;
  gap: 3px;
  overflow-x: auto;
}

.ghead,
.grow {
  display: grid;
  grid-template-columns: 42px repeat(auto-fit, minmax(0, 1fr));
  gap: 3px;
  align-items: center;
}

.hour,
.dayname {
  font-size: 11px;
  color: var(--ink-2);
  text-align: center;
}

.dayname {
  text-align: left;
}

.cell {
  height: 22px;
  border-radius: 3px;
  background: var(--brand);
  min-width: 14px;
}

.trend {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  align-items: flex-end;
  gap: 6px;
  height: 140px;
}

.trend li {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  height: 100%;
  gap: 5px;
}

.bar2 {
  width: 100%;
  background: var(--brand);
  border-radius: 3px 3px 0 0;
}

.wk {
  font-size: 10.5px;
  color: var(--ink-2);
}

.cols {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 20px;
}

.rows {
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

.rows li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 14px;
  background: var(--surface);
  font-size: 13.5px;
}

.who {
  margin: 0;
  font-weight: 500;
}

.meta {
  margin: 2px 0 0;
  font-size: 12px;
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
  height: 300px;
  border-radius: var(--r-md);
  background: var(--surface-2);
}
</style>
