<script setup>
import { computed, onMounted, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { isoDate, money } from '@/lib/format'
import { api } from '@/lib/api'

const payables = ref([])
const summary = ref(null)
const settlements = ref([])
const loading = ref(true)
const loadError = ref('')

const invoicing = ref(null)
const period = ref({ from: '', to: '' })
const working = ref(false)
const actionError = ref('')

const rateFor = ref(null)
const newRate = ref('')
const preview = ref(null)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [p, s, st] = await Promise.all([
      api('/platform/payables/'),
      api('/platform/commission-summary/'),
      api('/platform/settlements/'),
    ])
    payables.value = p
    summary.value = s
    settlements.value = st
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

const owedTotal = computed(() =>
  payables.value.reduce((n, r) => n + Number(r.unsettled), 0),
)

function openInvoice(row) {
  invoicing.value = row
  actionError.value = ''
  const today = isoDate()
  const from = new Date(`${today}T12:00:00`)
  from.setDate(from.getDate() - 30)
  period.value = { from: isoDate(from), to: today }
}

async function createSettlement() {
  working.value = true
  actionError.value = ''
  try {
    const made = await api('/platform/settlements/', {
      method: 'POST',
      body: {
        venue: invoicing.value.venue,
        period_start: period.value.from,
        period_end: period.value.to,
      },
    })
    // A zero invoice means nothing was owed in that window. Say so rather than
    // leaving an empty draft lying around.
    if (Number(made.total) === 0) {
      await api(`/platform/settlements/${made.id}/`, { method: 'DELETE' })
      actionError.value = 'Nothing unsettled in that period.'
      return
    }
    await api(`/platform/settlements/${made.id}/issue/`, { method: 'POST' })
    invoicing.value = null
    await load()
  } catch (e) {
    actionError.value = e.message
  } finally {
    working.value = false
  }
}

async function markPaid(settlement) {
  const reference = window.prompt('Payment reference (optional)') ?? ''
  await api(`/platform/settlements/${settlement.id}/mark-paid/`, {
    method: 'POST',
    body: { reference },
  })
  await load()
}

async function voidSettlement(settlement) {
  await api(`/platform/settlements/${settlement.id}/void/`, { method: 'POST' })
  await load()
}

function openRate(row) {
  rateFor.value = row
  newRate.value = String(row.commission_percent)
  preview.value = null
  actionError.value = ''
  loadPreview()
}

// Show what the rate would have cost over the last 30 days, so a renegotiation
// is grounded in a number rather than a guess.
let timer
async function loadPreview() {
  clearTimeout(timer)
  timer = setTimeout(async () => {
    try {
      preview.value = await api(
        `/platform/venues/${rateFor.value.venue}/commission-preview/?rate=${newRate.value || 0}`,
      )
    } catch {
      preview.value = null
    }
  }, 250)
}

watch(newRate, () => rateFor.value && loadPreview())

async function saveRate() {
  working.value = true
  actionError.value = ''
  try {
    await api(`/platform/venues-manage/${rateFor.value.venue}/`, {
      method: 'PATCH',
      body: { commission_percent: newRate.value },
    })
    rateFor.value = null
    await load()
  } catch (e) {
    actionError.value = e.message
  } finally {
    working.value = false
  }
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Billing</h1>
    <p class="ops-sub">
      Commission is charged on bookings the platform sent. Bookings taken at a venue's
      own counter are their trade and are never charged.
    </p>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading billing" />

    <template v-else>
      <dl v-if="summary" class="totals">
        <div>
          <dt>Booked online</dt>
          <dd class="mono">{{ money(summary.online.value) }}</dd>
          <p>{{ summary.online.bookings }} bookings, commissionable</p>
        </div>
        <div>
          <dt>Booked at venues</dt>
          <dd class="mono">{{ money(summary.counter.value) }}</dd>
          <p>{{ summary.counter.bookings }} bookings, not charged</p>
        </div>
        <div>
          <dt>Commission earned</dt>
          <dd class="mono">{{ money(summary.commission_earned) }}</dd>
          <p>After cancellations</p>
        </div>
        <div :class="{ warn: owedTotal > 0 }">
          <dt>Not yet invoiced</dt>
          <dd class="mono">{{ money(summary.unsettled) }}</dd>
          <p>Across all venues</p>
        </div>
      </dl>

      <h2>What each venue owes</h2>
      <table class="ops-table">
        <thead>
          <tr>
            <th scope="col">Venue</th>
            <th scope="col" class="num">Rate</th>
            <th scope="col" class="num">Earned</th>
            <th scope="col" class="num">Uninvoiced</th>
            <th scope="col" class="num">Outstanding</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in payables" :key="r.venue">
            <th scope="row">
              {{ r.name }}
              <p class="ops-muted">{{ r.city }}</p>
            </th>
            <td class="num mono">{{ r.commission_percent }}%</td>
            <td class="num mono">{{ money(r.earned) }}</td>
            <td class="num mono" :class="{ owed: Number(r.unsettled) > 0 }">
              {{ money(r.unsettled) }}
              <p v-if="r.unsettled_entries" class="ops-muted">
                {{ r.unsettled_entries }} entries
              </p>
            </td>
            <td class="num mono" :class="{ owed: Number(r.outstanding) > 0 }">
              {{ money(r.outstanding) }}
            </td>
            <td class="act">
              <AppButton variant="secondary" @click="openRate(r)">Rate</AppButton>
              <AppButton
                v-if="Number(r.unsettled) > 0"
                variant="ghost"
                @click="openInvoice(r)"
              >
                Invoice
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>

      <h2>Settlements</h2>
      <p v-if="!settlements.length" class="ops-empty">Nothing invoiced yet.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">Venue</th>
            <th scope="col">Period</th>
            <th scope="col" class="num">Total</th>
            <th scope="col">Status</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in settlements" :key="s.id">
            <th scope="row">{{ s.venue_name }}</th>
            <td class="mono ops-muted">{{ s.period_start }} to {{ s.period_end }}</td>
            <td class="num mono">{{ money(s.total) }}</td>
            <td>
              <span
                class="ops-tag"
                :class="{ good: s.status === 'paid', warn: s.status === 'issued' }"
              >
                {{ s.status }}
              </span>
              <p v-if="s.reference" class="ops-muted mono">{{ s.reference }}</p>
            </td>
            <td class="act">
              <AppButton
                v-if="s.status !== 'paid' && s.status !== 'void'"
                variant="secondary"
                @click="markPaid(s)"
              >
                Mark paid
              </AppButton>
              <AppButton
                v-if="s.status !== 'paid' && s.status !== 'void'"
                variant="ghost"
                @click="voidSettlement(s)"
              >
                Void
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <AppDialog
      :open="!!invoicing"
      title="Invoice this venue"
      @update:open="(v) => !v && (invoicing = null)"
    >
      <template v-if="invoicing">
        <p class="detail">
          Everything uninvoiced for {{ invoicing.name }} in this period is pulled onto one
          settlement and issued. Entries already invoiced are never pulled twice.
        </p>
        <form novalidate @submit.prevent="createSettlement">
          <div class="two">
            <AppField v-model="period.from" label="From" type="date" required />
            <AppField v-model="period.to" label="To" type="date" required />
          </div>
          <p v-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
          <AppButton type="submit" :loading="working">
            Invoice {{ money(invoicing.unsettled) }}
          </AppButton>
        </form>
      </template>
    </AppDialog>

    <AppDialog
      :open="!!rateFor"
      title="Commission rate"
      @update:open="(v) => !v && (rateFor = null)"
    >
      <template v-if="rateFor">
        <p class="detail">
          {{ rateFor.name }} currently pays {{ rateFor.commission_percent }}% on bookings
          the platform sends. Changing this affects future bookings only.
        </p>
        <form novalidate @submit.prevent="saveRate">
          <AppField
            v-model="newRate"
            label="Rate"
            type="number"
            min="0"
            max="100"
            step="0.5"
            hint="Percent of an online booking's price."
            required
          />

          <div v-if="preview" class="preview">
            <p class="ops-muted">
              Over the last {{ preview.days }} days they took
              {{ money(preview.online_value) }} in online bookings.
            </p>
            <p>
              At {{ preview.current_rate }}% that was
              <strong>{{ money(preview.current_commission) }}</strong>.
              At {{ preview.preview_rate }}% it would be
              <strong>{{ money(preview.preview_commission) }}</strong>.
            </p>
          </div>

          <p v-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
          <AppButton type="submit" :loading="working">Save rate</AppButton>
        </form>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
h2 {
  margin: 28px 0 12px;
  font-size: 15px;
  font-weight: 600;
}

.totals {
  margin: 0;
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
  font-size: 21px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.totals p {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: var(--ink-2);
}

.ops-table p {
  margin: 3px 0 0;
}

.owed {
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

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.detail {
  margin: 0 0 14px;
  font-size: 13.5px;
  line-height: 1.6;
}

.preview {
  padding: 11px 13px;
  background: var(--surface-2);
  border-radius: var(--r-sm);
  font-size: 13px;
}

.preview p {
  margin: 0;
}

.preview p + p {
  margin-top: 6px;
}
</style>
