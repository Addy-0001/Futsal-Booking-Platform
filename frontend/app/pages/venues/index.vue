<script setup>
const { public: cfg } = useRuntimeConfig()
const route = useRoute()
const router = useRouter()

const sport = ref(route.query.sport || '')
const q = ref(route.query.q || '')

const { data: sports } = await useFetch('/sports/', { baseURL: cfg.apiBase, default: () => [] })

const query = computed(() => ({
  ...(sport.value ? { sport: sport.value } : {}),
  ...(q.value ? { q: q.value } : {}),
}))

const { data: venues, pending } = await useFetch('/venues/', {
  baseURL: cfg.apiBase,
  query,
  default: () => [],
})

// Keep the URL shareable as filters change.
watch(query, (value) => router.replace({ query: value }))

useSeoMeta({
  title: 'Find a court in Kathmandu | Booksal',
  description:
    'Browse futsal, badminton, and basketball venues across the valley and see live availability before you go.',
  ogTitle: 'Find a court | Booksal',
  ogDescription: 'Browse venues across the valley and see live availability.',
})
</script>

<template>
  <main>
    <header class="head">
      <h1>Find a court</h1>
      <p>Live availability from every venue on Booksal.</p>
    </header>

    <div class="filters">
      <label class="search">
        <span class="sr">Search venues</span>
        <input v-model="q" type="search" placeholder="Search by name" />
      </label>

      <div class="chips" role="group" aria-label="Filter by sport">
        <button type="button" :aria-pressed="!sport" @click="sport = ''">All sports</button>
        <button
          v-for="s in sports"
          :key="s.id"
          type="button"
          :aria-pressed="sport === s.slug"
          @click="sport = sport === s.slug ? '' : s.slug"
        >
          {{ s.name }}
        </button>
      </div>
    </div>

    <div v-if="pending" class="grid">
      <div v-for="n in 3" :key="n" class="skeleton" />
    </div>

    <p v-else-if="!venues.length" class="empty">
      No venues match that. Try clearing the filters.
    </p>

    <ul v-else class="grid">
      <li v-for="venue in venues" :key="venue.id">
        <NuxtLink :to="`/venues/${venue.slug}`">
          <img
            v-if="venue.image"
            :src="venue.image"
            :alt="`${venue.name} in ${venue.city}`"
            loading="lazy"
          />
          <div v-else class="noimg" aria-hidden="true">{{ venue.name.charAt(0) }}</div>

          <div class="body">
            <h2>{{ venue.name }}</h2>
            <p class="where">{{ venue.address || venue.city }}</p>
            <p class="sports">{{ venue.sports.join(' · ') }}</p>
            <p v-if="venue.rating.average" class="rating">
              <span class="stars" aria-hidden="true">★</span>
              {{ venue.rating.average }}
              <span class="count">({{ venue.rating.count }})</span>
            </p>
          </div>
        </NuxtLink>
      </li>
    </ul>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 1000px;
  margin: 0 auto;
  padding: 40px 20px 56px;
}

.head h1 {
  margin: 0;
  font-size: clamp(1.75rem, 4vw, 2.25rem);
  letter-spacing: -0.03em;
}

.head p {
  margin: 8px 0 28px;
  color: var(--ink-2);
  font-size: 15px;
}

.filters {
  display: grid;
  gap: 14px;
  margin-bottom: 28px;
}

.search input {
  width: 100%;
  max-width: 320px;
  padding: 11px 14px;
  font-size: 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chips button {
  padding: 7px 14px;
  font-size: 13.5px;
  border: 1px solid var(--line);
  border-radius: var(--r-full);
  background: var(--surface);
  cursor: pointer;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out);
}

.chips button:active {
  transform: scale(0.98);
}

.chips button[aria-pressed='true'] {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}

.grid {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
}

.grid a {
  display: block;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
  overflow: hidden;
  text-decoration: none;
  color: inherit;
  transition:
    transform var(--dur-base) var(--ease-out),
    border-color var(--dur-base) var(--ease-out);
}

.grid a:active {
  transform: scale(0.99);
}

@media (hover: hover) and (pointer: fine) {
  .grid a:hover {
    border-color: var(--ink-2);
  }
}

.grid img,
.noimg {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 10;
  object-fit: cover;
}

.noimg {
  display: grid;
  place-items: center;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 40px;
  font-weight: 600;
}

.body {
  padding: 14px;
}

h2 {
  margin: 0;
  font-size: 16px;
  letter-spacing: -0.01em;
}

.where {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--ink-2);
}

.rating {
  margin: 6px 0 0;
  font-size: 13px;
  font-weight: 500;
}

.stars {
  color: var(--accent);
}

.count {
  font-weight: 400;
  color: var(--ink-2);
}

.sports {
  margin: 8px 0 0;
  font-size: 12.5px;
  color: var(--brand);
}

.empty {
  padding: 48px 16px;
  text-align: center;
  color: var(--ink-2);
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.skeleton {
  height: 230px;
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
