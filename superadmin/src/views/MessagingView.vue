<script setup>
import { computed, onMounted, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import { day, time } from '@/lib/format'
import { api } from '@/lib/api'

const tab = ref('log')

const templates = ref([])
const log = ref([])
const loading = ref(true)
const loadError = ref('')

const statusFilter = ref('')
const phoneFilter = ref('')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')

const STATUSES = [
  ['', 'Everything'],
  ['pending', 'Waiting to send'],
  ['sent', 'Sent'],
  ['failed', 'Failed'],
  ['cancelled', 'Cancelled'],
]

const STATUS_CLASS = { sent: 'good', failed: 'bad', cancelled: '', pending: 'warn' }

let timer
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const params = new URLSearchParams()
    if (statusFilter.value) params.set('status', statusFilter.value)
    if (phoneFilter.value) params.set('phone', phoneFilter.value)

    const [t, l] = await Promise.all([
      api('/platform/templates/'),
      api(`/platform/notifications/?${params}`),
    ])
    templates.value = t
    log.value = l
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(statusFilter, load)
watch(phoneFilter, () => {
  clearTimeout(timer)
  timer = setTimeout(load, 250)
})

const failed = computed(() => log.value.filter((n) => n.status === 'failed').length)

function edit(template) {
  editing.value = { ...template }
  formError.value = ''
}

async function save() {
  saving.value = true
  formError.value = ''
  try {
    await api(`/platform/templates/${editing.value.id}/`, {
      method: 'PATCH',
      body: { body: editing.value.body, is_active: editing.value.is_active },
    })
    editing.value = null
    await load()
  } catch (e) {
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

/** Drop a placeholder in at the end, so nobody has to remember the spelling. */
function insert(placeholder) {
  editing.value.body += `{${placeholder}}`
}

async function resend(notification) {
  await api(`/platform/notifications/${notification.id}/resend/`, { method: 'POST' })
  await load()
}
</script>

<template>
  <section>
    <h1 class="ops-h1">Messaging</h1>
    <p class="ops-sub">
      Every text the platform sends, and the wording it sends them with.
      <template v-if="failed">
        <strong>{{ failed }} failed.</strong>
      </template>
    </p>

    <nav class="tabs">
      <button type="button" :aria-current="tab === 'log'" @click="tab = 'log'">
        Delivery log
      </button>
      <button type="button" :aria-current="tab === 'templates'" @click="tab = 'templates'">
        Templates
      </button>
    </nav>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading" />

    <template v-else-if="tab === 'log'">
      <div class="ops-bar">
        <input
          v-model="phoneFilter"
          class="ops-search grow"
          type="search"
          placeholder="Phone number"
        />
        <select v-model="statusFilter" class="ops-search">
          <option v-for="[value, label] in STATUSES" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
      </div>

      <p v-if="!log.length" class="ops-empty">Nothing matches that.</p>
      <table v-else class="ops-table">
        <thead>
          <tr>
            <th scope="col">When</th>
            <th scope="col">To</th>
            <th scope="col">Message</th>
            <th scope="col">Status</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="n in log" :key="n.id">
            <th scope="row">
              <span class="mono">{{ time(n.created_at) }}</span>
              <p class="ops-muted">{{ day(n.created_at) }}</p>
            </th>
            <td class="mono">
              {{ n.to_phone }}
              <p v-if="n.venue_name" class="ops-muted">{{ n.venue_name }}</p>
            </td>
            <td class="body">
              {{ n.body }}
              <p class="ops-muted">{{ n.event_label }}</p>
            </td>
            <td>
              <span class="ops-tag" :class="STATUS_CLASS[n.status]">{{ n.status }}</span>
              <p v-if="n.scheduled_for && n.status === 'pending'" class="ops-muted mono">
                {{ day(n.scheduled_for) }} {{ time(n.scheduled_for) }}
              </p>
              <p v-if="n.error" class="ops-muted err">{{ n.error }}</p>
            </td>
            <td class="act">
              <AppButton
                v-if="n.status === 'failed'"
                variant="secondary"
                @click="resend(n)"
              >
                Resend
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <template v-else>
      <p class="ops-sub">
        Edited here, live immediately. No deploy needed to fix a typo.
      </p>
      <table class="ops-table">
        <thead>
          <tr>
            <th scope="col">Event</th>
            <th scope="col">Message</th>
            <th scope="col" class="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in templates" :key="t.id">
            <th scope="row">
              {{ t.event_label }}
              <span v-if="!t.is_active" class="ops-tag bad">off</span>
              <p class="ops-muted mono">{{ t.event }}</p>
            </th>
            <td class="body">
              {{ t.body }}
              <p v-if="t.updated_by_name" class="ops-muted">
                edited by {{ t.updated_by_name }}
              </p>
            </td>
            <td class="act">
              <AppButton variant="secondary" @click="edit(t)">Edit</AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <AppDialog
      :open="!!editing"
      :title="editing?.event_label || 'Template'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <label class="field">
          <span>Message</span>
          <textarea v-model="editing.body" rows="4" />
        </label>

        <div class="chips">
          <span class="ops-muted">Insert:</span>
          <button
            v-for="p in editing.placeholders"
            :key="p"
            type="button"
            @click="insert(p)"
          >
            {{ p }}
          </button>
        </div>

        <label class="check">
          <input v-model="editing.is_active" type="checkbox" />
          <span>Send this message</span>
        </label>

        <p v-if="formError" class="ops-alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save wording</AppButton>
      </form>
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

.body {
  max-width: 420px;
  font-size: 13.5px;
}

.err {
  color: var(--danger);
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

.field {
  display: grid;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

textarea {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font: inherit;
  font-weight: 400;
  resize: vertical;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}

.chips button {
  padding: 4px 9px;
  font-size: 12px;
  font-family: var(--font-mono);
  border: 1px solid var(--line);
  border-radius: var(--r-full);
  background: var(--surface);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.chips button:hover {
  background: var(--surface-2);
}

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
</style>
