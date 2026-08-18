<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import { day } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const data = ref(null)
const loading = ref(false)
const loadError = ref('')
const actionError = ref('')

const replying = ref(null)
const replyText = ref('')
const saving = ref(false)

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    data.value = await api(`/admin/venues/${venueId.value}/reviews/`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => auth.activeVenueId, load, { immediate: true })

const published = computed(() =>
  (data.value?.reviews ?? []).filter((r) => r.status === 'published'),
)

function openReply(review) {
  replying.value = review
  replyText.value = review.reply || ''
  actionError.value = ''
}

async function saveReply() {
  saving.value = true
  actionError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/reviews/${replying.value.id}/reply/`, {
      method: 'POST',
      body: { reply: replyText.value },
    })
    replying.value = null
    await load()
  } catch (e) {
    actionError.value = e.message
  } finally {
    saving.value = false
  }
}

const stars = (n) => '★'.repeat(n) + '☆'.repeat(5 - n)
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Reviews</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <template v-else-if="data">
      <dl class="totals">
        <div>
          <dt>Overall</dt>
          <dd>{{ data.rating.average ?? '—' }}</dd>
          <p>{{ data.rating.count }} review{{ data.rating.count === 1 ? '' : 's' }}</p>
        </div>
        <div>
          <dt>Court</dt>
          <dd>{{ data.rating.court_quality ?? '—' }}</dd>
        </div>
        <div>
          <dt>Lighting</dt>
          <dd>{{ data.rating.lighting ?? '—' }}</dd>
        </div>
        <div>
          <dt>Facilities</dt>
          <dd>{{ data.rating.facilities ?? '—' }}</dd>
        </div>
      </dl>

      <p class="lede">
        You can answer any review in public. You cannot edit or hide one — a venue that
        could bury criticism would make its good reviews worthless. Ask the platform if
        something breaks the rules.
      </p>

      <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>

      <p v-if="!published.length" class="empty">
        No reviews yet. Players are prompted after they play.
      </p>

      <ul v-else class="list">
        <li v-for="r in published" :key="r.id">
          <header>
            <span class="stars" :aria-label="`${r.rating} out of 5`">{{ stars(r.rating) }}</span>
            <span class="who">{{ r.author_name }}</span>
            <span class="meta">{{ day(r.played_at) }} &middot; {{ r.court_name }}</span>
          </header>
          <p v-if="r.comment" class="comment">{{ r.comment }}</p>
          <p v-if="r.reply" class="reply"><strong>You said:</strong> {{ r.reply }}</p>
          <AppButton variant="ghost" @click="openReply(r)">
            {{ r.reply ? 'Edit reply' : 'Reply' }}
          </AppButton>
        </li>
      </ul>
    </template>

    <AppDialog
      :open="!!replying"
      title="Reply in public"
      @update:open="(v) => !v && (replying = null)"
    >
      <template v-if="replying">
        <p class="detailText">
          Shown under the review on your venue page. Keep it short and civil; everyone
          reading it is a potential booking.
        </p>
        <textarea v-model="replyText" rows="4" maxlength="1000" />
        <AppButton :loading="saving" @click="saveReply">Save reply</AppButton>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  margin-bottom: 18px;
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

.totals {
  margin: 0 0 20px;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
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

dt {
  font-size: 12.5px;
  color: var(--ink-2);
}

dd {
  margin: 4px 0 0;
  font-size: 24px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.totals p {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--ink-2);
}

.lede {
  margin: 0 0 20px;
  max-width: 62ch;
  font-size: 14px;
  color: var(--ink-2);
}

.list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 12px;
}

.list li {
  display: grid;
  gap: 8px;
  justify-items: start;
  padding: 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
}

.list header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.stars {
  color: var(--accent);
  letter-spacing: 2px;
}

.who {
  font-weight: 500;
  font-size: 14px;
}

.meta {
  font-size: 12.5px;
  color: var(--ink-2);
}

.comment {
  margin: 0;
  font-size: 14px;
}

.reply {
  margin: 0;
  padding: 10px 12px;
  width: 100%;
  font-size: 13.5px;
  color: var(--ink-2);
  background: var(--surface-2);
  border-radius: var(--r-sm);
}

textarea {
  width: 100%;
  padding: 10px 12px;
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  resize: vertical;
}

.detailText {
  margin: 0;
  font-size: 14px;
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
  height: 200px;
  border-radius: var(--r-md);
  background: var(--surface-2);
}
</style>
