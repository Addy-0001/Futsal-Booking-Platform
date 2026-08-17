<script setup>
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import AppButton from '@/components/AppButton.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const route = useRoute()
const router = useRouter()

const chrome = computed(() => auth.isAuthenticated && !route.meta.public)

// Only show what this person can actually reach at the active venue.
const links = computed(() =>
  router
    .getRoutes()
    .filter((r) => r.meta?.nav && (!r.meta.permission || auth.can(r.meta.permission)))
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
    <p v-if="auth.impersonatedBy && auth.isAuthenticated" class="acting" role="status">
      You are acting as <strong>{{ auth.user.full_name || auth.user.phone }}</strong>,
      authorised by {{ auth.impersonatedBy }}. Everything you do here is recorded.
      <button type="button" @click="signOut">Stop</button>
    </p>

    <header v-if="chrome">
      <RouterLink to="/" class="mark">Booksal</RouterLink>

      <nav>
        <RouterLink v-for="l in links" :key="l.to" :to="l.to">{{ l.label }}</RouterLink>
      </nav>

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

      <RouterLink to="/account" class="me">
        {{ auth.user.full_name || auth.user.phone }}
      </RouterLink>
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

/* Impossible to miss on purpose: acting as someone else should never feel
   like a normal session. */
.acting {
  margin: 0;
  padding: 9px 20px;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 13px;
  background: var(--accent);
  color: var(--accent-ink);
}

.acting button {
  margin-left: auto;
  padding: 4px 12px;
  border: 1px solid currentColor;
  border-radius: var(--r-sm);
  background: none;
  color: inherit;
  font-size: 12.5px;
  cursor: pointer;
}

header {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 56px;
  padding: 0 20px;
  background: var(--surface);
  border-bottom: 1px solid var(--line);
}

.mark {
  margin-right: 12px;
  font-weight: 600;
  font-size: 15px;
  letter-spacing: -0.01em;
  color: var(--brand);
  text-decoration: none;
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

.venue {
  margin-left: auto;
}

.venue select {
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  font-size: 13px;
}

.me {
  font-size: 13px;
  color: var(--ink-2);
  text-decoration: none;
  padding: 0 4px;
}

.venue ~ .me {
  margin-left: 0;
}

nav ~ .me {
  margin-left: auto;
}

@media (hover: hover) and (pointer: fine) {
  nav a:hover,
  .me:hover {
    background: var(--surface-2);
    color: var(--ink);
  }
}

.padded {
  padding: 26px 20px;
  max-width: 1200px;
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
