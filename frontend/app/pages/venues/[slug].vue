<script setup>
import { isoDate, labelForDate, money, time, upcomingDays } from '~/utils/format'

const { public: cfg } = useRuntimeConfig()
const route = useRoute()
const { isAuthenticated } = useAuth()
const api = useApi()

const slug = route.params.slug
const date = ref(route.query.date || isoDate())
const days = upcomingDays(14)

const { data: venue } = await useFetch(`/venues/${slug}/`, {
  baseURL: cfg.apiBase,
  // A missing venue must 404, not render an empty shell that search engines index.
  onResponseError: () => {},
})

if (!venue.value) {
  throw createError({ statusCode: 404, statusMessage: 'Venue not found', fatal: true })
}

const { data: availability, pending, refresh } = await useFetch(
  () => `/venues/${slug}/availability/`,
  { baseURL: cfg.apiBase, query: computed(() => ({ date: date.value })), default: () => ({ courts: [] }) },
)

const selected = ref(null)
const advanceDue = ref(null)
const booking = ref(false)
const error = ref('')
const justBooked = ref(null)
const askedRegular = ref(false)

watch(date, (value) => {
  selected.value = null
  justBooked.value = null
  askedRegular.value = false
  navigateTo({ query: { date: value } }, { replace: true })
})

const weekdayOf = (iso) => (new Date(`${iso}T12:00:00`).getDay() + 6) % 7

/** Ask the venue for this same slot every week. They decide; nothing is held yet. */
async function askRegular() {
  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: route.fullPath } })
  }
  error.value = ''
  booking.value = true
  try {
    await api('/regulars/', {
      method: 'POST',
      body: {
        court: selected.value.court.id,
        weekday: weekdayOf(date.value),
        start_time: time(selected.value.start_at),
        end_time: time(selected.value.end_at),
      },
    })
    askedRegular.value = true
    selected.value = null
  } catch (e) {
    error.value = e.fields?.detail || e.fields?.start_at?.[0] || e.message
  } finally {
    booking.value = false
  }
}

// Non-bookable things (a pool) still belong on the page, just not in the picker.
const showcase = computed(() => venue.value.courts.filter((c) => !c.is_bookable))

const openToday = computed(() => {
  const weekday = (new Date(`${date.value}T12:00:00`).getDay() + 6) % 7
  return venue.value.hours.find((h) => h.weekday === weekday)
})

// Extras ------------------------------------------------------------------

const basket = ref({})

/** What this court can be offered. Sport-specific kit only shows on its own sport. */
const extras = computed(() => {
  const court = selected.value?.court
  if (!court) return []
  return (venue.value.addons || []).filter((a) => !a.sport || a.sport === court.sport)
})

const extrasTotal = computed(() =>
  extras.value.reduce((sum, a) => sum + Number(a.price) * (basket.value[a.id] || 0), 0),
)

const grandTotal = computed(
  () => Number(selected.value?.price || 0) + extrasTotal.value,
)

function bump(item, by) {
  const next = (basket.value[item.id] || 0) + by
  basket.value = {
    ...basket.value,
    [item.id]: Math.max(0, Math.min(next, item.max_per_booking)),
  }
}

const basketLines = () =>
  Object.entries(basket.value)
    .filter(([, q]) => q > 0)
    .map(([addon, quantity]) => ({ addon: Number(addon), quantity }))

async function pick(slot, court) {
  if (!slot.is_available) return
  error.value = ''
  selected.value = { ...slot, court }
  advanceDue.value = null
  // A basket belongs to the slot it was filled for, not to the page.
  basket.value = {}

  // Ask what the venue wants up front. Public endpoint, so this works before
  // sign-in and the player is never surprised at the counter.
  try {
    const q = await api('/quote/', {
      method: 'POST',
      body: { court: court.id, start_at: slot.start_at, end_at: slot.end_at },
      auth: false,
    })
    if (Number(q.advance_due) > 0) advanceDue.value = q.advance_due
  } catch {
    // Price is already shown on the slot; the advance hint is a bonus.
  }
}

function reasonText(slot, court) {
  if (slot.reason === 'past') return 'Past'
  if (slot.reason === 'blocked') return 'Unavailable'
  return slot.held_by && slot.held_by !== court.name ? 'In use' : 'Booked'
}

// Waitlist ----------------------------------------------------------------

const queued = ref([])
const queueing = ref(null)

/** Somebody else has it. Ask to be told the moment they give it up. */
async function queueFor(slot, court) {
  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: route.fullPath } })
  }
  error.value = ''
  queueing.value = slot.start_at + court.id
  try {
    await api('/waitlist/', {
      method: 'POST',
      body: { court: court.id, start_at: slot.start_at, end_at: slot.end_at },
    })
    queued.value = [...queued.value, slot.start_at + court.id]
  } catch (e) {
    error.value = e.fields?.detail || e.message
  } finally {
    queueing.value = null
  }
}

const isQueued = (slot, court) => queued.value.includes(slot.start_at + court.id)

/** Only worth queueing for a future slot somebody actually holds. */
const canQueue = (slot) => slot.reason === 'booked' || slot.reason === 'blocked'

async function confirm() {
  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: route.fullPath } })
  }
  booking.value = true
  error.value = ''
  try {
    const made = await api('/bookings/', {
      method: 'POST',
      body: {
        court: selected.value.court.id,
        start_at: selected.value.start_at,
        end_at: selected.value.end_at,
        addons: basketLines(),
      },
    })
    justBooked.value = made
    selected.value = null
    basket.value = {}
    await refresh()
  } catch (e) {
    error.value = e.message
  } finally {
    booking.value = false
  }
}

// Reviews -----------------------------------------------------------------

const { data: reviews } = await useFetch('/reviews/', {
  baseURL: cfg.apiBase,
  query: { venue: slug },
  default: () => ({ rating: { average: null, count: 0 }, reviews: [] }),
})

const stars = (n) => '★'.repeat(n) + '☆'.repeat(5 - n)

const ogImage = computed(() =>
  venue.value.image
    ? venue.value.image.startsWith('http')
      ? venue.value.image
      : `${cfg.siteUrl}${venue.value.image}`
    : undefined,
)

useSeoMeta({
  title: () => `${venue.value.name}, ${venue.value.city} | Booksal`,
  description: () =>
    venue.value.description ||
    `Book ${venue.value.sports.join(', ')} at ${venue.value.name} in ${venue.value.city}.`,
  ogTitle: () => venue.value.name,
  ogDescription: () =>
    venue.value.description || `Book a court at ${venue.value.name}, ${venue.value.city}.`,
  ogImage,
  ogUrl: () => `${cfg.siteUrl}/venues/${slug}`,
  ogType: 'website',
  twitterCard: 'summary_large_image',
})

// Rich result for a local sports venue.
useHead({
  script: [
    {
      type: 'application/ld+json',
      innerHTML: computed(() =>
        JSON.stringify({
          '@context': 'https://schema.org',
          '@type': 'SportsActivityLocation',
          name: venue.value.name,
          description: venue.value.description || undefined,
          image: ogImage.value,
          telephone: venue.value.phone || undefined,
          address: {
            '@type': 'PostalAddress',
            streetAddress: venue.value.address || undefined,
            addressLocality: venue.value.city,
            addressCountry: 'NP',
          },
          openingHoursSpecification: venue.value.hours.map((h) => ({
            '@type': 'OpeningHoursSpecification',
            dayOfWeek: h.weekday_name,
            opens: h.opens_at,
            closes: h.closes_at,
          })),
        }),
      ),
    },
  ],
})
</script>

<template>
  <main>
    <NuxtLink to="/venues" class="back">&larr; All venues</NuxtLink>

    <header class="hero">
      <img v-if="venue.image" :src="venue.image" :alt="venue.name" />
      <div>
        <h1>{{ venue.name }}</h1>
        <p class="where">{{ venue.address || venue.city }}</p>
        <p v-if="venue.description" class="desc">{{ venue.description }}</p>
        <p v-if="venue.phone" class="phone mono">{{ venue.phone }}</p>
      </div>
    </header>

    <section v-if="showcase.length" class="also">
      <h2>Also here</h2>
      <p>
        {{ showcase.map((c) => c.name).join(', ') }} &mdash; available at the venue, not
        bookable online.
      </p>
    </section>

    <section class="booking">
      <h2>Pick a time</h2>

      <div class="strip" role="group" aria-label="Choose a date">
        <button
          v-for="d in days"
          :key="d.iso"
          type="button"
          :aria-pressed="date === d.iso"
          @click="date = d.iso"
        >
          <span class="wd">{{ d.weekday }}</span>
          <span class="dn mono">{{ d.dayNum }}</span>
        </button>
      </div>

      <p class="dayline">
        {{ labelForDate(date) }}
        <span v-if="openToday" class="mono muted">
          {{ openToday.opens_at.slice(0, 5) }}-{{ openToday.closes_at.slice(0, 5) }}
        </span>
        <span v-if="availability.is_holiday" class="holiday">Holiday rates</span>
      </p>

      <p v-if="justBooked" class="ok" role="status">
        Booked. {{ justBooked.court_name }},
        {{ time(justBooked.start_at) }} to {{ time(justBooked.end_at) }}<template
          v-if="justBooked.price"
        >, {{ money(justBooked.price) }}</template>.
        <template v-if="Number(justBooked.advance_due) > 0">
          The venue asks for {{ money(justBooked.advance_due) }} up front.
        </template>
        <template v-else>Pay at the venue.</template>
        <NuxtLink to="/account/bookings">See your bookings</NuxtLink>
      </p>

      <p v-if="askedRegular" class="ok" role="status">
        Asked. {{ venue.name }} will confirm whether you can have that slot every week.
        <NuxtLink to="/account/regulars">Your regulars</NuxtLink>
      </p>

      <div v-if="pending" class="skeleton" />

      <p v-else-if="!availability.courts.length" class="empty">
        Closed on this day. Try another date.
      </p>

      <div v-else class="courts">
        <article v-for="entry in availability.courts" :key="entry.court.id">
          <header>
            <h3>{{ entry.court.name }}</h3>
            <p v-if="entry.court.format">{{ entry.court.format }}</p>
          </header>

          <ul>
            <li v-for="slot in entry.slots" :key="slot.start_at">
              <button
                type="button"
                :class="{
                  free: slot.is_available,
                  on: selected?.start_at === slot.start_at && selected?.court.id === entry.court.id,
                }"
                :disabled="!slot.is_available"
                @click="pick(slot, entry.court)"
              >
                <span class="mono">{{ time(slot.start_at) }}</span>
                <small v-if="!slot.is_available">{{ reasonText(slot, entry.court) }}</small>
                <small v-else-if="slot.price" class="mono price">{{ money(slot.price) }}</small>
              </button>
              <button
                v-if="canQueue(slot)"
                type="button"
                class="queue"
                :disabled="isQueued(slot, entry.court) || queueing === slot.start_at + entry.court.id"
                @click="queueFor(slot, entry.court)"
              >
                {{ isQueued(slot, entry.court) ? 'On the list' : 'Tell me if it frees' }}
              </button>
            </li>
          </ul>
        </article>
      </div>
    </section>

    <section v-if="reviews.rating.count" class="block reviews">
      <h2>
        What players say
        <span class="score">
          <span class="starrow" aria-hidden="true">★</span>
          {{ reviews.rating.average }}
          <span class="count">from {{ reviews.rating.count }}</span>
        </span>
      </h2>

      <dl class="aspects">
        <div v-if="reviews.rating.court_quality">
          <dt>Court</dt>
          <dd>{{ reviews.rating.court_quality }}</dd>
        </div>
        <div v-if="reviews.rating.lighting">
          <dt>Lighting</dt>
          <dd>{{ reviews.rating.lighting }}</dd>
        </div>
        <div v-if="reviews.rating.facilities">
          <dt>Facilities</dt>
          <dd>{{ reviews.rating.facilities }}</dd>
        </div>
      </dl>

      <ul class="reviewlist">
        <li v-for="r in reviews.reviews" :key="r.id">
          <p class="head">
            <span class="starrow" :aria-label="`${r.rating} out of 5`">{{ stars(r.rating) }}</span>
            <span class="name">{{ r.author_name }}</span>
          </p>
          <p v-if="r.comment" class="said">{{ r.comment }}</p>
          <p v-if="r.reply" class="venuesaid">
            <strong>{{ venue.name }}:</strong> {{ r.reply }}
          </p>
        </li>
      </ul>
    </section>

    <!-- Sticky confirm bar: on a phone the chosen slot scrolls out of view otherwise. -->
    <div v-if="selected" class="confirm">
      <div class="chosen">
        <p class="pick">{{ selected.court.name }}</p>
        <p class="picktime mono">
          {{ labelForDate(date) }}, {{ time(selected.start_at) }} to {{ time(selected.end_at) }}
        </p>
        <p v-if="selected.price" class="pickprice mono">
          {{ money(grandTotal) }}
          <span v-if="extrasTotal" class="muted">
            &middot; {{ money(selected.price) }} court + {{ money(extrasTotal) }} extras
          </span>
          <span v-else-if="advanceDue" class="muted">
            &middot; {{ money(advanceDue) }} up front
          </span>
        </p>

        <details v-if="extras.length" class="extras">
          <summary>
            Add bibs, water or kit<span v-if="extrasTotal"> &middot; {{ money(extrasTotal) }}</span>
          </summary>
          <ul>
            <li v-for="item in extras" :key="item.id">
              <div>
                <p class="ename">{{ item.label }}</p>
                <p class="eprice mono">{{ money(item.price) }}</p>
              </div>
              <div class="stepper">
                <button
                  type="button"
                  :disabled="!basket[item.id]"
                  :aria-label="`One fewer ${item.name}`"
                  @click="bump(item, -1)"
                >
                  &minus;
                </button>
                <span class="mono qty">{{ basket[item.id] || 0 }}</span>
                <button
                  type="button"
                  :disabled="(basket[item.id] || 0) >= item.max_per_booking"
                  :aria-label="`One more ${item.name}`"
                  @click="bump(item, 1)"
                >
                  +
                </button>
              </div>
            </li>
          </ul>
          <p class="enote">Paid at the venue with the court.</p>
        </details>
      </div>
      <div class="choices">
        <button type="button" class="everyweek" :disabled="booking" @click="askRegular">
          Every week?
        </button>
        <AppButton :loading="booking" @click="confirm">
          {{ isAuthenticated ? 'Confirm booking' : 'Sign in to book' }}
        </AppButton>
      </div>
    </div>

    <p v-if="error" class="alert" role="alert">{{ error }}</p>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 900px;
  margin: 0 auto;
  padding: 24px 20px 120px;
}

.back {
  font-size: 13.5px;
  color: var(--ink-2);
  text-decoration: none;
}

.hero {
  display: grid;
  gap: 20px;
  margin: 18px 0 36px;
}

@media (min-width: 720px) {
  .hero {
    grid-template-columns: 300px 1fr;
    align-items: start;
  }
}

.hero img {
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: var(--r-md);
}

h1 {
  margin: 0;
  font-size: clamp(1.6rem, 4vw, 2.1rem);
  letter-spacing: -0.03em;
}

.where {
  margin: 6px 0 0;
  color: var(--ink-2);
  font-size: 14.5px;
}

.desc {
  margin: 14px 0 0;
  max-width: 55ch;
  font-size: 15px;
}

.phone {
  margin: 12px 0 0;
  font-size: 14px;
  color: var(--ink-2);
}

.also {
  padding: 14px 16px;
  margin-bottom: 32px;
  background: var(--surface-2);
  border-radius: var(--r-md);
}

.also h2 {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
}

.also p {
  margin: 0;
  font-size: 13.5px;
  color: var(--ink-2);
}

.booking h2 {
  margin: 0 0 14px;
  font-size: 18px;
  letter-spacing: -0.02em;
}

.strip {
  display: flex;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 6px;
  scroll-snap-type: x proximity;
}

.strip button {
  flex: 0 0 auto;
  display: grid;
  gap: 2px;
  justify-items: center;
  width: 56px;
  padding: 9px 0;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  cursor: pointer;
  scroll-snap-align: start;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out);
}

.strip button:active {
  transform: scale(0.98);
}

.strip button[aria-pressed='true'] {
  background: var(--ink);
  border-color: var(--ink);
  color: var(--paper);
}

.wd {
  font-size: 11.5px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  opacity: 0.7;
}

.dn {
  font-size: 15px;
  font-weight: 600;
}

.dayline {
  margin: 16px 0 12px;
  font-size: 14px;
  font-weight: 500;
}

.muted {
  margin-left: 8px;
  font-weight: 400;
  font-size: 13px;
  color: var(--ink-2);
}

.courts {
  display: grid;
  gap: 22px;
}

.courts header {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 8px;
}

h3 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 600;
}

.courts header p {
  margin: 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.courts ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 6px;
  grid-template-columns: repeat(auto-fill, minmax(86px, 1fr));
}

.courts li button {
  width: 100%;
  display: grid;
  gap: 1px;
  padding: 9px 4px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-size: 13.5px;
  cursor: pointer;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
}

.courts li button:active:not(:disabled) {
  transform: scale(0.97);
}

.courts li button:disabled {
  background: var(--surface-2);
  color: var(--ink-2);
  cursor: not-allowed;
}

.courts li button small {
  font-size: 10.5px;
  opacity: 0.8;
}

.free {
  border-color: var(--brand) !important;
  color: var(--brand);
}

.on {
  background: var(--brand) !important;
  border-color: var(--brand) !important;
  color: #fff !important;
}

@media (hover: hover) and (pointer: fine) {
  .free:hover {
    background: var(--brand-soft);
  }
}

.confirm {
  position: fixed;
  left: 50%;
  bottom: 16px;
  transform: translateX(-50%);
  z-index: 10;
  width: min(560px, calc(100vw - 32px));
  display: flex;
  /* Bottom-aligned so the confirm button stays put as the extras panel grows. */
  align-items: flex-end;
  gap: 16px;
  padding: 12px 14px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-md);
  animation: rise var(--dur-slow) var(--ease-out);
}

@keyframes rise {
  from {
    opacity: 0;
    transform: translate(-50%, 8px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .confirm {
    animation: none;
  }
}

.pick {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
}

.picktime {
  margin: 2px 0 0;
  font-size: 12.5px;
  color: var(--ink-2);
}

.pickprice {
  margin: 3px 0 0;
  font-size: 13.5px;
  font-weight: 600;
}

.holiday {
  margin-left: 10px;
  padding: 2px 9px;
  font-size: 12px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--accent);
  color: var(--accent-ink);
}

.price {
  color: var(--brand);
  font-weight: 500;
}

.chosen {
  min-width: 0;
}

.reviews h2 {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 12px;
}

.score {
  font-size: 15px;
  font-weight: 600;
}

.starrow {
  color: var(--accent);
  letter-spacing: 2px;
}

.count {
  font-weight: 400;
  font-size: 13px;
  color: var(--ink-2);
}

.aspects {
  margin: 0 0 16px;
  display: flex;
  flex-wrap: wrap;
  gap: 22px;
}

.aspects div {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.aspects dt {
  font-size: 13px;
  color: var(--ink-2);
}

.aspects dd {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.reviewlist {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 12px;
}

.reviewlist li {
  padding: 14px 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
}

.head {
  margin: 0;
  display: flex;
  align-items: baseline;
  gap: 10px;
}

.name {
  font-size: 13.5px;
  font-weight: 500;
}

.said {
  margin: 8px 0 0;
  font-size: 14px;
}

.venuesaid {
  margin: 10px 0 0;
  padding: 9px 11px;
  font-size: 13.5px;
  color: var(--ink-2);
  background: var(--surface-2);
  border-radius: var(--r-sm);
}

/* Quiet: booking a free slot is the job, queueing for a taken one is the aside. */
.queue {
  width: 100%;
  margin-top: 3px;
  padding: 4px 2px;
  border: 0;
  background: none;
  font: inherit;
  font-size: 11px;
  color: var(--ink-2);
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.queue:hover:not(:disabled) {
  color: var(--brand);
}

.queue:disabled {
  color: var(--brand);
  text-decoration: none;
  cursor: default;
}

.extras {
  margin-top: 8px;
  font-size: 13px;
}

.extras summary {
  color: var(--brand);
  cursor: pointer;
}

.extras ul {
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  overflow: hidden;
  /* The bar is fixed to the viewport, so a long catalogue has to scroll. */
  max-height: 40vh;
  overflow-y: auto;
}

.extras li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px;
  background: var(--surface);
}

.ename {
  margin: 0;
  font-weight: 500;
}

.eprice {
  margin: 1px 0 0;
  font-size: 12px;
  color: var(--ink-2);
}

.enote {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--ink-2);
}

.stepper {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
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
  min-width: 22px;
  text-align: center;
}

.choices {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

/* Quiet on purpose: booking once is the main action, a standing slot is the aside. */
.everyweek {
  padding: 8px 2px;
  border: 0;
  background: none;
  font: inherit;
  font-size: 13.5px;
  color: var(--ink-2);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.everyweek:hover {
  color: var(--brand);
}

.everyweek:disabled {
  opacity: 0.5;
  cursor: default;
}

.ok {
  margin: 0 0 16px;
  padding: 11px 13px;
  font-size: 14px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}

.alert {
  margin: 16px 0 0;
  padding: 11px 13px;
  font-size: 14px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.empty {
  padding: 40px 16px;
  text-align: center;
  color: var(--ink-2);
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.skeleton {
  height: 200px;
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
