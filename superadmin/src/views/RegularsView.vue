<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, money } from '@/lib/format'
import { api } from '@/lib/api'

const regulars = ref([])
const loading = ref(true)
const loadError = ref('')
const actionError = ref('')
const filter = ref('')

const approving = ref(null)
const rate = ref('')
const ending = ref(null)
const reason = ref('')
const busy = ref(false)
const expanded = ref(null)

const STATUS_CLASS = { active: 'good', pending: 'warn', rejected: 'bad', ended: '' }

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    regulars.value = await api('/platform/regulars/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

const shown = computed(() =>
  filter.value ? regulars.value.filter((r) => r.status === filter.value) : regulars.value,
)

const counts = computed(() => ({
  active: regulars.value.filter((r) => r.status === 'active').length,
  pending: regulars.value.filter((r) => r.status === 'pending').length,
  gaps: regulars.value.reduce((n, r) => n + r.skipped_count, 0),
}))

async function act(id, path, body = {}) {
  busy.value = true
  actionError.value = ''
  try {
    await api(`/platform/regulars/${id}/${path}/`, { method: 'POST', body })
    await load()
    return true
  } catch (e) {
    actionError.value = e.message
    return false
  } finally {
    busy.value = false
  }
}

async function confirmApprove() {
  await act(approving.value.id, 'approve', rate.value ? { rate: rate.value } : {})
  approving.value = null
  rate.value = ''
}

async function confirmEnd() {
  await act(ending.value.id, 'end', { reason: reason.value })
  ending.value = null
  reason.value = ''
}

async function show(regular) {
  if (expanded.value?.id === regular.id) return (expanded.value = null)
  expanded.value = await api(`/platform/regulars/${regular.id}/`)
}

const slot = (r) =>
  `${r.weekday_name}s, ${r.start_time.slice(0, 5)}-${r.end_time.slice(0, 5)}`
</script>

<template>
  <section>
    <h1 class="ops-h1">Regular bookings</h1>
    <p class="ops-sub">
      Standing weekly slots across every venue. {{ counts.active }} running,
      {{ counts.pending }} waiting on a venue, {{ counts.gaps }} weeks that could not be
      held. Each one holds real court time eight weeks out.
    </p>

    <div class="ops-bar">
      <label class="pick">
        <span>Show</span>
        <select v-model="filter">
          <option value="">Everything</option>
          <option value="pending">Waiting</option>
          <option value="active">Running</option>
          <option value="rejected">Declined</option>
          <option value="ended">Ended</option>
        </select>
      </label>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <p v-else-if="actionError" class="ops-alert" role="alert">{{ actionError }}</p>
    <div v-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <p v-else-if="!shown.length" class="ops-empty">Nothing here.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Who</th>
          <th scope="col">Slot</th>
          <th scope="col">Venue</th>
          <th scope="col" class="num">Weekly</th>
          <th scope="col">Status</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <template v-for="r in shown" :key="r.id">
          <tr>
            <th scope="row">
              <button type="button" class="link" @click="show(r)">{{ r.who }}</button>
              <p v-if="r.message" class="ops-muted">“{{ r.message }}”</p>
            </th>
            <td>
              {{ slot(r) }}
              <p class="ops-muted">{{ r.court_name }}</p>
            </td>
            <td>{{ r.venue_name }}</td>
            <td class="num mono">
              {{ r.rate ? money(r.rate) : 'normal' }}
            </td>
            <td>
              <span class="ops-tag" :class="STATUS_CLASS[r.status]">{{ r.status }}</span>
              <p v-if="r.skipped_count" class="ops-muted">
                {{ r.skipped_count }} week{{ r.skipped_count === 1 ? '' : 's' }} missed
              </p>
            </td>
            <td class="act">
              <AppButton
                v-if="r.status === 'pending'"
                variant="secondary"
                :disabled="busy"
                @click="approving = r"
              >
                Approve
              </AppButton>
              <AppButton
                v-if="['pending', 'active'].includes(r.status)"
                variant="ghost"
                :disabled="busy"
                @click="ending = r"
              >
                End
              </AppButton>
            </td>
          </tr>
          <tr v-if="expanded?.id === r.id" class="weeks">
            <td colspan="6">
              <ol>
                <li v-for="w in expanded.weeks" :key="w.id" :class="{ gap: w.is_skipped }">
                  <span class="mono">{{ day(`${w.on_date}T12:00:00`) }}</span>
                  <span v-if="w.is_skipped">not held &mdash; {{ w.skipped_reason }}</span>
                  <span v-else>{{ w.booking_status }} &middot; {{ money(w.price) }}</span>
                </li>
              </ol>
              <p v-if="!expanded.weeks.length" class="ops-muted">No weeks held.</p>
            </td>
          </tr>
        </template>
      </tbody>
    </table>

    <AppDialog
      :open="!!approving"
      title="Approve this regular"
      @update:open="(v) => !v && (approving = null)"
    >
      <template v-if="approving">
        <p class="ops-sub">
          {{ approving.who }} at {{ approving.venue_name }}, {{ slot(approving) }}. This
          books the next eight weeks and is recorded in the activity log.
        </p>
        <AppField
          v-model="rate"
          label="Weekly rate (optional)"
          type="number"
          min="0"
          hint="Blank charges the venue's normal price each week."
        />
        <AppButton :loading="busy" @click="confirmApprove">Approve and book</AppButton>
      </template>
    </AppDialog>

    <AppDialog
      :open="!!ending"
      title="End this regular"
      @update:open="(v) => !v && (ending = null)"
    >
      <template v-if="ending">
        <p class="ops-sub">
          Every week not yet played goes back on sale and {{ ending.who }} is told once.
          Recorded in the activity log.
        </p>
        <AppField v-model="reason" label="Reason" placeholder="Venue closing this court." />
        <AppButton :loading="busy" @click="confirmEnd">End it</AppButton>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.pick {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-2);
}

.pick select {
  padding: 7px 10px;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
}

.link {
  border: 0;
  padding: 0;
  background: none;
  font: inherit;
  font-weight: 500;
  color: var(--brand);
  text-align: left;
  cursor: pointer;
}

.weeks ol {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 4px;
}

.weeks li {
  display: flex;
  gap: 14px;
  font-size: 13px;
  color: var(--ink-2);
}

.weeks li.gap {
  color: var(--danger);
}
</style>
