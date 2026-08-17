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
/* Width is set by content, and the spinner overlays rather than replaces the
   label, so the button never resizes mid-submit. */
.btn {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px 16px;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition:
    transform var(--dur-press) var(--ease-out),
    background-color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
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

.ghost {
  background: transparent;
  color: var(--ink-2);
}

@media (hover: hover) and (pointer: fine) {
  .primary:hover:not(:disabled) {
    filter: brightness(1.06);
  }

  .secondary:hover:not(:disabled),
  .ghost:hover:not(:disabled) {
    background: var(--surface-2);
  }
}

.dim {
  opacity: 0;
}

.spinner {
  position: absolute;
  width: 15px;
  height: 15px;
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
