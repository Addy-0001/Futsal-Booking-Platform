<script setup>
import { day, money, time } from '~/utils/format'

const { public: cfg } = useRuntimeConfig()
const { isAuthenticated, user } = useAuth()
const api = useApi()

const tab = ref('games')
const sport = ref('')
const q = ref('')

const { data: sports } = await useFetch('/sports/', { baseURL: cfg.apiBase, default: () => [] })
const query = computed(() => ({
  ...(sport.value ? { sport: sport.value } : {}),
  ...(q.value ? { q: q.value } : {}),
}))

const { data: games, refresh } = await useFetch('/games/', {
  baseURL: cfg.apiBase,
  query,
  default: () => [],
})
const { data: agents } = await useFetch('/free-agents/', {
  baseURL: cfg.apiBase,
  query,
  default: () => [],
})

const posting = ref(false)
const form = reactive({
  title: '',
  sport: null,
  venue: null,
  area: '',
  starts_at: '',
  spots_needed: 2,
  cost_per_head: '',
  level: 'any',
  join_policy: 'instant',
  notes: '',
})
const busy = ref(false)
const error = ref('')

const { data: venues } = await useFetch('/venues/', { baseURL: cfg.apiBase, default: () => [] })

async function post() {
  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: '/games' } })
  }
  busy.value = true
  error.value = ''
  try {
    await api('/games/', {
      method: 'POST',
      body: {
        ...form,
        sport: form.sport ?? sports.value[0]?.id,
        venue: form.venue || null,
        cost_per_head: form.cost_per_head || 0,
      },
    })
    posting.value = false
    await refresh()
  } catch (e) {
    error.value = e.fields?.area?.[0] || e.fields?.starts_at?.[0] || e.message
  } finally {
    busy.value = false
  }
}

async function joinGame(game) {
  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: '/games' } })
  }
  error.value = ''
  try {
    await api(`/games/${game.id}/join/`, { method: 'POST' })
    await refresh()
  } catch (e) {
    error.value = e.detail || e.message
  }
}

async function leaveGame(game) {
  await api(`/games/${game.id}/leave/`, { method: 'POST' })
  await refresh()
}

function joinLabel(game) {
  if (game.my_join?.status === 'joined') return "You're in"
  if (game.my_join?.status === 'pending') return 'Waiting'
  if (game.host === user.value?.id) return 'Your game'
  if (game.spots_left === 0) return 'Full'
  return game.join_policy === 'approval' ? 'Ask to join' : 'Join'
}

useSeoMeta({
  title: 'Find a game | Booksal',
  description:
    'Games looking for players across Kathmandu valley, and players looking for a game.',
  ogTitle: 'Find a game',
  ogDescription: 'Short a player, or short a game? Both live here.',
})
</script>

<template>
  <main>
    <header class="head">
      <h1>Find a game</h1>
      <p>Short a player, or short a game. Both live here.</p>
    </header>

    <nav class="tabs">
      <button type="button" :aria-current="tab === 'games'" @click="tab = 'games'">
        Games needing players
      </button>
      <button type="button" :aria-current="tab === 'agents'" @click="tab = 'agents'">
        Players looking
      </button>
    </nav>

    <div class="filters">
      <input v-model="q" type="search" placeholder="Search area or venue" />
      <select v-model="sport">
        <option value="">Any sport</option>
        <option v-for="s in sports" :key="s.id" :value="s.slug">{{ s.name }}</option>
      </select>
      <AppButton v-if="tab === 'games'" @click="posting = true">Post a game</AppButton>
      <AppButton v-else variant="secondary" @click="navigateTo('/account/free-agent')">
        List yourself
      </AppButton>
    </div>

    <p v-if="error" class="alert" role="alert">{{ error }}</p>

    <template v-if="tab === 'games'">
      <p v-if="!games.length" class="empty">
        No games looking for players right now. Post one.
      </p>
      <ul v-else class="grid">
        <li v-for="g in games" :key="g.id">
          <p class="badges">
            <span class="tag">{{ g.sport_name }}</span>
            <span class="tag" :class="{ open: g.spots_left > 0 }">
              {{ g.spots_left }} of {{ g.spots_needed }} left
            </span>
            <span v-if="g.join_policy === 'approval'" class="tag">host approves</span>
          </p>
          <h2>{{ g.title }}</h2>
          <p class="where">
            <NuxtLink v-if="g.venue_slug" :to="`/venues/${g.venue_slug}`">
              {{ g.where }}
            </NuxtLink>
            <template v-else>{{ g.where }}</template>
          </p>
          <p class="when mono">{{ day(g.starts_at) }} at {{ time(g.starts_at) }}</p>
          <p v-if="Number(g.cost_per_head)" class="cost mono">
            {{ money(g.cost_per_head) }} each
          </p>
          <p v-if="g.notes" class="notes">{{ g.notes }}</p>

          <p class="host">
            {{ g.host_name }}
            <template v-if="g.host_phone">
              &middot; <a :href="`tel:${g.host_phone}`" class="mono">{{ g.host_phone }}</a>
            </template>
            <template v-else-if="!isAuthenticated">
              &middot; <NuxtLink to="/login">sign in for their number</NuxtLink>
            </template>
          </p>

          <AppButton
            v-if="g.my_join?.status === 'joined' || g.my_join?.status === 'pending'"
            variant="secondary"
            @click="leaveGame(g)"
          >
            {{ g.my_join.status === 'pending' ? 'Cancel request' : 'Pull out' }}
          </AppButton>
          <AppButton
            v-else
            :disabled="g.host === user?.id || g.spots_left === 0"
            @click="joinGame(g)"
          >
            {{ joinLabel(g) }}
          </AppButton>
        </li>
      </ul>
    </template>

    <template v-else>
      <p v-if="!agents.length" class="empty">Nobody listed right now.</p>
      <ul v-else class="grid">
        <li v-for="a in agents" :key="a.id">
          <p class="badges">
            <span v-for="s in a.sport_names" :key="s" class="tag">{{ s }}</span>
            <span class="tag">{{ a.level }}</span>
          </p>
          <h2>{{ a.player_name }}</h2>
          <p class="where">{{ a.areas }}</p>
          <p class="when">{{ a.availability }}</p>
          <p v-if="a.position" class="notes">Plays: {{ a.position }}</p>
          <p v-if="a.note" class="notes">{{ a.note }}</p>
          <p class="host">
            <a v-if="a.player_phone" :href="`tel:${a.player_phone}`" class="mono">
              {{ a.player_phone }}
            </a>
            <NuxtLink v-else-if="!isAuthenticated" to="/login">
              Sign in for their number
            </NuxtLink>
          </p>
        </li>
      </ul>
    </template>

    <div v-if="posting" class="sheet">
      <form novalidate @submit.prevent="post">
        <h2>Post a game</h2>
        <p class="hint">
          This is a noticeboard post, not a booking. Reserve the court separately.
        </p>

        <AppField v-model="form.title" label="What you need" placeholder="Need 2 for Friday" required />
        <label class="select">
          <span>Sport</span>
          <select v-model="form.sport">
            <option v-for="s in sports" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>
        <label class="select">
          <span>Venue</span>
          <select v-model="form.venue">
            <option :value="null">Not on Booksal</option>
            <option v-for="v in venues" :key="v.id" :value="v.id">{{ v.name }}</option>
          </select>
        </label>
        <AppField
          v-if="!form.venue"
          v-model="form.area"
          label="Area"
          placeholder="Koteshwor"
          required
        />
        <AppField v-model="form.starts_at" label="When" type="datetime-local" required />
        <div class="two">
          <AppField
            v-model.number="form.spots_needed"
            label="Players needed"
            type="number"
            min="1"
            required
          />
          <AppField v-model="form.cost_per_head" label="Cost each" type="number" min="0" />
        </div>
        <label class="select">
          <span>Who can join</span>
          <select v-model="form.join_policy">
            <option value="instant">Anyone, first come first served</option>
            <option value="approval">I approve each player</option>
          </select>
        </label>
        <AppField v-model="form.notes" label="Anything else" />

        <p v-if="error" class="alert" role="alert">{{ error }}</p>
        <div class="two">
          <AppButton variant="secondary" @click="posting = false">Cancel</AppButton>
          <AppButton type="submit" :loading="busy">Post</AppButton>
        </div>
      </form>
    </div>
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
  margin: 8px 0 24px;
  color: var(--ink-2);
  font-size: 15px;
}

.tabs {
  display: flex;
  gap: 2px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--line);
}

.tabs button {
  padding: 9px 14px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: none;
  font-size: 14px;
  color: var(--ink-2);
  cursor: pointer;
}

.tabs button[aria-current='true'] {
  color: var(--ink);
  font-weight: 500;
  border-bottom-color: var(--brand);
}

.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 22px;
}

.filters input,
.filters select {
  padding: 10px 12px;
  font-size: 15px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.filters input {
  flex: 1;
  min-width: 180px;
}

.grid {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
}

.grid li {
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
}

.badges {
  margin: 0 0 10px;
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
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
  font-size: 16px;
  letter-spacing: -0.01em;
}

.where {
  margin: 5px 0 0;
  font-size: 14px;
  color: var(--brand);
}

.when {
  margin: 3px 0 0;
  font-size: 13.5px;
  color: var(--ink-2);
}

.cost {
  margin: 6px 0 0;
  font-size: 13.5px;
  font-weight: 500;
}

.notes {
  margin: 8px 0 0;
  font-size: 13.5px;
  color: var(--ink-2);
}

.host {
  margin: 12px 0 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  font-size: 13px;
  color: var(--ink-2);
}

.grid :deep(.btn) {
  width: 100%;
}

.empty {
  padding: 48px 16px;
  text-align: center;
  color: var(--ink-2);
  border: 1px dashed var(--line);
  border-radius: var(--r-md);
}

.alert {
  margin: 0 0 16px;
  padding: 11px 13px;
  font-size: 14px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.sheet {
  position: fixed;
  inset: 0;
  z-index: 20;
  display: grid;
  place-items: center;
  padding: 20px;
  overflow-y: auto;
  background: rgb(18 24 15 / 0.4);
}

.sheet form {
  width: min(420px, 100%);
  display: grid;
  gap: 13px;
  padding: 22px;
  background: var(--surface);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-md);
}

.sheet h2 {
  margin: 0;
}

.hint {
  margin: 0;
  font-size: 13px;
  color: var(--ink-2);
}

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.select {
  display: grid;
  gap: 6px;
  font-size: 13.5px;
  font-weight: 500;
}

.select select {
  padding: 11px 12px;
  font-size: 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-weight: 400;
}
</style>
