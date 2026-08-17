<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({ title: { type: String, required: true } })
const open = defineModel('open', { type: Boolean, default: false })
const el = ref(null)

// Native <dialog> gives focus trapping, Escape, and inertness for free.
watch(open, (isOpen) => {
  if (!el.value) return
  if (isOpen && !el.value.open) el.value.showModal()
  if (!isOpen && el.value.open) el.value.close()
})

onBeforeUnmount(() => el.value?.open && el.value.close())
</script>

<template>
  <dialog ref="el" :aria-label="props.title" @close="open = false" @cancel="open = false">
    <form method="dialog" class="head">
      <h2>{{ props.title }}</h2>
      <button type="submit" aria-label="Close">&times;</button>
    </form>
    <div class="body">
      <slot />
    </div>
  </dialog>
</template>

<style scoped>
dialog {
  width: min(420px, calc(100vw - 32px));
  padding: 0;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-md);
}

/* Enter from 0.97, never from 0: nothing appears out of nothing. */
dialog[open] {
  animation: pop var(--dur-slow) var(--ease-out);
}

dialog::backdrop {
  background: rgb(18 24 15 / 0.4);
}

@keyframes pop {
  from {
    opacity: 0;
    transform: scale(0.97);
  }
}

@media (prefers-reduced-motion: reduce) {
  dialog[open] {
    animation: none;
  }
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 18px;
  border-bottom: 1px solid var(--line);
}

h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}

.head button {
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: var(--r-sm);
  background: none;
  font-size: 20px;
  line-height: 1;
  color: var(--ink-2);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.head button:hover {
  background: var(--surface-2);
}

.body {
  padding: 18px;
}
</style>
