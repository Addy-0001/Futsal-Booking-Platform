<script setup>
import { computed, onMounted, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppField from '@/components/AppField.vue'
import { day, time } from '@/lib/format'
import { api } from '@/lib/api'
import { useAuth } from '@/stores/auth'

const auth = useAuth()

const tickets = ref([])
const openTicket = ref(null)
const loading = ref(true)
const loadError = ref('')
const filter = ref('open')

const reply = ref('')
const internal = ref(false)
const sending = ref(false)
const replyError = ref('')

const STATUSES = [
  ['open', 'Open'],
  ['pending', 'Waiting on them'],
  ['resolved', 'Resolved'],
  ['closed', 'Closed'],
]

const PRIORITY_CLASS = { urgent: 'bad', high: 'warn', normal: '', low: '' }

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    tickets.value = await api(`/tickets/?status=${filter.value}`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(filter, load)

async function open(ticket) {
  openTicket.value = await api(`/tickets/${ticket.id}/`)
  reply.value = ''
  internal.value = false
  replyError.value = ''
}

async function send() {
  if (!reply.value.trim()) return
  sending.value = true
  replyError.value = ''
  try {
    await api(`/tickets/${openTicket.value.id}/reply/`, {
      method: 'POST',
      body: { body: reply.value, is_internal: internal.value },
    })
    await open(openTicket.value)
    await load()
  } catch (e) {
    replyError.value = e.message
  } finally {
    sending.value = false
  }
}

async function update(fields) {
  await api(`/tickets/${openTicket.value.id}/`, { method: 'PATCH', body: fields })
  await open(openTicket.value)
  await load()
}

const counts = computed(() => ({
  urgent: tickets.value.filter((t) => t.priority === 'urgent').length,
  unassigned: tickets.value.filter((t) => !t.assigned_to).length,
}))
</script>

<template>
  <section>
    <h1 class="ops-h1">Support</h1>
    <p class="ops-sub">
      Grievances from venues and players.
      <template v-if="counts.urgent">
        <strong>{{ counts.urgent }} urgent.</strong>
      </template>
      <template v-if="counts.unassigned">
        {{ counts.unassigned }} unassigned.
      </template>
    </p>

    <div class="ops-bar">
      <select v-model="filter" class="ops-search grow">
        <option value="open">Open and waiting</option>
        <option v-for="[value, label] in STATUSES" :key="value" :value="value">
          {{ label }}
        </option>
      </select>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading tickets" />

    <p v-else-if="!tickets.length" class="ops-empty">Nothing in this queue.</p>

    <div v-else class="split">
      <table class="ops-table">
        <thead>
          <tr>
            <th scope="col">Subject</th>
            <th scope="col">From</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="t in tickets"
            :key="t.id"
            :class="{ on: openTicket?.id === t.id }"
            @click="open(t)"
          >
            <th scope="row">
              <button type="button" class="link">{{ t.subject }}</button>
              <span v-if="t.priority !== 'normal'" class="ops-tag" :class="PRIORITY_CLASS[t.priority]">
                {{ t.priority }}
              </span>
              <p class="ops-muted">
                {{ t.category }}
                <template v-if="t.venue_name"> &middot; {{ t.venue_name }}</template>
                &middot; {{ t.message_count }} messages
              </p>
            </th>
            <td>
              {{ t.opened_by?.name }}
              <p class="ops-muted">{{ day(t.updated_at) }}</p>
            </td>
            <td>
              <span class="ops-tag" :class="t.status === 'resolved' ? 'good' : ''">
                {{ t.status }}
              </span>
              <p v-if="t.assigned_to_name" class="ops-muted">{{ t.assigned_to_name }}</p>
            </td>
          </tr>
        </tbody>
      </table>

      <aside v-if="openTicket" class="detail">
        <header>
          <h2>{{ openTicket.subject }}</h2>
          <p class="ops-muted">
            {{ openTicket.opened_by?.name }} &middot; {{ openTicket.opened_by?.phone }}
            <template v-if="openTicket.venue_name"> &middot; {{ openTicket.venue_name }}</template>
          </p>
        </header>

        <div class="controls">
          <select :value="openTicket.status" @change="update({ status: $event.target.value })">
            <option v-for="[value, label] in STATUSES" :key="value" :value="value">
              {{ label }}
            </option>
          </select>
          <select :value="openTicket.priority" @change="update({ priority: $event.target.value })">
            <option value="low">Low</option>
            <option value="normal">Normal</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
          <AppButton
            v-if="openTicket.assigned_to !== auth.user.id"
            variant="secondary"
            @click="update({ assigned_to: auth.user.id })"
          >
            Assign to me
          </AppButton>
        </div>

        <ol class="thread">
          <li v-for="m in openTicket.messages" :key="m.id" :class="{ note: m.is_internal }">
            <p class="who">
              {{ m.author?.name || 'Someone' }}
              <span v-if="m.is_internal" class="ops-tag warn">internal note</span>
              <span class="ops-muted">{{ day(m.created_at) }} {{ time(m.created_at) }}</span>
            </p>
            <p class="body">{{ m.body }}</p>
          </li>
        </ol>

        <form novalidate @submit.prevent="send">
          <AppField v-model="reply" label="Reply" placeholder="Write a reply" />
          <label class="check">
            <input v-model="internal" type="checkbox" />
            <span>Internal note, not shown to them</span>
          </label>
          <p v-if="replyError" class="ops-alert" role="alert">{{ replyError }}</p>
          <AppButton type="submit" :loading="sending">
            {{ internal ? 'Add note' : 'Send reply' }}
          </AppButton>
        </form>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.split {
  display: grid;
  gap: 16px;
  align-items: start;
}

@media (min-width: 1000px) {
  .split {
    grid-template-columns: 1fr 380px;
  }
}

tbody tr {
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

tbody tr.on {
  background: var(--brand-soft);
}

@media (hover: hover) and (pointer: fine) {
  tbody tr:hover {
    background: var(--surface-2);
  }
}

.link {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  font-weight: 500;
  color: var(--ink);
  text-align: left;
  cursor: pointer;
}

.ops-table p {
  margin: 3px 0 0;
}

.detail {
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
  position: sticky;
  top: 16px;
}

.detail h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}

.detail header p {
  margin: 3px 0 0;
}

.controls {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 14px 0;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--line);
}

.controls select {
  padding: 7px 9px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-size: 13px;
}

.thread {
  margin: 0 0 16px;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 12px;
  max-height: 340px;
  overflow-y: auto;
}

.thread li {
  padding: 10px 12px;
  border-radius: var(--r-sm);
  background: var(--surface-2);
}

.thread li.note {
  background: color-mix(in srgb, var(--accent) 10%, transparent);
}

.who {
  margin: 0 0 4px;
  font-size: 12.5px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.body {
  margin: 0;
  font-size: 13.5px;
  white-space: pre-wrap;
}

form {
  display: grid;
  gap: 10px;
}

form :deep(.btn) {
  width: 100%;
}

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--ink-2);
}
</style>
