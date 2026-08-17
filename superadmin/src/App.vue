<script setup>
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import GlobalSearch from '@/components/GlobalSearch.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const route = useRoute()
const router = useRouter()

const chrome = computed(() => auth.isPlatformAdmin && !route.meta.public)

const links = computed(() =>
  router
    .getRoutes()
    .filter((r) => r.meta?.nav && (!r.meta.adminOnly || auth.canSeeRevenue))
    .map((r) => ({ to: r.path, label: r.meta.nav })),
)

async function signOut() {
  await auth.logout()
  router.replace({ name: 'login' })
}
</script>

<template>
  <div v-if="!auth.ready" class="boot" role="status" aria-label="Loading" />

  <template v-else>
    <header v-if="chrome">
      <RouterLink to="/" class="mark">Booksal Platform</RouterLink>

      <nav>
        <RouterLink v-for="l in links" :key="l.to" :to="l.to">{{ l.label }}</RouterLink>
      </nav>

      <GlobalSearch />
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
  margin-right: 12px;
  font-weight: 600;
  text-decoration: none;
  font-size: 15px;
  letter-spacing: -0.01em;
  color: var(--brand);
}

nav {
  display: flex;
  gap: 2px;
}

nav a {
  padding: 7px 11px;
  font-size: 13.5px;
  border-radius: var(--r-sm);
  color: var(--ink-2);
  text-decoration: none;
  transition:
    background-color var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out);
}

nav a.router-link-exact-active {
  background: var(--surface-2);
  color: var(--ink);
  font-weight: 500;
}

@media (hover: hover) and (pointer: fine) {
  nav a:hover {
    background: var(--surface-2);
    color: var(--ink);
  }
}

header :deep(.btn) {
  margin-left: 8px;
}

.padded {
  padding: 28px 20px;
  max-width: 1240px;
  margin: 0 auto;
}
</style>
