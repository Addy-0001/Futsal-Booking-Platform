<script setup>
import { computed } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const route = useRoute()
const router = useRouter()

const chrome = computed(() => auth.isPlatformAdmin && !route.meta.public)

async function signOut() {
  await auth.logout()
  router.replace({ name: 'login' })
}
</script>

<template>
  <div v-if="!auth.ready" class="boot" role="status" aria-label="Loading" />

  <template v-else>
    <header v-if="chrome">
      <p class="mark">Booksal Platform</p>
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
  background: var(--ink);
}

header {
  display: flex;
  align-items: center;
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

header :deep(.btn) {
  margin-left: auto;
}

.padded {
  padding: 28px 20px;
  max-width: 1100px;
  margin: 0 auto;
}
</style>
