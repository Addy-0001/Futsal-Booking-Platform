<script setup>
import { useAuth } from '@/stores/auth'

const auth = useAuth()
</script>

<template>
  <section>
    <h1>Platform overview</h1>
    <p class="sub">
      {{ auth.user?.full_name || auth.user?.phone }} &middot; {{ auth.user?.platform_role }}
    </p>

    <p class="note">
      Support queues, venue oversight, and revenue reporting land in later features. F01 ships
      the identity layer these all sit on.
    </p>
    <p v-if="!auth.canSeeRevenue" class="note">
      Revenue and payout views are restricted to platform admins.
    </p>
  </section>
</template>

<style scoped>
h1 {
  margin: 0;
  font-size: 24px;
  letter-spacing: -0.02em;
}

.sub {
  margin: 4px 0 24px;
  color: var(--ink-2);
  font-size: 13.5px;
}

.note {
  max-width: 60ch;
  font-size: 14px;
  color: var(--ink-2);
}
</style>
