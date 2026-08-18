<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day } from '@/lib/format'
import { api } from '@/lib/api'

const reviews = ref([])
const loading = ref(true)
const loadError = ref('')
const actionError = ref('')
const filter = ref('')

const hiding = ref(null)
const reason = ref('')
const busy = ref(false)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    reviews.value = await api('/platform/reviews/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

const shown = computed(() => {
  if (filter.value === 'hidden') return reviews.value.filter((r) => r.status === 'hidden')
  if (filter.value === 'low') return reviews.value.filter((r) => r.rating <= 2)
  if (filter.value === 'replied') return reviews.value.filter((r) => r.reply)
  return reviews.value
})

const counts = computed(() => ({
  total: reviews.value.length,
  hidden: reviews.value.filter((r) => r.status === 'hidden').length,
  low: reviews.value.filter((r) => r.rating <= 2 && r.status === 'published').length,
}))

async function act(review, path, body = {}) {
  busy.value = true
  actionError.value = ''
  try {
    await api(`/platform/reviews/${review.id}/${path}/`, { method: 'POST', body })
    await load()
  } catch (e) {
    actionError.value = e.message
  } finally {
    busy.value = false
  }
}

async function confirmHide() {
  await act(hiding.value, 'hide', { reason: reason.value })
  hiding.value = null
  reason.value = ''
}

const stars = (n) => '★'.repeat(n) + '☆'.repeat(5 - n)
</script>

<template>
  <section>
    <h1 class="ops-h1">Reviews</h1>
    <p class="ops-sub">
      {{ counts.total }} reviews, {{ counts.hidden }} hidden, {{ counts.low }} scoring two
      or less. Hiding is the platform's power alone: a venue that could bury criticism
      would make its good reviews worthless.
    </p>

    <div class="ops-bar">
      <label class="pick">
        <span>Show</span>
        <select v-model="filter">
          <option value="">Everything</option>
          <option value="low">Two stars or less</option>
          <option value="hidden">Hidden</option>
          <option value="replied">Replied to</option>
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
          <th scope="col">Review</th>
          <th scope="col">Venue</th>
          <th scope="col">Played</th>
          <th scope="col">Status</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in shown" :key="r.id">
          <th scope="row">
            <span class="stars">{{ stars(r.rating) }}</span>
            <span class="who">{{ r.author_name }}</span>
            <p v-if="r.comment" class="ops-muted">{{ r.comment }}</p>
            <p v-if="r.reply" class="ops-muted">Venue replied: {{ r.reply }}</p>
            <p v-if="r.hidden_reason" class="ops-muted">Hidden: {{ r.hidden_reason }}</p>
          </th>
          <td>{{ r.venue_name }}</td>
          <td class="mono">{{ day(r.played_at) }}</td>
          <td>
            <span class="ops-tag" :class="r.status === 'published' ? 'good' : 'bad'">
              {{ r.status }}
            </span>
          </td>
          <td class="act">
            <AppButton
              v-if="r.status === 'published'"
              variant="secondary"
              :disabled="busy"
              @click="hiding = r"
            >
              Hide
            </AppButton>
            <AppButton v-else variant="ghost" :disabled="busy" @click="act(r, 'publish')">
              Publish
            </AppButton>
          </td>
        </tr>
      </tbody>
    </table>

    <AppDialog :open="!!hiding" title="Hide this review" @update:open="(v) => !v && (hiding = null)">
      <template v-if="hiding">
        <p class="ops-sub">
          It stops showing on the venue page and leaves their average. Recorded in the
          activity log, so hide only what genuinely breaks the rules.
        </p>
        <AppField v-model="reason" label="Reason" placeholder="Abusive language." />
        <AppButton :loading="busy" @click="confirmHide">Hide it</AppButton>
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

.stars {
  color: var(--accent);
  letter-spacing: 2px;
}

.who {
  margin-left: 8px;
  font-weight: 500;
}
</style>
