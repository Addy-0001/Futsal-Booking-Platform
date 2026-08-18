<script setup>
import { day, money, range } from '~/utils/format'

definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Your bookings | Booksal', robots: 'noindex' })

const api = useApi()

const when = ref('upcoming')
const bookings = ref([])
const pending = ref(true)
const error = ref('')
const cancelling = ref(null)

async function load() {
  pending.value = true
  error.value = ''
  try {
    bookings.value = await api(`/bookings/?when=${when.value}`)
  } catch (e) {
    error.value = e.message
  } finally {
    pending.value = false
  }
}

watch(when, load, { immediate: true })

// Rating a game you played --------------------------------------------------

const toRate = ref([])
const rating = ref(null)
const scores = reactive({ rating: 5, court_quality: null, lighting: null, facilities: null })
const comment = ref('')
const saving = ref(false)

async function loadPrompts() {
  try {
    toRate.value = await api('/my-reviews/pending/')
  } catch {
    // A missing prompt list is not worth an error on this page.
  }
}
loadPrompts()

function openRating(item) {
  rating.value = item
  Object.assign(scores, { rating: 5, court_quality: null, lighting: null, facilities: null })
  comment.value = ''
  error.value = ''
}

async function submitReview() {
  saving.value = true
  error.value = ''
  try {
    await api('/my-reviews/', {
      method: 'POST',
      body: { booking: rating.value.booking, ...scores, comment: comment.value },
    })
    rating.value = null
    await loadPrompts()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function cancel(booking) {
  cancelling.value = booking.id
  error.value = ''
  try {
    await api(`/bookings/${booking.id}/cancel/`, { method: 'POST' })
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    cancelling.value = null
  }
}
</script>

<template>
  <main>
    <h1>Your bookings</h1>

    <div class="tabs" role="tablist">
      <button
        type="button"
        role="tab"
        :aria-selected="when === 'upcoming'"
        @click="when = 'upcoming'"
      >
        Upcoming
      </button>
      <button type="button" role="tab" :aria-selected="when === 'past'" @click="when = 'past'">
        Past
      </button>
    </div>

    <section v-if="toRate.length" class="prompt">
      <h2>How was it?</h2>
      <p>Rate a game you played. It helps other players find a decent pitch.</p>
      <ul class="prompts">
        <li v-for="item in toRate" :key="item.booking">
          <div>
            <p class="venue">{{ item.venue_name }}</p>
            <p class="meta mono">{{ day(item.played_at) }} &middot; {{ item.court_name }}</p>
          </div>
          <AppButton variant="secondary" @click="openRating(item)">Rate it</AppButton>
        </li>
      </ul>
    </section>

    <p v-if="error" class="alert" role="alert">{{ error }}</p>

    <div v-if="pending" class="skeleton" />

    <p v-else-if="!bookings.length" class="empty">
      <template v-if="when === 'upcoming'">
        Nothing booked yet. <NuxtLink to="/venues">Find a court</NuxtLink>
      </template>
      <template v-else>No past bookings.</template>
    </p>

    <ul v-else>
      <li v-for="b in bookings" :key="b.id" :class="{ off: b.status === 'cancelled' }">
        <div>
          <p class="venue">
            {{ b.venue_name }}
            <span v-if="b.status !== 'confirmed'" class="tag">{{ b.status }}</span>
          </p>
          <p class="meta">{{ b.court_name }} &middot; {{ b.sport_name }}</p>
          <p class="meta mono">{{ day(b.start_at) }}, {{ range(b.start_at, b.end_at) }}</p>
          <p v-if="b.addons.length" class="meta extras">
            <span v-for="a in b.addons" :key="a.id">
              {{ a.quantity }} &times; {{ a.name_at_time }}
            </span>
          </p>
          <p v-if="b.price" class="pay mono" :class="b.payment_status">
            {{ money(b.total_due) }}
            <template v-if="b.payment_status === 'paid'"> &middot; paid</template>
            <template v-else-if="b.payment_status === 'partial'">
              &middot; {{ money(b.balance) }} to pay at the venue
            </template>
            <template v-else-if="Number(b.advance_due) > 0">
              &middot; {{ money(b.advance_due) }} advance requested
            </template>
            <template v-else> &middot; pay at the venue</template>
          </p>
        </div>

        <AppButton
          v-if="when === 'upcoming' && b.status === 'confirmed'"
          variant="secondary"
          :loading="cancelling === b.id"
          @click="cancel(b)"
        >
          Cancel
        </AppButton>
      </li>
    </ul>

    <div v-if="rating" class="sheet">
      <form novalidate @submit.prevent="submitReview">
        <h2>{{ rating.venue_name }}</h2>
        <p class="meta">{{ day(rating.played_at) }} &middot; {{ rating.court_name }}</p>

        <fieldset>
          <legend>Overall</legend>
          <div class="picker">
            <button
              v-for="n in 5"
              :key="n"
              type="button"
              :class="{ on: scores.rating >= n }"
              :aria-label="`${n} out of 5`"
              @click="scores.rating = n"
            >
              ★
            </button>
          </div>
        </fieldset>

        <fieldset v-for="aspect in ['court_quality', 'lighting', 'facilities']" :key="aspect">
          <legend>
            {{ { court_quality: 'Court', lighting: 'Lighting', facilities: 'Facilities' }[aspect] }}
          </legend>
          <div class="picker">
            <button
              v-for="n in 5"
              :key="n"
              type="button"
              :class="{ on: scores[aspect] >= n }"
              :aria-label="`${n} out of 5`"
              @click="scores[aspect] = n"
            >
              ★
            </button>
          </div>
        </fieldset>

        <label class="say">
          <span>Anything to add? (optional)</span>
          <textarea v-model="comment" rows="3" maxlength="1000" />
        </label>

        <p v-if="error" class="alert" role="alert">{{ error }}</p>
        <div class="row">
          <AppButton variant="secondary" @click="rating = null">Cancel</AppButton>
          <AppButton type="submit" :loading="saving">Post review</AppButton>
        </div>
      </form>
    </div>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 640px;
  margin: 0 auto;
  padding: 40px 20px;
}

h1 {
  margin: 0 0 20px;
  font-size: 28px;
  letter-spacing: -0.03em;
}

.tabs {
  display: inline-flex;
  gap: 4px;
  margin-bottom: 22px;
  padding: 3px;
  background: var(--surface-2);
  border-radius: var(--r-sm);
}

.tabs button {
  padding: 7px 16px;
  border: 0;
  border-radius: 6px;
  background: none;
  font-size: 13.5px;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.tabs button[aria-selected='true'] {
  background: var(--surface);
  font-weight: 500;
  box-shadow: var(--shadow-sm);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 10px;
}

li {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
}

li.off {
  color: var(--ink-2);
}

li.off .venue {
  text-decoration: line-through;
}

.venue {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 8px;
}

.tag {
  padding: 2px 8px;
  font-size: 11.5px;
  font-weight: 400;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
  text-decoration: none;
  display: inline-block;
}

.meta {
  margin: 3px 0 0;
  font-size: 13px;
  color: var(--ink-2);
}

.prompt {
  margin-bottom: 26px;
  padding: 18px;
  background: var(--brand-soft);
  border-radius: var(--r-md);
}

.prompt h2 {
  margin: 0;
  font-size: 17px;
  letter-spacing: -0.02em;
}

.prompt > p {
  margin: 4px 0 12px;
  font-size: 13.5px;
  color: var(--ink-2);
}

.prompts {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 8px;
}

.prompts li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 11px 13px;
  background: var(--surface);
  border-radius: var(--r-sm);
}

.sheet {
  position: fixed;
  inset: 0;
  z-index: 20;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(18 24 15 / 0.4);
  overflow-y: auto;
}

.sheet form {
  width: min(420px, 100%);
  display: grid;
  gap: 14px;
  padding: 22px;
  background: var(--surface);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-md);
}

.sheet h2 {
  margin: 0;
  font-size: 19px;
}

fieldset {
  margin: 0;
  padding: 0;
  border: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

legend {
  padding: 0;
  font-size: 13.5px;
  color: var(--ink-2);
  float: left;
}

.picker {
  display: flex;
  gap: 2px;
}

.picker button {
  padding: 2px 4px;
  font-size: 22px;
  line-height: 1;
  color: var(--line);
  background: none;
  border: 0;
  cursor: pointer;
}

.picker button.on {
  color: var(--accent);
}

.say {
  display: grid;
  gap: 6px;
  font-size: 13.5px;
  color: var(--ink-2);
}

.say textarea {
  padding: 10px 12px;
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  resize: vertical;
}

.row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.alert {
  margin: 0;
  padding: 10px 12px;
  font-size: 13.5px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.extras {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 12px;
}

.pay {
  margin: 6px 0 0;
  font-size: 13px;
  font-weight: 500;
}

.pay.paid {
  color: var(--brand);
}

.pay.partial,
.pay.unpaid {
  color: var(--ink-2);
}

li :deep(.btn) {
  margin-left: auto;
  flex-shrink: 0;
}

.alert {
  margin: 0 0 16px;
  padding: 11px 13px;
  font-size: 14px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.empty {
  padding: 48px 16px;
  text-align: center;
  color: var(--ink-2);
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.skeleton {
  height: 160px;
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
</style>
