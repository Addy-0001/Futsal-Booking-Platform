<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import { day, isoDate, range } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const date = ref(isoDate())
const includeCancelled = ref(false)
const bookings = ref([])
const loading = ref(false)
const loadError = ref('')

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    bookings.value = await api(
      `/admin/venues/${venueId.value}/bookings/?date=${date.value}` +
        (includeCancelled.value ? '&include_cancelled=true' : ''),
    )
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch([date, includeCancelled, () => auth.activeVenueId], load, { immediate: true })

async function cancel(booking) {
  await api(`/admin/venues/${venueId.value}/bookings/${booking.id}/cancel/`, { method: 'POST' })
  await load()
}

async function setStatus(booking, status) {
  await api(`/admin/venues/${venueId.value}/bookings/${booking.id}/status/`, {
    method: 'POST',
    body: { status },
  })
  await load()
}
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Bookings</h1>
        <p class="sub">{{ day(`${date}T12:00:00`) }}</p>
      </div>
      <label class="date">
        <span class="sr">Date</span>
        <input v-model="date" type="date" class="mono" />
      </label>
      <label class="check">
        <input v-model="includeCancelled" type="checkbox" />
        <span>Show cancelled</span>
      </label>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading bookings" />

    <p v-else-if="!bookings.length" class="empty">Nothing booked on this day yet.</p>

    <ul v-else class="list">
      <li v-for="b in bookings" :key="b.id" :class="{ off: b.status === 'cancelled' }">
        <span class="mono when">{{ range(b.start_at, b.end_at) }}</span>
        <div class="what">
          <p class="who">
            {{ b.who }}
            <span v-if="b.status !== 'confirmed'" class="tag">{{ b.status }}</span>
            <span v-if="b.source === 'counter'" class="tag muted">walk-in</span>
          </p>
          <p class="meta">
            {{ b.court_name }}
            <template v-if="b.guest_phone">
              &middot; <span class="mono">{{ b.guest_phone }}</span>
            </template>
          </p>
          <p v-if="b.notes" class="meta">{{ b.notes }}</p>
        </div>

        <div v-if="auth.can('booking.cancel') && b.status === 'confirmed'" class="actions">
          <AppButton variant="ghost" @click="setStatus(b, 'completed')">Played</AppButton>
          <AppButton variant="ghost" @click="setStatus(b, 'no_show')">No show</AppButton>
          <AppButton variant="secondary" @click="cancel(b)">Cancel</AppButton>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  margin-bottom: 20px;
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

.check {
  display: flex;
  align-items: center;
  gap: 7px;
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
  align-items: flex-start;
  gap: 16px;
  padding: 12px 14px;
  background: var(--surface);
}

.list li.off {
  color: var(--ink-2);
}

.list li.off .who {
  text-decoration: line-through;
}

.when {
  flex-shrink: 0;
  padding-top: 1px;
  font-size: 13px;
  font-weight: 500;
}

.who {
  margin: 0;
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.tag {
  padding: 2px 7px;
  font-size: 11.5px;
  border-radius: var(--r-full);
  background: var(--danger-soft);
  color: var(--danger);
}

.tag.muted {
  background: var(--surface-2);
  color: var(--ink-2);
}

.meta {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.actions {
  margin-left: auto;
  display: flex;
  gap: 4px;
  flex-shrink: 0;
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
  padding: 40px 16px;
  text-align: center;
  color: var(--ink-2);
  font-size: 14px;
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.skeleton {
  height: 180px;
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
