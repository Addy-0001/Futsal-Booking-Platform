<script setup>
import { useId } from 'vue'

defineProps({
  label: { type: String, required: true },
  error: { type: String, default: '' },
  hint: { type: String, default: '' },
})
const model = defineModel({ type: String, default: '' })
const id = useId()
</script>

<template>
  <div class="field">
    <label :for="id">{{ label }}</label>
    <input
      :id="id"
      v-bind="$attrs"
      v-model="model"
      :aria-invalid="!!error"
      :aria-describedby="error ? `${id}-err` : hint ? `${id}-hint` : undefined"
    />
    <p v-if="hint && !error" :id="`${id}-hint`" class="hint">{{ hint }}</p>
    <p v-if="error" :id="`${id}-err`" class="err" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.field {
  display: grid;
  gap: 6px;
}

label {
  font-size: 13px;
  font-weight: 500;
  color: var(--ink);
}

input {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  transition:
    border-color var(--dur-fast) var(--ease-out),
    box-shadow var(--dur-fast) var(--ease-out);
}

input:hover:not(:disabled) {
  border-color: var(--ink-2);
}

input[aria-invalid='true'] {
  border-color: var(--danger);
}

input:disabled {
  background: var(--surface-2);
  color: var(--ink-2);
  cursor: not-allowed;
}

input::placeholder {
  color: var(--ink-2);
}

.hint,
.err {
  margin: 0;
  font-size: 12.5px;
}

.hint {
  color: var(--ink-2);
}

.err {
  color: var(--danger);
}
</style>
