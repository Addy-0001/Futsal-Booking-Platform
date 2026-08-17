<script setup>
import { onMounted, ref, watch } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { day } from '@/lib/format'
import { api } from '@/lib/api'

const users = ref([])
const loading = ref(true)
const loadError = ref('')
const q = ref('')
const role = ref('')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

const resetting = ref(null)
const newPassword = ref('')
const resetError = ref('')

const ROLES = [
  ['', 'Every role'],
  ['player', 'Player'],
  ['support', 'Platform support'],
  ['admin', 'Platform admin'],
]

let timer
async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const params = new URLSearchParams()
    if (q.value) params.set('q', q.value)
    if (role.value) params.set('role', role.value)
    users.value = await api(`/platform/users/?${params}`)
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)
// Debounce so typing a name is not one request per keystroke.
watch(q, () => {
  clearTimeout(timer)
  timer = setTimeout(load, 250)
})
watch(role, load)

function edit(user) {
  formError.value = ''
  fieldErrors.value = {}
  editing.value = user
    ? { ...user }
    : { id: null, phone: '', full_name: '', email: '', platform_role: 'player' }
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const u = editing.value
  try {
    if (u.id) {
      await api(`/platform/users/${u.id}/`, {
        method: 'PATCH',
        body: {
          full_name: u.full_name,
          email: u.email,
          platform_role: u.platform_role,
          is_active: u.is_active,
          phone_verified: u.phone_verified,
        },
      })
    } else {
      await api('/platform/users/', {
        method: 'POST',
        body: {
          phone: u.phone,
          full_name: u.full_name,
          email: u.email,
          platform_role: u.platform_role,
        },
      })
    }
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function deactivate(user) {
  await api(`/platform/users/${user.id}/`, { method: 'DELETE' })
  await load()
}

async function reactivate(user) {
  await api(`/platform/users/${user.id}/`, { method: 'PATCH', body: { is_active: true } })
  await load()
}

function openReset(user) {
  resetting.value = user
  newPassword.value = ''
  resetError.value = ''
}

async function submitReset() {
  resetError.value = ''
  try {
    await api(`/platform/users/${resetting.value.id}/set-password/`, {
      method: 'POST',
      body: { password: newPassword.value },
    })
    resetting.value = null
  } catch (e) {
    resetError.value = e.message
  }
}
</script>

<template>
  <section>
    <h1 class="ops-h1">People</h1>
    <p class="ops-sub">Every account on the platform: players, venue staff, and operators.</p>

    <div class="ops-bar">
      <input v-model="q" class="ops-search grow" type="search" placeholder="Name, phone, email" />
      <select v-model="role" class="ops-search">
        <option v-for="[value, label] in ROLES" :key="value" :value="value">{{ label }}</option>
      </select>
      <AppButton @click="edit(null)">Add person</AppButton>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading people" />

    <p v-else-if="!users.length" class="ops-empty">Nobody matches that.</p>

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Name</th>
          <th scope="col">Phone</th>
          <th scope="col">Role</th>
          <th scope="col">Venues</th>
          <th scope="col" class="num">Bookings</th>
          <th scope="col">Joined</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="u in users" :key="u.id">
          <th scope="row">
            {{ u.full_name || '—' }}
            <span v-if="!u.is_active" class="ops-tag bad">deactivated</span>
          </th>
          <td class="mono">
            {{ u.phone }}
            <span v-if="!u.phone_verified" class="ops-tag">unverified</span>
          </td>
          <td>
            <span class="ops-tag" :class="{ warn: u.platform_role !== 'player' }">
              {{ u.platform_role }}
            </span>
          </td>
          <td>
            <span v-if="!u.memberships.length" class="ops-muted">—</span>
            <span v-for="m in u.memberships" v-else :key="m.id" class="venue">
              {{ m.venue_name }} <span class="ops-muted">{{ m.role }}</span>
            </span>
          </td>
          <td class="num mono">{{ u.booking_count }}</td>
          <td class="ops-muted">{{ day(u.date_joined) }}</td>
          <td class="act">
            <AppButton variant="secondary" @click="edit(u)">Edit</AppButton>
            <AppButton variant="ghost" @click="openReset(u)">Password</AppButton>
            <AppButton v-if="u.is_active" variant="ghost" @click="deactivate(u)">
              Deactivate
            </AppButton>
            <AppButton v-else variant="ghost" @click="reactivate(u)">Restore</AppButton>
          </td>
        </tr>
      </tbody>
    </table>

    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit person' : 'Add person'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-if="!editing.id"
          v-model="editing.phone"
          label="Mobile number"
          type="tel"
          inputmode="numeric"
          placeholder="98XXXXXXXX"
          hint="Nepali mobile. This is how they sign in."
          :error="fieldErrors.phone?.[0] || ''"
          required
        />
        <p v-else class="fixed mono">{{ editing.phone }}</p>

        <AppField
          v-model="editing.full_name"
          label="Full name"
          :error="fieldErrors.full_name?.[0] || ''"
        />
        <AppField
          v-model="editing.email"
          label="Email"
          type="email"
          :error="fieldErrors.email?.[0] || ''"
        />

        <label class="select">
          <span>Platform role</span>
          <select v-model="editing.platform_role">
            <option value="player">Player</option>
            <option value="support">Platform support</option>
            <option value="admin">Platform admin</option>
          </select>
          <small>
            Support can work tickets. Admin can do everything, including revenue and
            impersonation.
          </small>
        </label>

        <label v-if="editing.id" class="check">
          <input v-model="editing.phone_verified" type="checkbox" />
          <span>Number verified</span>
        </label>

        <p v-if="formError" class="ops-alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save</AppButton>
      </form>
    </AppDialog>

    <AppDialog
      :open="!!resetting"
      title="Set a new password"
      @update:open="(v) => !v && (resetting = null)"
    >
      <template v-if="resetting">
        <p class="detail">
          For {{ resetting.full_name || resetting.phone }}. Tell them in person or by
          phone, never over chat.
        </p>
        <form novalidate @submit.prevent="submitReset">
          <AppField
            v-model="newPassword"
            label="New password"
            type="text"
            hint="At least 8 characters. They can change it after signing in."
            required
          />
          <p v-if="resetError" class="ops-alert" role="alert">{{ resetError }}</p>
          <AppButton type="submit">Set password</AppButton>
        </form>
      </template>
    </AppDialog>
  </section>
</template>

<style scoped>
.venue {
  display: block;
  font-size: 13px;
}

form {
  display: grid;
  gap: 14px;
}

form :deep(.btn) {
  width: 100%;
}

.act :deep(.btn) {
  padding: 6px 10px;
  font-size: 12.5px;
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

.select small {
  font-weight: 400;
  font-size: 12.5px;
  color: var(--ink-2);
}

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.fixed {
  margin: 0;
  padding: 10px 12px;
  background: var(--surface-2);
  border-radius: var(--r-sm);
  font-size: 14px;
}

.detail {
  margin: 0 0 14px;
  font-size: 13.5px;
  color: var(--ink-2);
}
</style>
