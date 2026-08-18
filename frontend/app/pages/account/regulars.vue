<script setup>
import { day, money } from '~/utils/format'

definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Your regulars | Booksal', robots: 'noindex' })

const { public: cfg } = useRuntimeConfig()
const api = useApi()

const { data: regulars, refresh } = await useFetch('/regulars/', {
  baseURL: cfg.apiBase,
  default: () => [],
})

const busy = ref(null)
const error = ref('')

const STATUS_TEXT = {
  pending: 'Waiting for the venue',
  active: 'Running',
  rejected: 'Declined',
  ended: 'Ended',
}

async function giveUp(regular) {
  error.value = ''
  busy.value = regular.id
  try {
    await api(`/regulars/${regular.id}/cancel/`, { method: 'POST' })
    await refresh()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = null
  }
}

const slot = (r) =>
  `${r.weekday_name}s, ${r.start_time.slice(0, 5)} to ${r.end_time.slice(0, 5)}`
</script>

<template>
  <main>
    <NuxtLink to="/account" class="back">&larr; Your account</NuxtLink>
    <h1>Your regulars</h1>
    <p class="lede">
      A standing slot at the same time every week. The venue holds the next eight weeks
      for you, and tops it up as time goes on.
    </p>

    <p v-if="error" class="alert" role="alert">{{ error }}</p>

    <p v-if="!regulars.length" class="empty">
      You have no regulars yet. Pick a slot on any venue page and choose
      <em>Every week?</em> to ask.
    </p>

    <ul v-else class="list">
      <li v-for="r in regulars" :key="r.id">
        <header>
          <div>
            <h2>{{ slot(r) }}</h2>
            <p class="where">
              <NuxtLink :to="`/venues/${r.venue_slug}`">{{ r.venue_name }}</NuxtLink>
              &middot; {{ r.court_name }}
            </p>
          </div>
          <span class="tag" :class="r.status">{{ STATUS_TEXT[r.status] }}</span>
        </header>

        <p v-if="r.rate" class="rate">
          {{ money(r.rate) }} a week, agreed with the venue.
        </p>
        <p v-if="r.decision_note" class="said">“{{ r.decision_note }}”</p>

        <template v-if="r.status === 'active'">
          <ol class="weeks">
            <li v-for="w in r.weeks" :key="w.id" :class="{ gap: w.is_skipped }">
              <span class="when">{{ day(`${w.on_date}T12:00:00`) }}</span>
              <span v-if="w.is_skipped" class="miss">Not available. {{ w.skipped_reason }}</span>
              <span v-else class="mono cost">{{ money(w.price) }}</span>
            </li>
          </ol>
          <AppButton variant="secondary" :loading="busy === r.id" @click="giveUp(r)">
            Give up this slot
          </AppButton>
        </template>

        <AppButton
          v-else-if="r.status === 'pending'"
          variant="secondary"
          :loading="busy === r.id"
          @click="giveUp(r)"
        >
          Withdraw the request
        </AppButton>
      </li>
    </ul>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 640px;
  margin: 0 auto;
  padding: 24px 20px 56px;
}

.back {
  font-size: 13.5px;
  color: var(--ink-2);
  text-decoration: none;
}

h1 {
  margin: 18px 0 8px;
  font-size: 28px;
  letter-spacing: -0.03em;
}

.lede {
  margin: 0 0 28px;
  max-width: 52ch;
  font-size: 15px;
  color: var(--ink-2);
}

.list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 16px;
}

.list > li {
  display: grid;
  gap: 12px;
  padding: 18px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
}

header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

h2 {
  margin: 0;
  font-size: 17px;
  letter-spacing: -0.02em;
}

.where {
  margin: 4px 0 0;
  font-size: 13.5px;
  color: var(--ink-2);
}

.tag {
  flex-shrink: 0;
  padding: 3px 10px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.tag.active {
  background: var(--brand-soft);
  color: var(--brand);
}

.rate,
.said {
  margin: 0;
  font-size: 13.5px;
  color: var(--ink-2);
}

.said {
  font-style: italic;
}

.weeks {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  overflow: hidden;
}

.weeks li {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 12px;
  background: var(--surface);
  font-size: 13.5px;
}

.weeks li.gap {
  background: var(--surface-2);
}

.when {
  font-weight: 500;
}

.miss {
  font-size: 12.5px;
  color: var(--ink-2);
  text-align: right;
}

.cost {
  color: var(--ink-2);
}

.empty {
  margin: 0;
  padding: 22px;
  font-size: 14.5px;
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
</style>
