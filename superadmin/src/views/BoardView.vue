<script setup>
import { computed, onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day, time } from '@/lib/format'
import { api } from '@/lib/api'

const listings = ref([])
const agents = ref([])
const loading = ref(true)
const loadError = ref('')
const tab = ref('games')

const takingDown = ref(null)
const reason = ref('')
const busy = ref(false)

const STATUS_CLASS = { open: 'good', full: 'warn', closed: 'bad', expired: '' }

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [g, a] = await Promise.all([
      api('/platform/games/'),
      api('/free-agents/?all=true'),
    ])
    listings.value = g
    agents.value = a
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function takedown() {
  busy.value = true
  try {
    await api(`/platform/games/${takingDown.value.id}/takedown/`, {
      method: 'POST',
      body: { reason: reason.value },
    })
    takingDown.value = null
    reason.value = ''
    await load()
  } finally {
    busy.value = false
  }
}

const live = computed(() => listings.value.filter((l) => l.status === 'open').length)
</script>

<template>
  <section>
    <h1 class="ops-h1">Player board</h1>
    <p class="ops-sub">
      Games players posted looking for others, and players advertising themselves.
      {{ live }} open right now. These posts reserve no court.
    </p>

    <nav class="tabs">
      <button type="button" :aria-current="tab === 'games'" @click="tab = 'games'">
        Games
      </button>
      <button type="button" :aria-current="tab === 'agents'" @click="tab = 'agents'">
        Free agents
      </button>
    </nav>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <template v-else-if="tab === 'games'">
      <p v-if="!listings.length" class="ops-empty">Nothing posted yet.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">Post</th>
            <th scope="col">Host</th>
            <th scope="col">Where</th>
            <th scope="col">When</th>
            <th scope="col">Status</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in listings" :key="l.id">
            <th scope="row">
              {{ l.title }}
              <p class="ops-muted">
                {{ l.sport_name }} &middot; {{ l.spots_taken }}/{{ l.spots_needed }} &middot;
                {{ l.join_policy }}
              </p>
            </th>
            <td>
              {{ l.host_name }}
              <p class="ops-muted mono">{{ l.host_phone }}</p>
            </td>
            <td>{{ l.where }}</td>
            <td class="mono">
              {{ day(l.starts_at) }}
              <p class="ops-muted">{{ time(l.starts_at) }}</p>
            </td>
            <td>
              <span class="ops-tag" :class="STATUS_CLASS[l.status]">{{ l.status }}</span>
            </td>
            <td class="act">
              <AppButton
                v-if="['open', 'full'].includes(l.status)"
                variant="secondary"
                @click="takingDown = l"
              >
                Take down
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <template v-else>
      <p v-if="!agents.length" class="ops-empty">Nobody listed.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">Player</th>
            <th scope="col">Areas</th>
            <th scope="col">Available</th>
            <th scope="col">Level</th>
            <th scope="col">Showing</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="a in agents" :key="a.id">
            <th scope="row">
              {{ a.player_name }}
              <p class="ops-muted mono">{{ a.player_phone }}</p>
            </th>
            <td>{{ a.areas }}</td>
            <td>{{ a.availability }}</td>
            <td>{{ a.level }}</td>
            <td>
              <span class="ops-tag" :class="a.is_active ? 'good' : ''">
                {{ a.is_active ? 'yes' : 'hidden' }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <AppDialog
      :open="!!takingDown"
      title="Take this post down"
      @update:open="(v) => !v && (takingDown = null)"
    >
      <template v-if="takingDown">
        <p class="detail">
          "{{ takingDown.title }}" by {{ takingDown.host_name }} will be closed. Anyone
          already on it keeps their place; it just stops accepting players and disappears
          from the board.
        </p>
        <form novalidate @submit.prevent="takedown">
          <AppField
            v-model="reason"
            label="Reason"
            placeholder="Abusive wording"
            hint="Recorded in the activity log."
          />
          <AppButton type="submit" :loading="busy">Take down</AppButton>
        </form>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.tabs {
  display: flex;
  gap: 2px;
  margin-bottom: 18px;
  border-bottom: 1px solid var(--line);
}

.tabs button {
  padding: 9px 14px;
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

.ops-table p {
  margin: 3px 0 0;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.detail {
  margin: 0 0 14px;
  font-size: 13.5px;
  line-height: 1.6;
}
</style>
