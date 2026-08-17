<script setup>
import { computed } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const route = useRoute()
const router = useRouter()

const chrome = computed(() => auth.isAuthenticated && !route.meta.public)

async function signOut() {
  await auth.logout()
  router.replace({ name: 'login' })
}
</script>

<template>
  <div v-if="!auth.ready" class="boot" role="status" aria-label="Loading" />

  <template v-else>
    <header v-if="chrome">
      <p class="mark">Booksal</p>

      <label v-if="auth.memberships.length > 1" class="venue">
        <span class="sr">Active venue</span>
        <select
          :value="auth.activeVenueId"
          @change="auth.setVenue(Number($event.target.value))"
        >
          <option v-for="m in auth.memberships" :key="m.venue" :value="m.venue">
            {{ m.venue_name }}
          </option>
        </select>
      </label>

      <AppButton variant="ghost" @click="signOut">Sign out</AppButton>
    </header>

    <main :class="{ padded: chrome }">
      <RouterView />
    </main>
  </template>
</template>

<style scoped>
.boot {
  min-height: 100dvh;
  background: var(--surface-2);
}

header {
  display: flex;
  align-items: center;
  gap: 16px;
  height: 56px;
  padding: 0 20px;
  background: var(--surface);
  border-bottom: 1px solid var(--line);
}

.mark {
  margin: 0;
  font-weight: 600;
  font-size: 15px;
  letter-spacing: -0.01em;
  color: var(--brand);
}

.venue {
  margin-left: auto;
}

.venue select {
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}

header :deep(.btn) {
  margin-left: auto;
}

.venue ~ :deep(.btn) {
  margin-left: 0;
}

.padded {
  padding: 28px 20px;
  max-width: 1100px;
  margin: 0 auto;
}

.sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
</style>
