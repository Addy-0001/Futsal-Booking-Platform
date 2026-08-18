<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import { day, money } from '@/lib/format'
import { api } from '@/lib/api'

const router = useRouter()

const tournaments = ref([])
const loading = ref(true)
const loadError = ref('')

const FORMAT_LABELS = {
  knockout: 'knockout',
  league: 'league',
  groups: 'groups then knockout',
}

const STATUS_CLASS = {
  open: 'good',
  running: 'warn',
  finished: '',
  cancelled: 'bad',
  draft: '',
  closed: '',
}

onMounted(async () => {
  try {
    // Every venue's tournaments, gathered venue by venue: the public endpoint
    // hides drafts, and an operator needs to see those too.
    const venues = await api('/platform/venues/')
    const lists = await Promise.all(
      venues.map((v) =>
        api(`/admin/venues/${v.id}/tournaments/`).then((rows) =>
          rows.map((r) => ({ ...r, venue_id: v.id })),
        ),
      ),
    )
    tournaments.value = lists.flat().sort((a, b) => b.starts_on.localeCompare(a.starts_on))
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
})

const totals = computed(() => ({
  running: tournaments.value.filter((t) => ['open', 'running'].includes(t.status)).length,
  teams: tournaments.value.reduce((n, t) => n + t.team_count, 0),
  fees: tournaments.value.reduce((n, t) => n + Number(t.entry_fee) * t.team_count, 0),
}))
</script>

<template>
  <section>
    <h1 class="ops-h1">Tournaments</h1>
    <p class="ops-sub">
      Every competition across the platform, drafts included. Entry fees are the venue's
      own money; the platform takes no commission on them.
    </p>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <template v-else>
      <dl class="totals">
        <div>
          <dt>Live</dt>
          <dd class="mono">{{ totals.running }}</dd>
        </div>
        <div>
          <dt>Teams entered</dt>
          <dd class="mono">{{ totals.teams }}</dd>
        </div>
        <div>
          <dt>Entry fee value</dt>
          <dd class="mono">{{ money(totals.fees) }}</dd>
        </div>
      </dl>

      <p v-if="!tournaments.length" class="ops-empty">No tournaments yet.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">Tournament</th>
            <th scope="col">Venue</th>
            <th scope="col">Starts</th>
            <th scope="col" class="num">Teams</th>
            <th scope="col" class="num">Entry</th>
            <th scope="col">Status</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in tournaments" :key="t.id">
            <th scope="row">
              {{ t.name }}
              <p class="ops-muted">
                {{ FORMAT_LABELS[t.format] ?? t.format }}
                <template v-if="t.format === 'groups'">
                  ({{ t.group_count }} groups, top {{ t.qualifiers_per_group }})
                </template>
                &middot; {{ t.sport_name }}
              </p>
            </th>
            <td>{{ t.venue_name }}</td>
            <td class="mono">{{ day(`${t.starts_on}T12:00:00`) }}</td>
            <td class="num mono">{{ t.team_count }}/{{ t.max_teams }}</td>
            <td class="num mono">{{ money(t.entry_fee) }}</td>
            <td>
              <span class="ops-tag" :class="STATUS_CLASS[t.status]">{{ t.status }}</span>
            </td>
            <td class="act">
              <AppButton variant="secondary" @click="router.push(`/venues/${t.venue_id}`)">
                Venue
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

<style scoped>
.totals {
  margin: 0 0 18px;
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

.totals > div {
  padding: 13px 16px;
  background: var(--surface);
}

dt {
  font-size: 12.5px;
  color: var(--ink-2);
}

dd {
  margin: 4px 0 0;
  font-size: 20px;
  font-weight: 600;
  letter-spacing: -0.02em;
}

.ops-table p {
  margin: 3px 0 0;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}
</style>
