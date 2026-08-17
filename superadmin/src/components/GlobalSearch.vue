<script setup>
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/lib/api'

const router = useRouter()

const q = ref('')
const groups = ref([])
const open = ref(false)
const searching = ref(false)

let timer
watch(q, (value) => {
  clearTimeout(timer)
  if (value.trim().length < 2) {
    groups.value = []
    open.value = false
    return
  }
  searching.value = true
  timer = setTimeout(async () => {
    try {
      const data = await api(`/platform/search/?q=${encodeURIComponent(value)}`)
      groups.value = data.groups
      open.value = true
    } finally {
      searching.value = false
    }
  }, 200)
})

function go(result) {
  open.value = false
  q.value = ''
  router.push(result.route)
}
</script>

<template>
  <div class="wrap">
    <input
      v-model="q"
      type="search"
      placeholder="Search anything"
      aria-label="Search venues, people, bookings"
      @focus="groups.length && (open = true)"
      @keydown.escape="open = false"
    />

    <!-- Blur closes the panel, but only after a click on a result registers. -->
    <div v-if="open && groups.length" class="panel" @mouseleave="open = false">
      <template v-for="group in groups" :key="group.label">
        <p class="label">{{ group.label }}</p>
        <button
          v-for="r in group.results"
          :key="`${group.label}-${r.id}`"
          type="button"
          :class="{ muted: r.muted }"
          @click="go(r)"
        >
          <span class="title">{{ r.title }}</span>
          <span class="detail">{{ r.detail }}</span>
        </button>
      </template>
    </div>

    <p v-else-if="open && !searching" class="panel empty">Nothing found.</p>
  </div>
</template>

<style scoped>
.wrap {
  position: relative;
  margin-left: auto;
}

input {
  width: 200px;
  padding: 7px 11px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-size: 13px;
  transition: width var(--dur-base) var(--ease-out);
}

input:focus {
  width: 260px;
}

.panel {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  z-index: 20;
  width: 320px;
  max-height: 60vh;
  overflow-y: auto;
  padding: 6px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-md);
  animation: drop var(--dur-base) var(--ease-out);
}

@keyframes drop {
  from {
    opacity: 0;
    transform: scale(0.98);
  }
}

@media (prefers-reduced-motion: reduce) {
  .panel {
    animation: none;
  }
}

.label {
  margin: 8px 8px 4px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-2);
}

.panel button {
  display: block;
  width: 100%;
  padding: 7px 8px;
  border: 0;
  border-radius: var(--r-sm);
  background: none;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.panel button:hover {
  background: var(--surface-2);
}

.panel button.muted {
  opacity: 0.6;
}

.title {
  display: block;
  font-size: 13.5px;
}

.detail {
  display: block;
  font-size: 12px;
  color: var(--ink-2);
}

.empty {
  padding: 14px;
  font-size: 13px;
  color: var(--ink-2);
  text-align: center;
}
</style>
