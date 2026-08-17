<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { addDays, isoDate, money, relativeDay, time } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const date = ref(isoDate())
const courts = ref([])
const bookings = ref([])
const loading = ref(false)
const loadError = ref('')

// The slot the user clicked, plus which action they chose for it.
const active = ref(null)
const mode = ref('book')
const form = ref({ guest_name: '', guest_phone: '', notes: '', reason: '' })
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const venue = computed(() => auth.activeVenue)
const bookingById = computed(() => new Map(bookings.value.map((b) => [b.id, b])))

async function load() {
  if (!venue.value) return
  loading.value = true
  loadError.value = ''
  try {
    const [avail, list] = await Promise.all([
      api(`/venues/${venue.value.venue_slug}/availability/?date=${date.value}`),
      auth.can('booking.view')
        ? api(`/admin/venues/${venue.value.venue}/bookings/?date=${date.value}`)
        : Promise.resolve([]),
    ])
    courts.value = avail.courts
    bookings.value = list
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch([date, () => auth.activeVenueId], load, { immediate: true })

function slotClass(slot) {
  if (slot.is_available) return 'free'
  return slot.reason === 'past' ? 'past' : slot.reason
}

/** Why this slot is gone, in words a venue owner would use. */
function explain(slot, court) {
  if (slot.is_available) return 'Available'
  if (slot.reason === 'past') return 'Past'
  if (slot.reason === 'blocked') {
    return slot.held_by === court.name
      ? 'Blocked'
      : `Blocked on ${slot.held_by}, which shares this space`
  }
  const booking = bookingById.value.get(slot.booking_id)
  const who = booking ? booking.who : 'someone'
  return slot.held_by === court.name
    ? `Booked by ${who}`
    : `${slot.held_by} is booked, and shares this space`
}

function openSlot(slot, court, chosen) {
  active.value = { slot, court }
  mode.value = chosen
  form.value = { guest_name: '', guest_phone: '', notes: '', reason: '' }
  formError.value = ''
  fieldErrors.value = {}
}

const dialogTitle = computed(() => {
  if (!active.value) return ''
  const { slot, court } = active.value
  return `${court.name}, ${time(slot.start_at)} to ${time(slot.end_at)}`
})

async function submit() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const { slot, court } = active.value
  try {
    if (mode.value === 'book') {
      await api(`/admin/venues/${venue.value.venue}/bookings/`, {
        method: 'POST',
        body: {
          court: court.id,
          start_at: slot.start_at,
          end_at: slot.end_at,
          guest_name: form.value.guest_name,
          guest_phone: form.value.guest_phone,
          notes: form.value.notes,
        },
      })
    } else {
      await api(`/admin/venues/${venue.value.venue}/blocks/`, {
        method: 'POST',
        body: {
          court: court.id,
          start_at: slot.start_at,
          end_at: slot.end_at,
          reason: form.value.reason,
        },
      })
    }
    active.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function cancelBooking(id) {
  await api(`/admin/venues/${venue.value.venue}/bookings/${id}/cancel/`, { method: 'POST' })
  active.value = null
  await load()
}

const activeBooking = computed(() =>
  active.value?.slot.booking_id ? bookingById.value.get(active.value.slot.booking_id) : null,
)
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Schedule</h1>
        <p class="sub">{{ venue?.venue_name }}</p>
      </div>

      <div class="dates">
        <AppButton variant="secondary" @click="date = addDays(date, -1)">&larr;</AppButton>
        <label>
          <span class="sr">Date</span>
          <input v-model="date" type="date" class="mono" />
        </label>
        <AppButton variant="secondary" @click="date = addDays(date, 1)">&rarr;</AppButton>
        <AppButton variant="ghost" @click="date = isoDate()">Today</AppButton>
      </div>
    </header>

    <p class="rel">{{ relativeDay(date) }}</p>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading schedule" />

    <p v-else-if="!courts.length" class="empty">
      No bookable courts are open on this day. Check the venue's opening hours.
    </p>

    <div v-else class="grid">
      <article v-for="entry in courts" :key="entry.court.id" class="court">
        <header>
          <h2>{{ entry.court.name }}</h2>
          <p v-if="entry.court.format">{{ entry.court.format }}</p>
          <p v-if="entry.court.shares_space_with.length" class="shared">
            Shares space with another court
          </p>
        </header>

        <ul>
          <li v-for="slot in entry.slots" :key="slot.start_at">
            <button
              type="button"
              :class="slotClass(slot)"
              :disabled="slot.reason === 'past'"
              :title="explain(slot, entry.court)"
              @click="openSlot(slot, entry.court, slot.is_available ? 'book' : 'view')"
            >
              <span class="mono t">{{ time(slot.start_at) }}</span>
              <span class="why">{{ explain(slot, entry.court) }}</span>
              <span v-if="slot.is_available && slot.price" class="mono cost">
                {{ money(slot.price) }}
              </span>
            </button>
          </li>
        </ul>
      </article>
    </div>

    <AppDialog
      :open="!!active"
      :title="dialogTitle"
      @update:open="(v) => !v && (active = null)"
    >
      <template v-if="active">
        <!-- Taken slot: show who holds it and offer to release it. -->
        <template v-if="mode === 'view'">
          <p class="detail">{{ explain(active.slot, active.court) }}</p>
          <p v-if="activeBooking?.notes" class="detail muted">{{ activeBooking.notes }}</p>
          <p v-if="activeBooking?.guest_phone" class="detail mono muted">
            {{ activeBooking.guest_phone }}
          </p>

          <AppButton
            v-if="activeBooking && auth.can('booking.cancel')"
            variant="secondary"
            @click="cancelBooking(activeBooking.id)"
          >
            Cancel this booking
          </AppButton>
          <p v-else-if="!activeBooking" class="detail muted">
            Held from another court. Open that court to release it.
          </p>
        </template>

        <!-- Free slot: book it for a walk-in, or take it off the market. -->
        <template v-else>
          <div v-if="auth.can('slot.manage')" class="tabs" role="tablist">
            <button
              type="button"
              role="tab"
              :aria-selected="mode === 'book'"
              @click="mode = 'book'"
            >
              Book
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="mode === 'block'"
              @click="mode = 'block'"
            >
              Block
            </button>
          </div>

          <form novalidate @submit.prevent="submit">
            <template v-if="mode === 'book'">
              <AppField
                v-model="form.guest_name"
                label="Name"
                placeholder="Who is playing"
                :error="fieldErrors.guest_name?.[0] || ''"
              />
              <AppField
                v-model="form.guest_phone"
                label="Mobile number"
                type="tel"
                inputmode="numeric"
                placeholder="98XXXXXXXX"
                hint="Optional. Leave both blank to book it under your own account."
                :error="fieldErrors.guest_phone?.[0] || ''"
              />
              <AppField
                v-model="form.notes"
                label="Note"
                placeholder="Anything the team should know"
              />
            </template>

            <AppField
              v-else
              v-model="form.reason"
              label="Reason"
              placeholder="Maintenance, tournament, holiday"
            />

            <p v-if="formError" class="alert" role="alert">{{ formError }}</p>

            <AppButton type="submit" :loading="saving">
              {{ mode === 'book' ? 'Confirm booking' : 'Block this slot' }}
            </AppButton>
          </form>
        </template>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 16px;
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

.dates {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}

.dates input {
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.rel {
  margin: 18px 0 12px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-2);
}

.grid {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
}

.court {
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
  overflow: hidden;
}

.court > header {
  padding: 12px 14px;
  border-bottom: 1px solid var(--line);
}

.court h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.court header p {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.shared {
  color: var(--brand);
}

ul {
  margin: 0;
  padding: 8px;
  list-style: none;
  display: grid;
  gap: 4px;
}

li button {
  width: 100%;
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  background: var(--surface-2);
  text-align: left;
  cursor: pointer;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out);
}

li button:active:not(:disabled) {
  transform: scale(0.98);
}

li button:disabled {
  cursor: default;
  opacity: 0.55;
}

.t {
  font-size: 13px;
  font-weight: 500;
}

.why {
  font-size: 12px;
  color: var(--ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cost {
  margin-left: auto;
  flex-shrink: 0;
  font-size: 12px;
  font-weight: 500;
  color: var(--brand);
}

.free {
  background: var(--brand-soft);
}

.free .why {
  color: var(--brand);
}

.booked {
  background: var(--surface-2);
  border-color: var(--line) !important;
}

.blocked {
  background: var(--danger-soft);
}

.blocked .why {
  color: var(--danger);
}

@media (hover: hover) and (pointer: fine) {
  li button:not(:disabled):hover {
    border-color: var(--ink-2);
  }
}

.tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 16px;
  padding: 3px;
  background: var(--surface-2);
  border-radius: var(--r-sm);
}

.tabs button {
  flex: 1;
  padding: 7px;
  border: 0;
  border-radius: 6px;
  background: none;
  font-size: 13px;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.tabs button[aria-selected='true'] {
  background: var(--surface);
  font-weight: 500;
  box-shadow: var(--shadow-sm);
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.detail {
  margin: 0 0 12px;
  font-size: 14px;
}

.muted {
  color: var(--ink-2);
  font-size: 13px;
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
