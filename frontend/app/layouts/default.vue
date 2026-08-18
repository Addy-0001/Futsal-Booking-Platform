<script setup>
const { user, isAuthenticated, logout } = useAuth()

async function signOut() {
  await logout()
  await navigateTo('/')
}
</script>

<template>
  <div class="shell">
    <header>
      <NuxtLink to="/" class="mark">Booksal</NuxtLink>
      <nav>
        <NuxtLink to="/venues">Venues</NuxtLink>
        <NuxtLink to="/tournaments">Tournaments</NuxtLink>
        <NuxtLink to="/games">Find a game</NuxtLink>
        <template v-if="isAuthenticated">
          <NuxtLink to="/account/bookings">Bookings</NuxtLink>
          <NuxtLink to="/account">{{ user.full_name || 'Account' }}</NuxtLink>
          <button type="button" @click="signOut">Sign out</button>
        </template>
        <template v-else>
          <NuxtLink to="/login">Sign in</NuxtLink>
          <NuxtLink to="/register" class="cta">Create account</NuxtLink>
        </template>
      </nav>
    </header>

    <slot />

    <footer>
      <p>Booksal, Kathmandu. Book a court in under a minute.</p>
    </footer>
  </div>
</template>

<style scoped>
.shell {
  min-height: 100dvh;
  display: flex;
  flex-direction: column;
}

header {
  display: flex;
  align-items: center;
  gap: 16px;
  height: 64px;
  padding: 0 20px;
  border-bottom: 1px solid var(--line);
}

.mark {
  font-weight: 600;
  font-size: 17px;
  letter-spacing: -0.02em;
  color: var(--brand);
  text-decoration: none;
}

nav {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 6px;
}

nav a,
nav button {
  padding: 8px 12px;
  font-size: 14px;
  border: 0;
  border-radius: var(--r-sm);
  background: none;
  color: var(--ink);
  text-decoration: none;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.cta {
  background: var(--accent);
  color: var(--accent-ink);
}

@media (hover: hover) and (pointer: fine) {
  nav a:not(.cta):hover,
  nav button:hover {
    background: var(--surface-2);
  }

  .cta:hover {
    filter: brightness(1.06);
  }
}

footer {
  margin-top: auto;
  padding: 24px 20px;
  border-top: 1px solid var(--line);
  font-size: 13px;
  color: var(--ink-2);
}

footer p {
  margin: 0;
}
</style>
