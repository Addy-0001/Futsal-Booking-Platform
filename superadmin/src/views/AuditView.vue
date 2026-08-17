<script setup>
import { onMounted, ref, watch } from 'vue'

import { day, time } from '@/lib/format'
import { api } from '@/lib/api'

const events = ref([])
const loading = ref(true)
const loadError = ref('')
const actionFilter = ref('')

const ACTIONS = [
  ['', 'Everything'],
  ['user.', 'People'],
  ['venue.', 'Venues'],
  ['membership.', 'Staff roles'],
  ['ticket.', 'Tickets'],
  ['user.impersonate', 'Impersonation'],
]

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const params = new URLSearchParams()
    if (actionFilter.value) params.set('action', actionFilter.value)
    events.value = await api(`/platform/audit/?${params}`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(actionFilter, load)

const show = (v) => (v === null || v === undefined || v === '' ? '—' : String(v))
</script>

<template>
  <section>
    <h1 class="ops-h1">Activity</h1>
    <p class="ops-sub">
      Every change an operator made, and what it changed. Append-only, so nothing here
      can be edited or removed.
    </p>

    <div class="ops-bar">
      <select v-model="actionFilter" class="ops-search grow">
        <option v-for="[value, label] in ACTIONS" :key="value" :value="value">
          {{ label }}
        </option>
      </select>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading activity" />

    <p v-else-if="!events.length" class="ops-empty">Nothing recorded yet.</p>

    <ol v-else class="log">
      <li v-for="e in events" :key="e.id">
        <div class="when">
          <span class="mono">{{ time(e.created_at) }}</span>
          <span class="ops-muted">{{ day(e.created_at) }}</span>
        </div>

        <div class="what">
          <p class="line">
            <strong>{{ e.actor?.name || 'Someone' }}</strong>
            <span class="ops-tag" :class="e.action.includes('delete') || e.action.includes('suspend') ? 'bad' : ''">
              {{ e.action }}
            </span>
            <span v-if="e.venue_name" class="ops-muted">at {{ e.venue_name }}</span>
          </p>

          <p v-if="e.on_behalf_of" class="impersonated">
            Acting as {{ e.actor?.name }}, authorised by
            <strong>{{ e.on_behalf_of.name }}</strong>
          </p>

          <p class="summary">{{ e.summary || e.target_label }}</p>

          <table v-if="e.changes.length" class="changes">
            <tbody>
              <tr v-for="c in e.changes" :key="c.field">
                <th scope="row">{{ c.field }}</th>
                <td class="from">{{ show(c.from) }}</td>
                <td class="arrow" aria-hidden="true">&rarr;</td>
                <td class="to">{{ show(c.to) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <span class="ip mono ops-muted">{{ e.ip || '' }}</span>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.log {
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

.log li {
  display: flex;
  gap: 16px;
  padding: 12px 14px;
  background: var(--surface);
}

.when {
  flex-shrink: 0;
  width: 92px;
  display: grid;
  gap: 1px;
  font-size: 13px;
}

.what {
  flex: 1;
  min-width: 0;
}

.line {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 14px;
}

.impersonated {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--accent);
}

.summary {
  margin: 3px 0 0;
  font-size: 13px;
  color: var(--ink-2);
}

.changes {
  margin-top: 8px;
  border-collapse: collapse;
  font-size: 12.5px;
}

.changes th,
.changes td {
  padding: 2px 8px 2px 0;
  text-align: left;
  font-weight: 400;
}

.changes th {
  color: var(--ink-2);
}

.from {
  color: var(--ink-2);
  text-decoration: line-through;
}

.arrow {
  color: var(--ink-2);
}

.to {
  font-weight: 500;
}

.ip {
  flex-shrink: 0;
  font-size: 12px;
}
</style>
