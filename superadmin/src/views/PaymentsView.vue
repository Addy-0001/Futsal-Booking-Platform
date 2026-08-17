<script setup>
import { onMounted, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, money, time } from '@/lib/format'
import { api } from '@/lib/api'

const payments = ref([])
const totals = ref(null)
const venues = ref([])
const loading = ref(true)
const loadError = ref('')

const venue = ref('')
const method = ref('')
const date = ref('')
const refundsOnly = ref(false)

const refunding = ref(null)
const amount = ref('')
const note = ref('')
const working = ref(false)
const actionError = ref('')
const fieldErrors = ref({})

const METHODS = [
  ['', 'Any method'],
  ['cash', 'Cash'],
  ['esewa', 'eSewa'],
  ['khalti', 'Khalti'],
  ['bank', 'Bank transfer'],
  ['other', 'Other'],
]

function params() {
  const p = new URLSearchParams()
  if (venue.value) p.set('venue', venue.value)
  if (method.value) p.set('method', method.value)
  if (date.value) p.set('date', date.value)
  if (refundsOnly.value) p.set('refunds', 'true')
  return p
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [rows, sums] = await Promise.all([
      api(`/platform/payments/?${params()}`),
      api(`/platform/payments/summary/?${params()}`),
    ])
    payments.value = rows
    totals.value = sums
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

watch([venue, method, date, refundsOnly], load)

function openRefund(payment) {
  refunding.value = payment
  // Default to reversing this exact payment, the usual case.
  amount.value = String(payment.amount)
  note.value = ''
  actionError.value = ''
  fieldErrors.value = {}
}

async function submitRefund() {
  working.value = true
  actionError.value = ''
  fieldErrors.value = {}
  try {
    await api('/platform/payments/', {
      method: 'POST',
      body: {
        booking: refunding.value.booking,
        // Refunds are stored as negative payments on the same booking.
        amount: `-${Math.abs(Number(amount.value))}`,
        method: refunding.value.method,
        note: note.value,
      },
    })
    refunding.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    actionError.value = e.message
  } finally {
    working.value = false
  }
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Payments</h1>
    <p class="ops-sub">
      Every rupee recorded by venue staff, and every refund issued from here.
    </p>

    <div class="ops-bar">
      <select v-model="venue" class="ops-search grow">
        <option value="">Every venue</option>
        <option v-for="v in venues" :key="v.id" :value="v.id">{{ v.name }}</option>
      </select>
      <select v-model="method" class="ops-search">
        <option v-for="[value, label] in METHODS" :key="value" :value="value">
          {{ label }}
        </option>
      </select>
      <input v-model="date" class="ops-search" type="date" />
      <label class="check">
        <input v-model="refundsOnly" type="checkbox" />
        <span>Refunds only</span>
      </label>
    </div>

    <dl v-if="totals" class="totals">
      <div>
        <dt>Taken</dt>
        <dd class="mono">{{ money(totals.taken) }}</dd>
      </div>
      <div :class="{ warn: Number(totals.refunded) > 0 }">
        <dt>Refunded</dt>
        <dd class="mono">{{ money(totals.refunded) }}</dd>
      </div>
      <div>
        <dt>Net</dt>
        <dd class="mono">{{ money(totals.net) }}</dd>
      </div>
    </dl>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading payments" />

    <p v-else-if="!payments.length" class="ops-empty">Nothing matches those filters.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Recorded</th>
          <th scope="col">Who</th>
          <th scope="col">Venue</th>
          <th scope="col">Method</th>
          <th scope="col" class="num">Amount</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in payments" :key="p.id">
          <th scope="row">
            <span class="mono">{{ time(p.recorded_at) }}</span>
            <p class="ops-muted">{{ day(p.recorded_at) }}</p>
          </th>
          <td>
            {{ p.who }}
            <p v-if="p.recorded_by_name" class="ops-muted">by {{ p.recorded_by_name }}</p>
          </td>
          <td>{{ p.venue_name }}</td>
          <td>
            {{ p.method }}
            <span v-if="p.is_advance" class="ops-tag">advance</span>
          </td>
          <td class="num mono" :class="{ refund: p.is_refund }">
            {{ p.is_refund ? '−' : '' }}{{ money(Math.abs(Number(p.amount))) }}
          </td>
          <td class="act">
            <AppButton v-if="!p.is_refund" variant="ghost" @click="openRefund(p)">
              Refund
            </AppButton>
          </td>
        </tr>
      </tbody>
    </table>

    <AppDialog
      :open="!!refunding"
      title="Issue a refund"
      @update:open="(v) => !v && (refunding = null)"
    >
      <template v-if="refunding">
        <p class="detail">
          {{ refunding.who }} at {{ refunding.venue_name }}.
          {{ money(refunding.amount) }} was taken by {{ refunding.method }}.
        </p>
        <p class="detail ops-muted">
          Booksal does not move money, so this records that the venue returned it.
          Make sure they actually have.
        </p>

        <form novalidate @submit.prevent="submitRefund">
          <AppField
            v-model="amount"
            label="Refund amount"
            type="number"
            min="1"
            :hint="`Up to ${money(refunding.amount)} from this payment.`"
            :error="fieldErrors.amount?.[0] || ''"
            required
          />
          <AppField v-model="note" label="Reason" placeholder="Court unusable, venue at fault" />
          <p v-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
          <AppButton type="submit" :loading="working">Record refund</AppButton>
        </form>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.check {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  color: var(--ink-2);
}

.totals {
  margin: 0 0 18px;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

.totals > div {
  padding: 13px 16px;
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
  font-size: 20px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.ops-table p {
  margin: 3px 0 0;
}

.refund {
  color: var(--danger);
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
  margin: 0 0 10px;
  font-size: 13.5px;
  line-height: 1.6;
}
</style>
