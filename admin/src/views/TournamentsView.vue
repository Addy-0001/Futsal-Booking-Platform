<script setup>
import { computed, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, isoDate, money, time } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const tournaments = ref([])
const detail = ref(null)
const courts = ref([])
const sports = ref([])
const loading = ref(false)
const loadError = ref('')
const tab = ref('teams')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const scoring = ref(null)
const scores = ref({ home_score: 0, away_score: 0 })
const addingTeam = ref(null)
const feeFor = ref(null)
const feeAmount = ref('')
const scheduling = ref(false)
const chosenCourts = ref([])
const actionError = ref('')

const venueId = computed(() => auth.activeVenue?.venue)

async function load() {
  if (!venueId.value) return
  loading.value = true
  loadError.value = ''
  try {
    const [t, c, s] = await Promise.all([
      api(`/admin/venues/${venueId.value}/tournaments/`),
      api(`/venues/${auth.activeVenue.venue_slug}/`, { auth: false }),
      api('/sports/', { auth: false }),
    ])
    tournaments.value = t
    courts.value = c.courts.filter((x) => x.is_bookable)
    sports.value = s
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

watch(() => auth.activeVenueId, load, { immediate: true })

async function open(tournament) {
  actionError.value = ''
  detail.value = await api(`/admin/venues/${venueId.value}/tournaments/${tournament.id}/`)
  tab.value = 'teams'
}

function edit(tournament) {
  formError.value = ''
  fieldErrors.value = {}
  editing.value = tournament
    ? { ...tournament }
    : {
        id: null,
        name: '',
        sport: sports.value[0]?.id,
        format: 'knockout',
        starts_on: isoDate(),
        ends_on: '',
        registration_closes_on: '',
        entry_fee: '0',
        max_teams: 8,
        match_minutes: 60,
        rounds: 1,
        group_count: 2,
        qualifiers_per_group: 2,
        status: 'draft',
        description: '',
      }
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const t = editing.value
  const body = {
    name: t.name,
    sport: t.sport,
    format: t.format,
    status: t.status,
    description: t.description,
    starts_on: t.starts_on,
    ends_on: t.ends_on || null,
    registration_closes_on: t.registration_closes_on || null,
    entry_fee: t.entry_fee,
    max_teams: t.max_teams,
    match_minutes: t.match_minutes,
    rounds: t.format === 'knockout' ? 1 : t.rounds,
    group_count: t.group_count,
    qualifiers_per_group: t.qualifiers_per_group,
  }
  try {
    await api(
      t.id
        ? `/admin/venues/${venueId.value}/tournaments/${t.id}/`
        : `/admin/venues/${venueId.value}/tournaments/`,
      { method: t.id ? 'PATCH' : 'POST', body },
    )
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function decide(team, status) {
  actionError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/tournament-teams/${team.id}/decide/`, {
      method: 'POST',
      body: { status },
    })
    await open(detail.value)
  } catch (e) {
    actionError.value = e.message
  }
}

async function generate() {
  actionError.value = ''
  try {
    const r = await api(
      `/admin/venues/${venueId.value}/tournaments/${detail.value.id}/generate/`,
      { method: 'POST' },
    )
    detail.value = r.tournament
    tab.value = 'fixtures'
    await load()
  } catch (e) {
    actionError.value = e.message
  }
}

async function drawKnockout() {
  actionError.value = ''
  try {
    const r = await api(
      `/admin/venues/${venueId.value}/tournaments/${detail.value.id}/generate-knockout/`,
      { method: 'POST' },
    )
    detail.value = r.tournament
    tab.value = 'fixtures'
    await load()
  } catch (e) {
    actionError.value = e.message
  }
}

async function runSchedule() {
  actionError.value = ''
  try {
    const r = await api(
      `/admin/venues/${venueId.value}/tournaments/${detail.value.id}/schedule/`,
      { method: 'POST', body: { courts: chosenCourts.value } },
    )
    detail.value = r.tournament
    scheduling.value = false
    if (r.unplaced) {
      actionError.value = `${r.unplaced} matches did not fit in the tournament's dates.`
    }
  } catch (e) {
    actionError.value = e.message
  }
}

function openScore(match) {
  scoring.value = match
  scores.value = {
    home_score: match.home_score ?? 0,
    away_score: match.away_score ?? 0,
  }
  actionError.value = ''
}

async function saveScore() {
  actionError.value = ''
  try {
    await api(
      `/admin/venues/${venueId.value}/tournament-matches/${scoring.value.id}/result/`,
      { method: 'POST', body: scores.value },
    )
    scoring.value = null
    await open(detail.value)
  } catch (e) {
    actionError.value = e.message
  }
}

async function addTeam() {
  actionError.value = ''
  try {
    await api(`/admin/venues/${venueId.value}/tournament-teams/`, {
      method: 'POST',
      body: { tournament: detail.value.id, ...addingTeam.value },
    })
    addingTeam.value = null
    await open(detail.value)
  } catch (e) {
    actionError.value = e.message
  }
}

async function recordFee() {
  actionError.value = ''
  try {
    await api(
      `/admin/venues/${venueId.value}/tournament-teams/${feeFor.value.id}/record-fee/`,
      { method: 'POST', body: { amount: feeAmount.value } },
    )
    feeFor.value = null
    await open(detail.value)
  } catch (e) {
    actionError.value = e.message
  }
}

const pending = computed(() =>
  (detail.value?.teams ?? []).filter((t) => t.status === 'pending'),
)
const accepted = computed(() =>
  (detail.value?.teams ?? []).filter((t) => t.status === 'accepted'),
)
const rounds = computed(() => {
  const grouped = {}
  for (const m of detail.value?.matches ?? []) {
    ;(grouped[m.round_number] ??= []).push(m)
  }
  return Object.entries(grouped).map(([n, matches]) => ({ round: Number(n), matches }))
})

function roundLabel(n) {
  if (detail.value?.format === 'league') return `Matchday ${n}`
  // In the groups format the matchdays come first, then the bracket carries on
  // from there, so which one a round is depends on whether it has groups in it.
  const matches = (detail.value?.matches ?? []).filter((m) => m.round_number === n)
  if (matches.some((m) => m.group)) return `Matchday ${n}`

  const bracket = (detail.value?.matches ?? []).filter((m) => !m.group)
  const total = Math.max(...bracket.map((m) => m.round_number))
  if (n === total) return 'Final'
  if (n === total - 1) return 'Semi-finals'
  if (n === total - 2) return 'Quarter-finals'
  return `Round ${n}`
}

// A knockout tie must produce a winner; a group match may be drawn.
const scoringIsKnockout = computed(
  () =>
    !!scoring.value &&
    !scoring.value.group &&
    (detail.value?.format === 'knockout' || detail.value?.format === 'groups'),
)
</script>

<template>
  <section>
    <header class="bar">
      <div>
        <h1>Tournaments</h1>
        <p class="sub">{{ auth.activeVenue?.venue_name }}</p>
      </div>
      <AppButton @click="edit(null)">New tournament</AppButton>
    </header>

    <p v-if="loadError" class="alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="skeleton" role="status" aria-label="Loading" />

    <p v-else-if="!tournaments.length" class="empty">
      No tournaments yet. Create one to take entries and generate fixtures.
    </p>

    <ul v-else class="list">
      <li v-for="t in tournaments" :key="t.id" :class="{ on: detail?.id === t.id }">
        <button type="button" class="row" @click="open(t)">
          <span class="name">
            {{ t.name }}
            <span class="tag">{{ t.format }}</span>
            <span class="tag" :class="t.status">{{ t.status }}</span>
          </span>
          <span class="meta">
            {{ day(`${t.starts_on}T12:00:00`) }} &middot; {{ t.team_count }}/{{ t.max_teams }}
            teams
            <template v-if="Number(t.entry_fee)"> &middot; {{ money(t.entry_fee) }} entry</template>
          </span>
        </button>
        <AppButton variant="ghost" @click="edit(t)">Edit</AppButton>
      </li>
    </ul>

    <!-- Detail -->
    <section v-if="detail" class="detail">
      <header>
        <div>
          <h2>{{ detail.name }}</h2>
          <p class="sub">
            {{ detail.format }} &middot; {{ accepted.length }} teams &middot;
            {{ money(detail.fee_collected) }} of {{ money(detail.fee_expected) }} collected
            <template v-if="detail.winner">
              &middot; won by <strong>{{ detail.winner.name }}</strong>
            </template>
          </p>
        </div>
        <div class="actions">
          <AppButton variant="secondary" @click="generate">
            <template v-if="detail.format === 'groups'">
              {{ detail.groups.length ? 'Redraw groups' : 'Draw groups' }}
            </template>
            <template v-else>
              {{ detail.matches.length ? 'Regenerate fixtures' : 'Generate fixtures' }}
            </template>
          </AppButton>
          <AppButton v-if="detail.knockout_ready" @click="drawKnockout">
            Draw the knockout
          </AppButton>
          <AppButton
            v-if="detail.matches.length"
            variant="secondary"
            @click="((scheduling = true), (chosenCourts = courts.map((c) => c.id)))"
          >
            Auto-schedule
          </AppButton>
        </div>
      </header>

      <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>

      <nav class="tabs">
        <button type="button" :aria-current="tab === 'teams'" @click="tab = 'teams'">
          Teams<template v-if="pending.length"> ({{ pending.length }} waiting)</template>
        </button>
        <button type="button" :aria-current="tab === 'fixtures'" @click="tab = 'fixtures'">
          Fixtures
        </button>
        <button
          v-if="detail.format === 'league'"
          type="button"
          :aria-current="tab === 'table'"
          @click="tab = 'table'"
        >
          Table
        </button>
        <button
          v-if="detail.format === 'groups' && detail.groups.length"
          type="button"
          :aria-current="tab === 'groups'"
          @click="tab = 'groups'"
        >
          Groups
        </button>
      </nav>

      <!-- Teams -->
      <template v-if="tab === 'teams'">
        <div class="bar">
          <p class="sub grow">
            Public entries wait for your approval. Teams entered here are accepted straight away.
          </p>
          <AppButton
            variant="secondary"
            @click="addingTeam = { name: '', captain_name: '', captain_phone: '' }"
          >
            Add a team
          </AppButton>
        </div>

        <table>
          <thead>
            <tr>
              <th scope="col">Team</th>
              <th scope="col">Captain</th>
              <th scope="col" class="num">Fee</th>
              <th scope="col" class="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in detail.teams" :key="t.id">
              <th scope="row">
                {{ t.name }}
                <span class="tag" :class="t.status">{{ t.status }}</span>
                <span v-if="t.group_name" class="tag">Group {{ t.group_name }}</span>
              </th>
              <td>
                {{ t.captain_name }}
                <p class="meta mono">{{ t.captain_phone }}</p>
              </td>
              <td class="num mono">
                {{ money(t.amount_paid) }}
                <p v-if="Number(t.fee_outstanding)" class="meta owed">
                  {{ money(t.fee_outstanding) }} owed
                </p>
              </td>
              <td class="act">
                <template v-if="t.status === 'pending'">
                  <AppButton variant="secondary" @click="decide(t, 'accepted')">
                    Accept
                  </AppButton>
                  <AppButton variant="ghost" @click="decide(t, 'rejected')">Reject</AppButton>
                </template>
                <AppButton
                  v-else-if="t.status === 'accepted' && Number(t.fee_outstanding)"
                  variant="ghost"
                  @click="((feeFor = t), (feeAmount = String(t.fee_outstanding)))"
                >
                  Take fee
                </AppButton>
              </td>
            </tr>
          </tbody>
        </table>
      </template>

      <!-- Fixtures -->
      <template v-else-if="tab === 'fixtures'">
        <p v-if="!detail.matches.length" class="empty">
          No fixtures yet. Generate them once your teams are accepted.
        </p>
        <div v-else class="rounds">
          <article v-for="r in rounds" :key="r.round">
            <h3>{{ roundLabel(r.round) }}</h3>
            <ul class="fixtures">
              <li v-for="m in r.matches" :key="m.id">
                <span v-if="m.group_name" class="tag">Group {{ m.group_name }}</span>
                <span class="teams">
                  {{ m.home_name || 'TBC' }} <span class="v">v</span>
                  {{ m.away_name || 'TBC' }}
                </span>
                <span v-if="m.is_bye" class="tag">bye</span>
                <span v-else-if="m.status === 'played'" class="score mono">
                  {{ m.home_score }} - {{ m.away_score }}
                </span>
                <span v-if="m.starts_at" class="when mono">
                  {{ day(m.starts_at) }} {{ time(m.starts_at) }} &middot; {{ m.court_name }}
                </span>
                <span v-else-if="!m.is_bye" class="meta">Not scheduled</span>
                <AppButton
                  v-if="!m.is_bye && m.home && m.away"
                  variant="ghost"
                  @click="openScore(m)"
                >
                  {{ m.status === 'played' ? 'Edit score' : 'Score' }}
                </AppButton>
              </li>
            </ul>
          </article>
        </div>
      </template>

      <!-- Group tables -->
      <template v-else-if="tab === 'groups'">
        <p class="sub">
          The top {{ detail.qualifiers_per_group }} from each group go through. Level on
          points is separated by goal difference, then goals scored.
        </p>
        <div class="groupTables">
          <article v-for="g in detail.groups" :key="g.group">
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
                <tr
                  v-for="(row, i) in g.rows"
                  :key="row.team"
                  :class="{ through: i < g.qualify }"
                >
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
      </template>

      <!-- League table -->
      <template v-else>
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
            <tr v-for="(row, i) in detail.table" :key="row.team">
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
      </template>
    </section>

    <!-- Dialogs -->
    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit tournament' : 'New tournament'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.name"
          label="Name"
          placeholder="Dashain Cup"
          :error="fieldErrors.name?.[0] || ''"
          required
        />
        <label class="select">
          <span>Format</span>
          <select v-model="editing.format">
            <option value="knockout">Knockout</option>
            <option value="league">League</option>
            <option value="groups">Groups, then knockout</option>
          </select>
        </label>
        <label class="select">
          <span>Sport</span>
          <select v-model="editing.sport">
            <option v-for="s in sports" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select>
        </label>
        <label class="select">
          <span>Status</span>
          <select v-model="editing.status">
            <option value="draft">Draft, hidden from players</option>
            <option value="open">Open for entries</option>
            <option value="closed">Entries closed</option>
            <option value="running">Running</option>
            <option value="finished">Finished</option>
          </select>
        </label>
        <div class="two">
          <AppField
            v-model="editing.starts_on"
            label="Starts"
            type="date"
            :error="fieldErrors.starts_on?.[0] || ''"
            required
          />
          <AppField
            v-model="editing.ends_on"
            label="Ends"
            type="date"
            :error="fieldErrors.ends_on?.[0] || ''"
          />
        </div>
        <AppField
          v-model="editing.registration_closes_on"
          label="Entries close"
          type="date"
          :error="fieldErrors.registration_closes_on?.[0] || ''"
        />
        <div class="two">
          <AppField v-model="editing.entry_fee" label="Entry fee" type="number" min="0" />
          <AppField
            v-model.number="editing.max_teams"
            label="Max teams"
            type="number"
            min="2"
            :error="fieldErrors.max_teams?.[0] || ''"
          />
        </div>
        <div class="two">
          <AppField
            v-model.number="editing.match_minutes"
            label="Match length"
            type="number"
            min="15"
            step="15"
          />
          <AppField
            v-if="editing.format !== 'knockout'"
            v-model.number="editing.rounds"
            label="Times each pair meets"
            type="number"
            min="1"
            max="4"
          />
        </div>
        <template v-if="editing.format === 'groups'">
          <div class="two">
            <AppField
              v-model.number="editing.group_count"
              label="Groups"
              type="number"
              min="2"
              max="26"
              :error="fieldErrors.group_count?.[0] || ''"
            />
            <AppField
              v-model.number="editing.qualifiers_per_group"
              label="Qualify per group"
              type="number"
              min="1"
              :error="fieldErrors.qualifiers_per_group?.[0] || ''"
            />
          </div>
          <p class="meta">
            Teams are drawn at random into {{ editing.group_count }} groups. The top
            {{ editing.qualifiers_per_group }} from each go into a knockout you draw once
            the groups are decided.
          </p>
        </template>
        <AppField v-model="editing.description" label="Description" />

        <p v-if="formError" class="alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>

    <AppDialog
      :open="scheduling"
      title="Auto-schedule fixtures"
      @update:open="(v) => (scheduling = v)"
    >
      <p class="detailText">
        Unscheduled matches are laid onto the first free slots on these courts, from the
        start date. Anything already booked is worked around, and you can move matches
        afterwards.
      </p>
      <div class="checks">
        <label v-for="c in courts" :key="c.id">
          <input v-model="chosenCourts" type="checkbox" :value="c.id" />
          <span>{{ c.name }}</span>
        </label>
      </div>
      <AppButton :disabled="!chosenCourts.length" @click="runSchedule">
        Schedule onto {{ chosenCourts.length }} court{{ chosenCourts.length === 1 ? '' : 's' }}
      </AppButton>
    </AppDialog>

    <AppDialog :open="!!scoring" title="Result" @update:open="(v) => !v && (scoring = null)">
      <form v-if="scoring" novalidate @submit.prevent="saveScore">
        <p class="detailText">{{ scoring.home_name }} v {{ scoring.away_name }}</p>
        <div class="two">
          <AppField
            v-model.number="scores.home_score"
            :label="scoring.home_name"
            type="number"
            min="0"
            required
          />
          <AppField
            v-model.number="scores.away_score"
            :label="scoring.away_name"
            type="number"
            min="0"
            required
          />
        </div>
        <p v-if="scoringIsKnockout" class="meta">
          A knockout cannot be drawn. Record the shootout result as the score.
        </p>
        <AppButton type="submit">Save result</AppButton>
      </form>
    </AppDialog>

    <AppDialog
      :open="!!addingTeam"
      title="Add a team"
      @update:open="(v) => !v && (addingTeam = null)"
    >
      <form v-if="addingTeam" novalidate @submit.prevent="addTeam">
        <AppField v-model="addingTeam.name" label="Team name" required />
        <AppField v-model="addingTeam.captain_name" label="Captain" required />
        <AppField
          v-model="addingTeam.captain_phone"
          label="Captain's mobile"
          type="tel"
          inputmode="numeric"
          required
        />
        <AppButton type="submit">Add team</AppButton>
      </form>
    </AppDialog>

    <AppDialog :open="!!feeFor" title="Take entry fee" @update:open="(v) => !v && (feeFor = null)">
      <form v-if="feeFor" novalidate @submit.prevent="recordFee">
        <p class="detailText">
          {{ feeFor.name }} owes {{ money(feeFor.fee_outstanding) }}.
        </p>
        <AppField v-model="feeAmount" label="Amount received" type="number" min="1" required />
        <AppButton type="submit">Record</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  margin-bottom: 18px;
}

.bar > div:first-child,
.grow {
  margin-right: auto;
}

h1 {
  margin: 0;
  font-size: 22px;
  letter-spacing: -0.02em;
}

h2 {
  margin: 0;
  font-size: 17px;
  letter-spacing: -0.02em;
}

h3 {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-2);
}

.sub,
.meta {
  margin: 2px 0 0;
  font-size: 13px;
  color: var(--ink-2);
}

.list {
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

.list li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 12px 4px 0;
  background: var(--surface);
}

.list li.on {
  background: var(--brand-soft);
}

.row {
  flex: 1;
  padding: 11px 14px;
  border: 0;
  background: none;
  text-align: left;
  cursor: pointer;
  font: inherit;
}

.name {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 14px;
  font-weight: 500;
}

.name .meta,
.row .meta {
  display: block;
}

.tag {
  padding: 2px 8px;
  font-size: 11.5px;
  font-weight: 500;
  border-radius: var(--r-full);
  background: var(--surface-2);
  color: var(--ink-2);
}

.tag.open,
.tag.accepted {
  background: var(--brand-soft);
  color: var(--brand);
}

.tag.pending {
  background: color-mix(in srgb, var(--accent) 14%, transparent);
  color: var(--accent);
}

.tag.rejected {
  background: var(--danger-soft);
  color: var(--danger);
}

.detail {
  margin-top: 26px;
  padding-top: 22px;
  border-top: 1px solid var(--line);
}

.detail > header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 14px;
  margin-bottom: 16px;
}

.detail > header > div:first-child {
  margin-right: auto;
}

.actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.tabs {
  display: flex;
  gap: 2px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--line);
}

.tabs button {
  padding: 8px 13px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: none;
  font-size: 13.5px;
  color: var(--ink-2);
  cursor: pointer;
}

.tabs button[aria-current='true'] {
  color: var(--ink);
  font-weight: 500;
  border-bottom-color: var(--brand);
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
  vertical-align: top;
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

.act {
  width: 1%;
  white-space: nowrap;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

.owed {
  color: var(--danger);
}

.rounds {
  display: grid;
  gap: 20px;
}

.groupTables {
  display: grid;
  gap: 20px;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  margin-top: 12px;
}

.groupTables h3 {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 600;
}

/* The qualifying places, marked the way a printed table marks them. */
.through th[scope='row'] {
  font-weight: 600;
  box-shadow: inset 3px 0 0 var(--accent);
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
  padding: 10px 14px;
  background: var(--surface);
  font-size: 14px;
  flex-wrap: wrap;
}

.teams {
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

.fixtures :deep(.btn) {
  padding: 5px 10px;
  font-size: 12.5px;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.select {
  display: grid;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

.select select {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

.checks {
  display: grid;
  gap: 8px;
  margin: 14px 0;
}

.checks label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
}

.detailText {
  margin: 0 0 4px;
  font-size: 13.5px;
  line-height: 1.6;
}

.alert {
  margin: 0 0 12px;
  padding: 9px 11px;
  font-size: 13px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--r-sm);
}

.empty {
  padding: 36px 16px;
  text-align: center;
  color: var(--ink-2);
  font-size: 14px;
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
