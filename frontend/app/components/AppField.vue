<script setup>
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
  font-size: 13.5px;
  font-weight: 500;
}

input {
  padding: 12px 14px;
  font-size: 16px; /* 16px stops iOS Safari zooming on focus */
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  transition: border-color var(--dur-fast) var(--ease-out);
}

input[aria-invalid='true'] {
  border-color: var(--danger);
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
