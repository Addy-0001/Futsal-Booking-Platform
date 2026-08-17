<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, money, range } from '@/lib/format'
import { api } from '@/lib/api'

const route = useRoute()

const bookings = ref([])
const venues = ref([])
const loading = ref(true)
const loadError = ref('')

const q = ref(route.query.q || '')
const venue = ref('')
const status = ref('')
const date = ref('')

const selected = ref(new Set())
const confirming = ref(false)
const reason = ref('')
const working = ref(false)
const actionError = ref('')

const STATUSES = [
  ['', 'Any status'],
  ['confirmed', 'Confirmed'],
  ['completed', 'Played'],
  ['no_show', 'No show'],
  ['cancelled', 'Cancelled'],
]

let timer
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const params = new URLSearchParams()
    if (q.value) params.set('q', q.value)
    if (venue.value) params.set('venue', venue.value)
    if (status.value) params.set('status', status.value)
    if (date.value) params.set('date', date.value)
    bookings.value = await api(`/platform/bookings/?${params}`)
    selected.value = new Set()
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  venues.value = await api('/platform/venues/')
  await load()
})

watch(q, () => {
  clearTimeout(timer)
  timer = setTimeout(load, 250)
})
watch([venue, status, date], load)

function toggle(id) {
  const next = new Set(selected.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selected.value = next
}

// Only offer to cancel things that are not already cancelled.
const cancellable = computed(() =>
  bookings.value.filter((b) => selected.value.has(b.id) && b.status !== 'cancelled'),
)

function toggleAll() {
  const open = bookings.value.filter((b) => b.status !== 'cancelled')
  selected.value =
    selected.value.size === open.length ? new Set() : new Set(open.map((b) => b.id))
}

async function bulkCancel() {
  working.value = true
  actionError.value = ''
  try {
    await api('/platform/bookings/bulk-cancel/', {
      method: 'POST',
      body: { ids: [...selected.value], reason: reason.value },
    })
    confirming.value = false
    reason.value = ''
    await load()
  } catch (e) {
    actionError.value = e.message
  } finally {
    working.value = false
  }
}

async function cancelOne(booking) {
  await api(`/platform/bookings/${booking.id}/cancel/`, { method: 'POST' })
  await load()
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Bookings</h1>
    <p class="ops-sub">Every booking across every venue.</p>

    <div class="ops-bar">
      <input v-model="q" class="ops-search grow" type="search" placeholder="Name or phone" />
      <select v-model="venue" class="ops-search">
        <option value="">Every venue</option>
        <option v-for="v in venues" :key="v.id" :value="v.id">{{ v.name }}</option>
      </select>
      <select v-model="status" class="ops-search">
        <option v-for="[value, label] in STATUSES" :key="value" :value="value">
          {{ label }}
        </option>
      </select>
      <input v-model="date" class="ops-search" type="date" />
    </div>

    <p v-if="cancellable.length" class="bulk">
      {{ cancellable.length }} selected.
      <AppButton variant="secondary" @click="confirming = true">Cancel them</AppButton>
    </p>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading bookings" />

    <p v-else-if="!bookings.length" class="ops-empty">Nothing matches those filters.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col" class="pick">
            <input
              type="checkbox"
              :checked="selected.size > 0"
              aria-label="Select all"
              @change="toggleAll"
            />
          </th>
          <th scope="col">When</th>
          <th scope="col">Who</th>
          <th scope="col">Where</th>
          <th scope="col" class="num">Price</th>
          <th scope="col">Payment</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="b in bookings" :key="b.id" :class="{ off: b.status === 'cancelled' }">
          <td class="pick">
            <input
              type="checkbox"
              :checked="selected.has(b.id)"
              :disabled="b.status === 'cancelled'"
              :aria-label="`Select booking for ${b.who}`"
              @change="toggle(b.id)"
            />
          </td>
          <th scope="row">
            <span class="mono">{{ range(b.start_at, b.end_at) }}</span>
            <p class="ops-muted">{{ day(b.start_at) }}</p>
          </th>
          <td>
            {{ b.who }}
            <p v-if="b.guest_phone" class="ops-muted mono">{{ b.guest_phone }}</p>
          </td>
          <td>
            {{ b.venue_name }}
            <p class="ops-muted">{{ b.court_name }}</p>
          </td>
          <td class="num mono">{{ money(b.price) }}</td>
          <td>
            <span
              class="ops-tag"
              :class="{ good: b.payment_status === 'paid', bad: b.payment_status === 'unpaid' }"
            >
              {{ b.payment_status }}
            </span>
            <p v-if="Number(b.balance) > 0" class="ops-muted mono">
              {{ money(b.balance) }} owed
            </p>
          </td>
          <td class="act">
            <AppButton
              v-if="b.status !== 'cancelled'"
              variant="ghost"
              @click="cancelOne(b)"
            >
              Cancel
            </AppButton>
            <span v-else class="ops-tag">cancelled</span>
          </td>
        </tr>
      </tbody>
    </table>

    <AppDialog
      :open="confirming"
      title="Cancel these bookings"
      @update:open="(v) => (confirming = v)"
    >
      <p class="detail">
        {{ cancellable.length }} bookings will be cancelled. The slots are freed
        immediately and the players are not told automatically.
      </p>
      <form novalidate @submit.prevent="bulkCancel">
        <AppField
          v-model="reason"
          label="Reason"
          placeholder="Ground flooded"
          hint="Recorded in the activity log."
        />
        <p v-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
        <AppButton type="submit" :loading="working">
          Cancel {{ cancellable.length }} bookings
        </AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.pick {
  width: 1%;
}

.ops-table p {
  margin: 3px 0 0;
}

tbody tr.off {
  color: var(--ink-2);
}

.bulk {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 0 0 14px;
  padding: 9px 13px;
  font-size: 13.5px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.detail {
  margin: 0 0 14px;
  font-size: 13.5px;
  line-height: 1.6;
}
</style>
