<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, isoDate, money, range } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const date = ref(isoDate())
const includeCancelled = ref(false)
const bookings = ref([])
const loading = ref(false)
const loadError = ref('')

const paying = ref(null)
const form = ref({ amount: '', method: 'cash', is_advance: false, note: '' })
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const venueId = computed(() => auth.activeVenue?.venue)

const METHODS = [
  ['cash', 'Cash'],
  ['esewa', 'eSewa'],
  ['khalti', 'Khalti'],
  ['bank', 'Bank transfer'],
  ['other', 'Other'],
]

const STATUS_LABEL = {
  paid: 'Paid',
  partial: 'Part paid',
  unpaid: 'Unpaid',
  unpriced: 'No price set',
}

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

function openPayment(booking) {
  paying.value = booking
  formError.value = ''
  fieldErrors.value = {}
  // Default to whatever is still owed: the common case is settling in full.
  form.value = {
    amount: booking.balance > 0 ? String(booking.balance) : '',
    method: 'cash',
    is_advance: booking.payment_status === 'unpaid' && Number(booking.advance_due) > 0,
    note: '',
  }
}

// Extras at the counter -----------------------------------------------------

const ordering = ref(null)
const catalogue = ref([])
const basket = ref({})

async function openExtras(booking) {
  formError.value = ''
  ordering.value = booking
  basket.value = Object.fromEntries(booking.addons.map((a) => [a.addon, a.quantity]))
  try {
    catalogue.value = await api(`/courts/${booking.court}/addons/`, { auth: false })
  } catch (e) {
    formError.value = e.message
  }
}

const basketTotal = computed(() =>
  catalogue.value.reduce(
    (sum, item) => sum + Number(item.price) * (basket.value[item.id] || 0),
    0,
  ),
)

function bump(item, by) {
  const next = (basket.value[item.id] || 0) + by
  basket.value = {
    ...basket.value,
    [item.id]: Math.max(0, Math.min(next, item.max_per_booking)),
  }
}

async function saveExtras() {
  saving.value = true
  formError.value = ''
  try {
    await api(
      `/admin/venues/${venueId.value}/bookings/${ordering.value.id}/addons/`,
      {
        method: 'POST',
        body: {
          addons: Object.entries(basket.value)
            .filter(([, q]) => q > 0)
            .map(([addon, quantity]) => ({ addon: Number(addon), quantity })),
        },
      },
    )
    ordering.value = null
    await load()
  } catch (e) {
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

// Splitting the bill ---------------------------------------------------------

const splitting = ref(null)
const ways = ref(4)
const parts = ref([])
const splitError = ref('')

async function openSplit(booking) {
  splitting.value = booking
  ways.value = 4
  splitError.value = ''
  await loadSplit()
}

/** The server does the arithmetic, so rounding has one implementation. */
async function loadSplit() {
  splitError.value = ''
  try {
    const r = await api(
      `/admin/venues/${venueId.value}/bookings/${splitting.value.id}/split/?ways=${ways.value}`,
    )
    parts.value = r.parts.map((amount, i) => ({
      amount: String(amount),
      name: '',
      method: 'cash',
      key: i,
    }))
  } catch (e) {
    splitError.value = e.message
    parts.value = []
  }
}

const splitTotal = computed(() =>
  parts.value.reduce((sum, p) => sum + (Number(p.amount) || 0), 0),
)

const splitShort = computed(() => Number(splitting.value?.balance || 0) - splitTotal.value)

async function saveSplit() {
  saving.value = true
  splitError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/bookings/${splitting.value.id}/split/`, {
      method: 'POST',
      body: { parts: parts.value.map(({ amount, name, method }) => ({ amount, name, method })) },
    })
    splitting.value = null
    await load()
  } catch (e) {
    splitError.value = e.message
  } finally {
    saving.value = false
  }
}

async function recordPayment() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  try {
    await api(`/admin/venues/${venueId.value}/payments/`, {
      method: 'POST',
      body: { booking: paying.value.id, ...form.value },
    })
    paying.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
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
          <p v-if="b.addons.length" class="meta extras">
            <span v-for="a in b.addons" :key="a.id">
              {{ a.quantity }} &times; {{ a.name_at_time }}
            </span>
          </p>
        </div>

        <div class="pay" :class="b.payment_status">
          <p class="amount mono">{{ money(b.total_due) }}</p>
          <p v-if="Number(b.addons_total) > 0" class="state">
            {{ money(b.price) }} court + {{ money(b.addons_total) }} extras
          </p>
          <p class="state">
            {{ STATUS_LABEL[b.payment_status] }}
            <template v-if="b.payment_status === 'partial'">
              &middot; {{ money(b.balance) }} left
            </template>
          </p>
          <p v-if="b.payment_status === 'unpaid' && Number(b.advance_due) > 0" class="state">
            {{ money(b.advance_due) }} advance expected
          </p>
        </div>

        <div class="actions">
          <AppButton
            v-if="auth.can('payment.record') && b.status !== 'cancelled' && Number(b.balance) > 0"
            variant="secondary"
            @click="openPayment(b)"
          >
            Take payment
          </AppButton>
          <AppButton
            v-if="auth.can('payment.record') && b.status !== 'cancelled' && Number(b.balance) > 0"
            variant="ghost"
            @click="openSplit(b)"
          >
            Split
          </AppButton>
          <AppButton
            v-if="auth.can('booking.create') && b.status !== 'cancelled'"
            variant="ghost"
            @click="openExtras(b)"
          >
            Extras
          </AppButton>
          <template v-if="auth.can('booking.cancel') && b.status === 'confirmed'">
            <AppButton variant="ghost" @click="setStatus(b, 'completed')">Played</AppButton>
            <AppButton variant="ghost" @click="cancel(b)">Cancel</AppButton>
          </template>
        </div>
      </li>
    </ul>

    <AppDialog
      :open="!!splitting"
      title="Split the bill"
      @update:open="(v) => !v && (splitting = null)"
    >
      <template v-if="splitting">
        <p class="detail">
          {{ splitting.who }} &middot; {{ money(splitting.balance) }} still to collect.
        </p>
        <label class="ways">
          <span>Between</span>
          <input v-model.number="ways" type="number" min="2" max="30" @change="loadSplit" />
          <span>people</span>
        </label>

        <ul class="parts">
          <li v-for="(p, i) in parts" :key="p.key">
            <input
              v-model="p.name"
              type="text"
              class="pname"
              :placeholder="`Player ${i + 1}`"
              :aria-label="`Name for part ${i + 1}`"
            />
            <input
              v-model="p.amount"
              type="number"
              min="0"
              class="pamt mono"
              :aria-label="`Amount for part ${i + 1}`"
            />
            <select v-model="p.method" :aria-label="`Method for part ${i + 1}`">
              <option v-for="[value, label] in METHODS" :key="value" :value="value">
                {{ label }}
              </option>
            </select>
          </li>
        </ul>

        <p class="tally" :class="{ short: Math.abs(splitShort) > 0.5 }">
          {{ money(splitTotal) }} of {{ money(splitting.balance) }}
          <template v-if="Math.abs(splitShort) > 0.5">
            &middot; {{ splitShort > 0 ? `${money(splitShort)} short` : `${money(-splitShort)} over` }}
          </template>
        </p>

        <p v-if="splitError" class="alert" role="alert">{{ splitError }}</p>
        <AppButton :loading="saving" :disabled="!parts.length" @click="saveSplit">
          Record {{ parts.length }} payments
        </AppButton>
      </template>
    </AppDialog>

    <AppDialog
      :open="!!ordering"
      title="Extras"
      @update:open="(v) => !v && (ordering = null)"
    >
      <template v-if="ordering">
        <p class="detail">{{ ordering.who }} &middot; {{ ordering.court_name }}</p>
        <p v-if="!catalogue.length" class="detail">
          This venue has nothing on offer for that sport yet. Add items under Extras.
        </p>
        <ul v-else class="basket">
          <li v-for="item in catalogue" :key="item.id">
            <div>
              <p class="item">{{ item.label }}</p>
              <p class="meta mono">{{ money(item.price) }}</p>
            </div>
            <div class="stepper">
              <button type="button" :disabled="!basket[item.id]" @click="bump(item, -1)">
                &minus;
              </button>
              <span class="mono qty">{{ basket[item.id] || 0 }}</span>
              <button
                type="button"
                :disabled="(basket[item.id] || 0) >= item.max_per_booking"
                @click="bump(item, 1)"
              >
                +
              </button>
            </div>
          </li>
        </ul>
        <p v-if="formError" class="alert" role="alert">{{ formError }}</p>
        <AppButton v-if="catalogue.length" :loading="saving" @click="saveExtras">
          Save &middot; {{ money(basketTotal) }}
        </AppButton>
      </template>
    </AppDialog>

    <AppDialog
      :open="!!paying"
      title="Record a payment"
      @update:open="(v) => !v && (paying = null)"
    >
      <template v-if="paying">
        <p class="detail">
          {{ paying.who }} &middot; {{ paying.court_name }}<br />
          <span class="muted">
            {{ money(paying.price) }} total, {{ money(paying.amount_paid) }} paid so far
          </span>
        </p>

        <form novalidate @submit.prevent="recordPayment">
          <AppField
            v-model="form.amount"
            label="Amount received"
            type="number"
            min="1"
            step="10"
            :hint="`${money(paying.balance)} outstanding`"
            :error="fieldErrors.amount?.[0] || ''"
            required
          />

          <label class="select">
            <span>Method</span>
            <select v-model="form.method">
              <option v-for="[value, label] in METHODS" :key="value" :value="value">
                {{ label }}
              </option>
            </select>
          </label>

          <label class="check">
            <input v-model="form.is_advance" type="checkbox" />
            <span>This is an advance to hold the slot</span>
          </label>

          <AppField v-model="form.note" label="Note" placeholder="Optional" />

          <p v-if="formError" class="alert" role="alert">{{ formError }}</p>

          <AppButton type="submit" :loading="saving">Record payment</AppButton>
        </form>

        <div v-if="paying.payments.length" class="history">
          <h3>Already recorded</h3>
          <ul>
            <li v-for="p in paying.payments" :key="p.id">
              <span class="mono">{{ money(p.amount) }}</span>
              <span class="muted">
                {{ p.method }}<template v-if="p.is_advance">, advance</template>
                <template v-if="p.recorded_by_name"> &middot; {{ p.recorded_by_name }}</template>
              </span>
            </li>
          </ul>
        </div>
      </template>
    </AppDialog>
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
  flex-wrap: wrap;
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

.what {
  min-width: 140px;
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

.pay {
  min-width: 130px;
  text-align: right;
  margin-left: auto;
}

.amount {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.state {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--ink-2);
}

.pay.paid .amount {
  color: var(--brand);
}

.pay.unpaid .state,
.pay.partial .state {
  color: var(--danger);
}

.actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
  flex-wrap: wrap;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.select {
  display: grid;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

.select select {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.ways {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
  color: var(--ink-2);
}

.ways input {
  width: 70px;
  padding: 7px 9px;
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.parts {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 6px;
  max-height: 46vh;
  overflow-y: auto;
}

.parts li {
  display: grid;
  grid-template-columns: 1fr 90px 96px;
  gap: 6px;
}

.parts input,
.parts select {
  padding: 7px 9px;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  min-width: 0;
}

.pamt {
  text-align: right;
}

.tally {
  margin: 0;
  font-size: 13.5px;
  font-weight: 500;
}

.tally.short {
  color: var(--accent);
}

.extras {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
}

.basket {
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

.basket li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 10px 12px;
  background: var(--surface);
}

.item {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
}

.stepper {
  display: flex;
  align-items: center;
  gap: 4px;
}

.stepper button {
  width: 30px;
  height: 30px;
  font: inherit;
  font-size: 16px;
  line-height: 1;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  cursor: pointer;
}

.stepper button:disabled {
  opacity: 0.4;
  cursor: default;
}

.qty {
  min-width: 24px;
  text-align: center;
  font-size: 14px;
}

.detail {
  margin: 0 0 16px;
  font-size: 14px;
  line-height: 1.6;
}

.muted {
  color: var(--ink-2);
  font-size: 13px;
}

.history {
  margin-top: 20px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}

.history h3 {
  margin: 0 0 8px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-2);
}

.history ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 5px;
}

.history li {
  display: flex;
  gap: 10px;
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
