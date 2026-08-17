<script setup>
import { useAuth } from '@/stores/auth'

const auth = useAuth()

// Reflects what F01 actually granted. F02 replaces this with real venue tooling.
const CAPABILITIES = [
  { code: 'booking.view', label: 'View bookings' },
  { code: 'booking.create', label: 'Create bookings' },
  { code: 'slot.manage', label: 'Block time slots' },
  { code: 'court.manage', label: 'Manage courts' },
  { code: 'staff.manage', label: 'Manage staff' },
  { code: 'analytics.view', label: 'View analytics' },
  { code: 'payout.view', label: 'View payouts' },
]
</script>

<template>
  <section>
    <h1>{{ auth.activeVenue?.venue_name || 'Your venue' }}</h1>
    <p class="sub">
      Signed in as {{ auth.user?.full_name || auth.user?.phone }}
      <template v-if="auth.activeVenue"> &middot; {{ auth.activeVenue.role }}</template>
    </p>

    <h2>What you can do here</h2>
    <ul>
      <li v-for="c in CAPABILITIES" :key="c.code" :class="{ off: !auth.can(c.code) }">
        <span class="dot" aria-hidden="true">{{ auth.can(c.code) ? '✓' : '—' }}</span>
        {{ c.label }}
      </li>
    </ul>
    <p class="note">
      Permissions are set by your venue owner. The API enforces them on every request.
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
  margin: 4px 0 28px;
  color: var(--ink-2);
  font-size: 13.5px;
}

h2 {
  margin: 0 0 12px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-2);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 2px;
  max-width: 420px;
}

li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: var(--r-sm);
  background: var(--surface);
  font-size: 14px;
}

li.off {
  color: var(--ink-2);
  background: transparent;
}

.dot {
  width: 14px;
  color: var(--brand);
  font-size: 12px;
}

li.off .dot {
  color: var(--ink-2);
}

.note {
  margin-top: 24px;
  font-size: 13px;
  color: var(--ink-2);
}
</style>
