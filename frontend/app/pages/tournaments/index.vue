<script setup>
import { day, money } from '~/utils/format'

const { public: cfg } = useRuntimeConfig()

const { data: tournaments } = await useFetch('/tournaments/', {
  baseURL: cfg.apiBase,
  default: () => [],
})

const FORMAT_LABELS = {
  knockout: 'knockout',
  league: 'league',
  groups: 'groups then knockout',
}

useSeoMeta({
  title: 'Tournaments and leagues | Booksal',
  description:
    'Futsal tournaments and leagues across Kathmandu valley. Enter your team and follow the results.',
  ogTitle: 'Tournaments and leagues',
  ogDescription: 'Enter your team and follow the results.',
})
</script>

<template>
  <main>
    <header class="head">
      <h1>Tournaments</h1>
      <p>Enter your team, or follow how one is going.</p>
    </header>

    <p v-if="!tournaments.length" class="empty">
      No tournaments running right now. Check back soon.
    </p>

    <ul v-else class="grid">
      <li v-for="t in tournaments" :key="t.id">
        <NuxtLink :to="`/tournaments/${t.slug}`">
          <p class="badges">
            <span class="tag">{{ FORMAT_LABELS[t.format] ?? t.format }}</span>
            <span v-if="t.is_open_for_entries" class="tag open">taking entries</span>
            <span v-else class="tag">{{ t.status }}</span>
          </p>
          <h2>{{ t.name }}</h2>
          <p class="venue">{{ t.venue_name }}</p>
          <p class="meta">
            {{ day(`${t.starts_on}T12:00:00`) }} &middot;
            {{ t.team_count }}/{{ t.max_teams }} teams
            <template v-if="Number(t.entry_fee)">
              &middot; {{ money(t.entry_fee) }} entry
            </template>
          </p>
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

.grid {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
}

.grid a {
  display: block;
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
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

.badges {
  margin: 0 0 10px;
  display: flex;
  gap: 6px;
}

.tag {
  padding: 2px 9px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.tag.open {
  background: var(--brand-soft);
  color: var(--brand);
}

h2 {
  margin: 0;
  font-size: 17px;
  letter-spacing: -0.01em;
}

.venue {
  margin: 4px 0 0;
  font-size: 13.5px;
  color: var(--brand);
}

.meta {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--ink-2);
}

.empty {
  padding: 48px 16px;
  text-align: center;
  color: var(--ink-2);
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}
</style>
