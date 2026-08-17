<script setup>
defineProps({
  variant: { type: String, default: 'primary' },
  loading: { type: Boolean, default: false },
})
</script>

<template>
  <button :class="['btn', variant]" :disabled="loading || $attrs.disabled" v-bind="$attrs">
    <span v-if="loading" class="spinner" aria-hidden="true" />
    <span :class="{ dim: loading }"><slot /></span>
  </button>
</template>

<style scoped>
.btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 13px 20px;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out);
}

.btn:active:not(:disabled) {
  transform: scale(0.98);
}

.btn:disabled {
  cursor: not-allowed;
  opacity: 0.65;
}

.primary {
  background: var(--accent);
  color: var(--accent-ink);
}

.secondary {
  background: var(--surface);
  border-color: var(--line);
  color: var(--ink);
}

@media (hover: hover) and (pointer: fine) {
  .primary:hover:not(:disabled) {
    filter: brightness(1.06);
  }

  .secondary:hover:not(:disabled) {
    background: var(--surface-2);
  }
}

.dim {
  opacity: 0;
}

.spinner {
  position: absolute;
  width: 16px;
  height: 16px;
  border: 2px solid currentColor;
  border-right-color: transparent;
  border-radius: var(--r-full);
  animation: spin 620ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
