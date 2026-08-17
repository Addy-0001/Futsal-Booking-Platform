<script setup>
import { onMounted, ref } from 'vue'

import AppButton from '@/components/AppButton.vue'
import AppDialog from '@/components/AppDialog.vue'
import AppField from '@/components/AppField.vue'
import { api } from '@/lib/api'

const sports = ref([])
const loading = ref(true)
const loadError = ref('')

const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const fieldErrors = ref({})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    sports.value = await api('/platform/sports/')
  } catch (e) {
    loadError.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

function edit(sport) {
  formError.value = ''
  fieldErrors.value = {}
  editing.value = sport
    ? { ...sport }
    : { id: null, name: '', default_slot_minutes: 60, is_active: true }
}

async function save() {
  saving.value = true
  formError.value = ''
  fieldErrors.value = {}
  const s = editing.value
  try {
    await api(s.id ? `/platform/sports/${s.id}/` : '/platform/sports/', {
      method: s.id ? 'PUT' : 'POST',
      body: {
        name: s.name,
        default_slot_minutes: s.default_slot_minutes,
        is_active: s.is_active,
      },
    })
    editing.value = null
    await load()
  } catch (e) {
    fieldErrors.value = e.fields || {}
    formError.value = e.message
  } finally {
    saving.value = false
  }
}

async function remove(sport) {
  formError.value = ''
  try {
    await api(`/platform/sports/${sport.id}/`, { method: 'DELETE' })
    await load()
  } catch (e) {
    loadError.value = e.message
  }
}
</script>

<template>
  <section>
    <div class="ops-bar">
      <div class="grow">
        <h1 class="ops-h1">Sports</h1>
        <p class="ops-sub">
          Shared by every venue. Adding one here lets any venue create courts for it.
        </p>
      </div>
      <AppButton @click="edit(null)">Add sport</AppButton>
    </div>

    <p v-if="loadError" class="ops-alert" role="alert">{{ loadError }}</p>
    <div v-else-if="loading" class="ops-skeleton" role="status" aria-label="Loading sports" />

    <table v-else class="ops-table">
      <thead>
        <tr>
          <th scope="col">Sport</th>
          <th scope="col">Default block</th>
          <th scope="col" class="act">Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="s in sports" :key="s.id">
          <th scope="row">
            {{ s.name }}
            <span v-if="!s.is_active" class="ops-tag bad">inactive</span>
          </th>
          <td class="mono">{{ s.default_slot_minutes }} min</td>
          <td class="act">
            <AppButton variant="secondary" @click="edit(s)">Edit</AppButton>
            <AppButton variant="ghost" @click="remove(s)">Delete</AppButton>
          </td>
        </tr>
      </tbody>
    </table>

    <AppDialog
      :open="!!editing"
      :title="editing?.id ? 'Edit sport' : 'Add sport'"
      @update:open="(v) => !v && (editing = null)"
    >
      <form v-if="editing" novalidate @submit.prevent="save">
        <AppField
          v-model="editing.name"
          label="Name"
          placeholder="Basketball"
          :error="fieldErrors.name?.[0] || ''"
          required
        />
        <AppField
          v-model.number="editing.default_slot_minutes"
          label="Default booking length"
          type="number"
          min="15"
          step="15"
          hint="Minutes. Individual courts can override this."
          :error="fieldErrors.default_slot_minutes?.[0] || ''"
          required
        />
        <label class="check">
          <input v-model="editing.is_active" type="checkbox" />
          <span>Available to venues</span>
        </label>

        <p v-if="formError" class="ops-alert" role="alert">{{ formError }}</p>
        <AppButton type="submit" :loading="saving">Save sport</AppButton>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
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

.check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
</style>
