<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { isoDate, money, relativeDay } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const regulars = ref([])
const courts = ref([])
const detail = ref(null)
const loading = ref(false)
const loadError = ref('')
const actionError = ref('')

const deciding = ref(null)
const rate = ref('')
const rejecting = ref(null)
const reason = ref('')
const ending = ref(null)
const adding = ref(null)
const saving = ref(false)
const fieldErrors = ref({})

const WEEKDAYS = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
]

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    const [rows, venue] = await Promise.all([
      api(`/admin/venues/${venueId.value}/regulars/`),
      api(`/venues/${auth.activeVenue.venue_slug}/`, { auth: false }),
    ])
    regulars.value = rows
    courts.value = venue.courts.filter((c) => c.is_bookable)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => auth.activeVenueId, load, { immediate: true })

const waiting = computed(() => regulars.value.filter((r) => r.status === 'pending'))
const running = computed(() => regulars.value.filter((r) => r.status === 'active'))
const closed = computed(() =>
  regulars.value.filter((r) => r.status === 'rejected' || r.status === 'ended'),
)

async function open(regular) {
  actionError.value = ''
  detail.value = await api(`/admin/venues/${venueId.value}/regulars/${regular.id}/`)
}

async function act(regular, path, body = {}) {
  actionError.value = ''
  try {
    const r = await api(`/admin/venues/${venueId.value}/regulars/${regular.id}/${path}/`, {
      method: 'POST',
      body,
    })
    if (detail.value?.id === regular.id) detail.value = r.regular
    await load()
    return r
  } catch (e) {
    actionError.value = e.message
    return null
  }
}

async function confirmApprove() {
  const r = await act(deciding.value, 'approve', rate.value ? { rate: rate.value } : {})
  deciding.value = null
  if (r?.skipped) {
    actionError.value = `Booked ${r.booked} weeks. ${r.skipped} could not be held, and the player has been told.`
  }
}

async function confirmReject() {
  await act(rejecting.value, 'reject', { reason: reason.value })
  rejecting.value = null
}

async function confirmEnd() {
  const r = await act(ending.value, 'end', { reason: reason.value })
  ending.value = null
  if (r) actionError.value = `Ended. ${r.released} upcoming weeks went back on sale.`
}

async function topUp(regular) {
  const r = await act(regular, 'top-up')
  if (r && !r.booked) actionError.value = 'Already booked to the horizon.'
}

function newRegular() {
  fieldErrors.value = {}
  adding.value = {
    court: courts.value[0]?.id,
    guest_name: '',
    guest_phone: '',
    weekday: 2,
    start_time: '19:00',
    end_time: '20:00',
    starts_on: isoDate(),
    rate: '',
  }
}

async function saveNew() {
  saving.value = true
  fieldErrors.value = {}
  actionError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/regulars/`, {
      method: 'POST',
      body: { ...adding.value, rate: adding.value.rate || null },
    })
    adding.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    actionError.value = e.message
  } finally {
    saving.value = false
  }
}

function slot(r) {
  return `${r.weekday_name}s, ${r.start_time.slice(0, 5)} to ${r.end_time.slice(0, 5)}`
}
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Regulars</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
      <AppButton @click="newRegular">Arrange one</AppButton>
    </header>

    <p class="lede">
      A regular holds the same slot every week. Booksal books eight weeks ahead and tops
      it back up each night, so the pitch is always visibly theirs.
    </p>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <template v-else>
      <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>

      <!-- Waiting on a decision -->
      <section v-if="waiting.length" class="block">
        <h2>Waiting for you ({{ waiting.length }})</h2>
        <ul class="list">
          <li v-for="r in waiting" :key="r.id">
            <div class="who">
              <strong>{{ r.who }}</strong>
              <span class="meta">{{ slot(r) }} &middot; {{ r.court_name }}</span>
              <p v-if="r.message" class="note">“{{ r.message }}”</p>
            </div>
            <div class="act">
              <AppButton @click="((deciding = r), (rate = ''))">Approve</AppButton>
              <AppButton
                variant="ghost"
                @click="((rejecting = r), (reason = ''))"
              >
                Decline
              </AppButton>
            </div>
          </li>
        </ul>
      </section>

      <!-- Running -->
      <section class="block">
        <h2>Running ({{ running.length }})</h2>
        <p v-if="!running.length" class="empty">No standing slots yet.</p>
        <ul v-else class="list">
          <li v-for="r in running" :key="r.id" :class="{ on: detail?.id === r.id }">
            <button type="button" class="who row" @click="open(r)">
              <strong>{{ r.who }}</strong>
              <span class="meta">
                {{ slot(r) }} &middot; {{ r.court_name }}
                <template v-if="r.rate"> &middot; {{ money(r.rate) }} a week</template>
                <template v-else> &middot; normal rates</template>
              </span>
              <span v-if="r.skipped_count" class="tag warn">
                {{ r.skipped_count }} week{{ r.skipped_count === 1 ? '' : 's' }} missed
              </span>
            </button>
            <div class="act">
              <AppButton variant="ghost" @click="topUp(r)">Top up</AppButton>
              <AppButton variant="ghost" @click="((ending = r), (reason = ''))">
                End
              </AppButton>
            </div>
          </li>
        </ul>
      </section>

      <!-- Upcoming weeks for the selected regular -->
      <section v-if="detail" class="block detail">
        <h2>{{ detail.who }} &middot; {{ slot(detail) }}</h2>
        <table>
          <thead>
            <tr>
              <th scope="col">Week</th>
              <th scope="col">Held</th>
              <th scope="col" class="num">Price</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="w in detail.weeks" :key="w.id" :class="{ gap: w.is_skipped }">
              <th scope="row">{{ relativeDay(w.on_date) }}</th>
              <td>
                <template v-if="w.is_skipped">
                  <span class="tag warn">not held</span>
                  {{ w.skipped_reason }}
                </template>
                <template v-else>{{ w.booking_status }}</template>
              </td>
              <td class="num mono">{{ w.is_skipped ? '—' : money(w.price) }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- Finished -->
      <section v-if="closed.length" class="block">
        <h2>Declined and ended</h2>
        <ul class="list quiet">
          <li v-for="r in closed" :key="r.id">
            <div class="who">
              <strong>{{ r.who }}</strong>
              <span class="meta">
                {{ slot(r) }} &middot; {{ r.status }}
                <template v-if="r.decision_note"> &middot; {{ r.decision_note }}</template>
              </span>
            </div>
          </li>
        </ul>
      </section>
    </template>

    <!-- Dialogs -->
    <AppDialog
      :open="!!deciding"
      title="Approve this regular"
      @update:open="(v) => !v && (deciding = null)"
    >
      <template v-if="deciding">
        <p class="detailText">
          {{ deciding.who }} wants {{ slot(deciding) }} on {{ deciding.court_name }}.
          Approving books the next eight weeks straight away.
        </p>
        <AppField
          v-model="rate"
          label="Weekly rate (optional)"
          type="number"
          min="0"
          hint="Leave blank to charge the normal price for that slot each week."
        />
        <AppButton @click="confirmApprove">Approve and book</AppButton>
      </template>
    </AppDialog>

    <AppDialog
      :open="!!rejecting"
      title="Decline this request"
      @update:open="(v) => !v && (rejecting = null)"
    >
      <template v-if="rejecting">
        <p class="detailText">{{ rejecting.who }} will be told, along with your reason.</p>
        <AppField v-model="reason" label="Reason" placeholder="That slot is a school booking." />
        <AppButton @click="confirmReject">Decline</AppButton>
      </template>
    </AppDialog>

    <AppDialog :open="!!ending" title="End this regular" @update:open="(v) => !v && (ending = null)">
      <template v-if="ending">
        <p class="detailText">
          Every week not yet played goes back on sale, and {{ ending.who }} gets one
          message about it.
        </p>
        <AppField v-model="reason" label="Reason" placeholder="Court closing for resurfacing." />
        <AppButton @click="confirmEnd">End it</AppButton>
      </template>
    </AppDialog>

    <AppDialog
      :open="!!adding"
      title="Arrange a regular"
      @update:open="(v) => !v && (adding = null)"
    >
      <form v-if="adding" novalidate @submit.prevent="saveNew">
        <p class="detailText">
          For someone who arranged it at the counter. It starts running straight away.
        </p>
        <AppField
          v-model="adding.guest_name"
          label="Name"
          :error="fieldErrors.guest_name?.[0] || ''"
          required
        />
        <AppField
          v-model="adding.guest_phone"
          label="Mobile"
          type="tel"
          inputmode="numeric"
          :error="fieldErrors.guest_phone?.[0] || ''"
          required
        />
        <label class="select">
          <span>Court</span>
          <select v-model="adding.court">
            <option v-for="c in courts" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <label class="select">
          <span>Day</span>
          <select v-model.number="adding.weekday">
            <option v-for="(name, i) in WEEKDAYS" :key="i" :value="i">{{ name }}s</option>
          </select>
        </label>
        <div class="two">
          <AppField
            v-model="adding.start_time"
            label="From"
            type="time"
            :error="fieldErrors.start_at?.[0] || ''"
            required
          />
          <AppField v-model="adding.end_time" label="To" type="time" required />
        </div>
        <div class="two">
          <AppField v-model="adding.starts_on" label="First week" type="date" required />
          <AppField
            v-model="adding.rate"
            label="Weekly rate"
            type="number"
            min="0"
            hint="Blank for normal rates."
          />
        </div>
        <AppButton type="submit" :loading="saving">Arrange it</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 8px;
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

.lede {
  margin: 0 0 22px;
  max-width: 62ch;
  font-size: 14px;
  color: var(--ink-2);
}

.block {
  margin-bottom: 28px;
}

h2 {
  margin: 0 0 10px;
  font-size: 15px;
  letter-spacing: -0.01em;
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
  gap: 14px;
  padding: 12px 14px;
  background: var(--surface);
}

.list li.on {
  background: var(--surface-2);
}

.who {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 3px;
  text-align: left;
}

.row {
  border: 0;
  padding: 0;
  background: none;
  font: inherit;
  color: inherit;
  cursor: pointer;
}

.meta {
  font-size: 13px;
  color: var(--ink-2);
}

.note {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--ink-2);
  font-style: italic;
}

.tag {
  justify-self: start;
  padding: 1px 8px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

/* A missed week is not an error, it is something to notice. Accent, not danger. */
.tag.warn {
  background: var(--accent);
  color: var(--accent-ink);
}

.act {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

.quiet {
  opacity: 0.72;
}

.detail table {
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

.gap td,
.gap th {
  color: var(--ink-2);
}

.num {
  text-align: right;
  width: 1%;
  white-space: nowrap;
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
  height: 180px;
  border-radius: var(--r-md);
  background: var(--surface-2);
}

.detailText {
  margin: 0;
  font-size: 14px;
  color: var(--ink-2);
}

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

form {
  display: grid;
  gap: 14px;
}

.select {
  display: grid;
  gap: 6px;
}

.select span {
  font-size: 13px;
  font-weight: 500;
}

.select select {
  padding: 9px 11px;
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}
</style>
