<script setup>
definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Your account | Booksal', robots: 'noindex' })

const { user } = useAuth()
</script>

<template>
  <main>
    <h1>{{ user.full_name || 'Your account' }}</h1>

    <dl>
      <div>
        <dt>Mobile</dt>
        <dd class="mono">{{ user.phone }}</dd>
      </div>
      <div v-if="user.email">
        <dt>Email</dt>
        <dd>{{ user.email }}</dd>
      </div>
      <div>
        <dt>Number verified</dt>
        <dd>
          <template v-if="user.phone_verified">Yes</template>
          <NuxtLink v-else to="/account/verify">Verify now</NuxtLink>
        </dd>
      </div>
    </dl>

    <p class="links">
      <NuxtLink to="/account/bookings">Your bookings</NuxtLink>
      <NuxtLink to="/account/regulars">Your regulars</NuxtLink>
      <NuxtLink to="/account/free-agent">List yourself</NuxtLink>
    </p>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  width: 100%;
  max-width: 640px;
  margin: 0 auto;
  padding: 40px 20px;
}

h1 {
  margin: 0 0 28px;
  font-size: 28px;
  letter-spacing: -0.03em;
}

dl {
  margin: 0;
  display: grid;
  gap: 1px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  overflow: hidden;
}

dl > div {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 16px;
  background: var(--surface);
}

dt {
  color: var(--ink-2);
  font-size: 14px;
}

dd {
  margin: 0;
  font-size: 14px;
}

.links {
  margin-top: 28px;
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  font-size: 14px;
}
</style>
