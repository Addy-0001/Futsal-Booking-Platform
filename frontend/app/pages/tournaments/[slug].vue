<script setup>
import { day, money, time } from '~/utils/format'

const { public: cfg } = useRuntimeConfig()
const route = useRoute()
const { isAuthenticated } = useAuth()
const api = useApi()

const slug = route.params.slug

const { data: t, refresh } = await useFetch(`/tournaments/${slug}/`, {
  baseURL: cfg.apiBase,
  onResponseError: () => {},
})

if (!t.value) {
  throw createError({ statusCode: 404, statusMessage: 'Tournament not found', fatal: true })
}

const entering = ref(false)
const form = reactive({ name: '', captain_name: '', captain_phone: '', roster: '' })
const busy = ref(false)
const error = ref('')
const entered = ref(false)

async function enter() {
  if (!isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: route.fullPath } })
  }
  busy.value = true
  error.value = ''
  try {
    await api(`/tournaments/${slug}/enter/`, { method: 'POST', body: { ...form } })
    entered.value = true
    entering.value = false
    await refresh()
  } catch (e) {
    error.value = e.fields?.name?.[0] || e.fields?.captain_phone?.[0] || e.message
  } finally {
    busy.value = false
  }
}

function byRound(matches) {
  const grouped = {}
  for (const m of matches) (grouped[m.round_number] ??= []).push(m)
  return Object.entries(grouped).map(([n, ms]) => ({ round: Number(n), matches: ms }))
}

// A groups tournament has two halves: the matchdays, then the bracket that comes
// out of them. Everything else is one list.
const groupRounds = computed(() => byRound(t.value.matches.filter((m) => m.group)))
const bracketRounds = computed(() => byRound(t.value.matches.filter((m) => !m.group)))

function matchdayLabel(n) {
  return `Matchday ${n}`
}

function roundLabel(n) {
  if (t.value.format === 'league') return matchdayLabel(n)
  const total = Math.max(...bracketRounds.value.map((r) => r.round))
  if (n === total) return 'Final'
  if (n === total - 1) return 'Semi-finals'
  if (n === total - 2) return 'Quarter-finals'
  return `Round ${n}`
}

const FORMAT_LABELS = {
  knockout: 'knockout',
  league: 'league',
  groups: 'groups then knockout',
}
const formatLabel = computed(() => FORMAT_LABELS[t.value.format] ?? t.value.format)

useSeoMeta({
  title: () => `${t.value.name} at ${t.value.venue_name} | Booksal`,
  description: () =>
    t.value.description ||
    `${t.value.format} tournament at ${t.value.venue_name}, starting ${t.value.starts_on}.`,
  ogTitle: () => t.value.name,
  ogDescription: () => t.value.description || `${t.value.format} at ${t.value.venue_name}`,
  ogUrl: () => `${cfg.siteUrl}/tournaments/${slug}`,
})
</script>

<template>
  <main>
    <NuxtLink to="/tournaments" class="back">&larr; All tournaments</NuxtLink>

    <header class="hero">
      <p class="badges">
        <span class="tag">{{ formatLabel }}</span>
        <span v-if="t.is_open_for_entries" class="tag open">taking entries</span>
        <span v-else class="tag">{{ t.status }}</span>
      </p>
      <h1>{{ t.name }}</h1>
      <p class="venue">
        <NuxtLink :to="`/venues/${t.venue_slug}`">{{ t.venue_name }}</NuxtLink>
      </p>
      <p v-if="t.description" class="desc">{{ t.description }}</p>
      <p class="facts mono">
        {{ day(`${t.starts_on}T12:00:00`) }} &middot;
        {{ t.team_count }}/{{ t.max_teams }} teams
        <template v-if="Number(t.entry_fee)"> &middot; {{ money(t.entry_fee) }} entry</template>
      </p>

      <p v-if="t.winner" class="champion">Winner: <strong>{{ t.winner.name }}</strong></p>

      <p v-if="entered" class="ok" role="status">
        Entered. The venue will confirm your place.
      </p>
      <AppButton v-else-if="t.is_open_for_entries" @click="entering = true">
        {{ isAuthenticated ? 'Enter a team' : 'Sign in to enter' }}
      </AppButton>
    </header>

    <section v-if="t.teams.length" class="block">
      <h2>Teams</h2>
      <ul class="teams">
        <li v-for="team in t.teams" :key="team.id">
          {{ team.name }}
          <span v-if="team.group_name" class="pool">{{ team.group_name }}</span>
        </li>
      </ul>
    </section>

    <section v-if="t.format === 'league' && t.table.length" class="block">
      <h2>Table</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Team</th>
            <th scope="col" class="num">P</th>
            <th scope="col" class="num">W</th>
            <th scope="col" class="num">D</th>
            <th scope="col" class="num">L</th>
            <th scope="col" class="num">GD</th>
            <th scope="col" class="num">Pts</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, i) in t.table" :key="row.team">
            <th scope="row">{{ i + 1 }}. {{ row.name }}</th>
            <td class="num mono">{{ row.played }}</td>
            <td class="num mono">{{ row.won }}</td>
            <td class="num mono">{{ row.drawn }}</td>
            <td class="num mono">{{ row.lost }}</td>
            <td class="num mono">{{ row.goal_difference }}</td>
            <td class="num mono pts">{{ row.points }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="t.groups.length" class="block">
      <h2>Groups</h2>
      <p class="note">Top {{ t.qualifiers_per_group }} from each group go through.</p>
      <div class="pools">
        <article v-for="g in t.groups" :key="g.group">
          <h3>Group {{ g.name }}</h3>
          <table>
            <thead>
              <tr>
                <th scope="col">Team</th>
                <th scope="col" class="num">P</th>
                <th scope="col" class="num">W</th>
                <th scope="col" class="num">D</th>
                <th scope="col" class="num">L</th>
                <th scope="col" class="num">GD</th>
                <th scope="col" class="num">Pts</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in g.rows" :key="row.team" :class="{ through: i < g.qualify }">
                <th scope="row">{{ i + 1 }}. {{ row.name }}</th>
                <td class="num mono">{{ row.played }}</td>
                <td class="num mono">{{ row.won }}</td>
                <td class="num mono">{{ row.drawn }}</td>
                <td class="num mono">{{ row.lost }}</td>
                <td class="num mono">{{ row.goal_difference }}</td>
                <td class="num mono pts">{{ row.points }}</td>
              </tr>
            </tbody>
          </table>
        </article>
      </div>
    </section>

    <section v-if="groupRounds.length" class="block">
      <h2>Group matches</h2>
      <article v-for="r in groupRounds" :key="r.round" class="round">
        <h3>{{ matchdayLabel(r.round) }}</h3>
        <ul class="fixtures">
          <li v-for="m in r.matches" :key="m.id">
            <span class="pool">{{ m.group_name }}</span>
            <span class="teams-line">
              {{ m.home_name || 'TBC' }} <span class="v">v</span> {{ m.away_name || 'TBC' }}
            </span>
            <span v-if="m.status === 'played'" class="score mono">
              {{ m.home_score }} - {{ m.away_score }}
            </span>
            <span v-if="m.starts_at" class="when mono">
              {{ day(m.starts_at) }} {{ time(m.starts_at) }}
            </span>
          </li>
        </ul>
      </article>
    </section>

    <section v-if="bracketRounds.length" class="block">
      <h2>{{ t.format === 'league' ? 'Fixtures' : 'Bracket' }}</h2>
      <article v-for="r in bracketRounds" :key="r.round" class="round">
        <h3>{{ roundLabel(r.round) }}</h3>
        <ul class="fixtures">
          <li v-for="m in r.matches" :key="m.id">
            <span class="teams-line">
              {{ m.home_name || 'TBC' }} <span class="v">v</span> {{ m.away_name || 'TBC' }}
            </span>
            <span v-if="m.is_bye" class="tag">bye</span>
            <span v-else-if="m.status === 'played'" class="score mono">
              {{ m.home_score }} - {{ m.away_score }}
            </span>
            <span v-if="m.starts_at" class="when mono">
              {{ day(m.starts_at) }} {{ time(m.starts_at) }}
            </span>
          </li>
        </ul>
      </article>
    </section>

    <p v-if="t.format === 'groups' && !bracketRounds.length && groupRounds.length" class="note">
      The knockout is drawn once every group match has been played.
    </p>

    <div v-if="entering" class="sheet">
      <form novalidate @submit.prevent="enter">
        <h2>Enter your team</h2>
        <AppField v-model="form.name" label="Team name" required />
        <AppField v-model="form.captain_name" label="Your name" required />
        <AppField
          v-model="form.captain_phone"
          label="Your mobile"
          type="tel"
          inputmode="numeric"
          hint="The venue calls this number to confirm."
          required
        />
        <AppField v-model="form.roster" label="Players (optional)" />
        <p v-if="error" class="alert" role="alert">{{ error }}</p>
        <div class="row">
          <AppButton variant="secondary" @click="entering = false">Cancel</AppButton>
          <AppButton type="submit" :loading="busy">Enter</AppButton>
        </div>
      </form>
    </div>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 820px;
  margin: 0 auto;
  padding: 24px 20px 56px;
}

.back {
  font-size: 13.5px;
  color: var(--ink-2);
  text-decoration: none;
}

.hero {
  margin: 18px 0 32px;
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

h1 {
  margin: 0;
  font-size: clamp(1.6rem, 4vw, 2.1rem);
  letter-spacing: -0.03em;
}

.venue {
  margin: 6px 0 0;
  font-size: 14.5px;
}

.desc {
  margin: 14px 0 0;
  max-width: 55ch;
  font-size: 15px;
}

.facts {
  margin: 12px 0 16px;
  font-size: 13.5px;
  color: var(--ink-2);
}

.champion {
  margin: 0 0 16px;
  padding: 11px 13px;
  font-size: 15px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}

.ok {
  margin: 0;
  padding: 11px 13px;
  font-size: 14px;
  background: var(--brand-soft);
  color: var(--brand);
  border-radius: var(--r-sm);
}

.block {
  margin-bottom: 32px;
}

h2 {
  margin: 0 0 12px;
  font-size: 18px;
  letter-spacing: -0.02em;
}

h3 {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-2);
}

.teams {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.teams li {
  padding: 6px 12px;
  font-size: 13.5px;
  border: 1px solid var(--line);
  border-radius: var(--r-full);
  background: var(--surface);
}

table {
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

.num {
  text-align: right;
  width: 1%;
  white-space: nowrap;
}

.pts {
  font-weight: 600;
}

.note {
  margin: 0 0 14px;
  font-size: 13.5px;
  color: var(--ink-2);
}

.pools {
  display: grid;
  gap: 20px;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
}

/* The qualifying places, marked the way a printed table marks them. */
.through th[scope='row'] {
  font-weight: 600;
  box-shadow: inset 3px 0 0 var(--brand);
}

.pool {
  padding: 1px 8px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.round {
  margin-bottom: 18px;
}

.fixtures {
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

.fixtures li {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 14px;
  background: var(--surface);
  font-size: 14px;
  flex-wrap: wrap;
}

.teams-line {
  font-weight: 500;
}

.v {
  color: var(--ink-2);
  font-weight: 400;
  padding: 0 2px;
}

.score {
  font-weight: 600;
  color: var(--brand);
}

.when {
  margin-left: auto;
  font-size: 12.5px;
  color: var(--ink-2);
}

.sheet {
  position: fixed;
  inset: 0;
  z-index: 20;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(18 24 15 / 0.4);
}

.sheet form {
  width: min(400px, 100%);
  display: grid;
  gap: 14px;
  padding: 22px;
  background: var(--surface);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-md);
  animation: pop var(--dur-slow) var(--ease-out);
}

@keyframes pop {
  from {
    opacity: 0;
    transform: scale(0.97);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sheet form {
    animation: none;
  }
}

.sheet h2 {
  margin: 0;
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
</style>
