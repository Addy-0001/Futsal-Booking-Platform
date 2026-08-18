import { createRouter, createWebHistory } from 'vue-router'

import { useAuth } from '@/stores/auth'
import ScheduleView from '@/views/ScheduleView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'schedule',
      component: ScheduleView,
      meta: { nav: 'Schedule', permission: 'booking.view' },
    },
    {
      path: '/bookings',
      name: 'bookings',
      component: () => import('@/views/BookingsView.vue'),
      meta: { nav: 'Bookings', permission: 'booking.view' },
    },
    {
      path: '/takings',
      name: 'takings',
      component: () => import('@/views/TakingsView.vue'),
      meta: { nav: 'Takings', permission: 'payment.record' },
    },
    {
      path: '/conduct',
      name: 'conduct',
      component: () => import('@/views/ConductView.vue'),
      meta: { nav: 'Problem numbers', permission: 'conduct.manage' },
    },
    {
      path: '/analytics',
      name: 'analytics',
      component: () => import('@/views/AnalyticsView.vue'),
      meta: { nav: 'Analytics', permission: 'analytics.view' },
    },
    {
      path: '/reviews',
      name: 'reviews',
      component: () => import('@/views/ReviewsView.vue'),
      meta: { nav: 'Reviews', permission: 'venue.manage' },
    },
    {
      path: '/waitlist',
      name: 'waitlist',
      component: () => import('@/views/WaitlistView.vue'),
      meta: { nav: 'Waitlist', permission: 'booking.view' },
    },
    {
      path: '/regulars',
      name: 'regulars',
      component: () => import('@/views/RegularsView.vue'),
      meta: { nav: 'Regulars', permission: 'regular.manage' },
    },
    {
      path: '/tournaments',
      name: 'tournaments',
      component: () => import('@/views/TournamentsView.vue'),
      meta: { nav: 'Tournaments', permission: 'tournament.manage' },
    },
    {
      path: '/fees',
      name: 'fees',
      component: () => import('@/views/StatementView.vue'),
      meta: { nav: 'Platform fees', permission: 'payout.view' },
    },
    {
      path: '/extras',
      name: 'extras',
      component: () => import('@/views/ExtrasView.vue'),
      meta: { nav: 'Extras', permission: 'pricing.manage' },
    },
    {
      path: '/pricing',
      name: 'pricing',
      component: () => import('@/views/PricingView.vue'),
      meta: { nav: 'Pricing', permission: 'pricing.manage' },
    },
    {
      path: '/courts',
      name: 'courts',
      component: () => import('@/views/CourtsView.vue'),
      meta: { nav: 'Courts', permission: 'court.manage' },
    },
    {
      path: '/account',
      name: 'account',
      component: () => import('@/views/AccountView.vue'),
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuth()

  // Handoff from the platform panel: swap the token in before resolving the user.
  if (to.query.impersonate) {
    auth.acceptImpersonation(to.query.impersonate)
    await auth.load()
    return { name: 'schedule', replace: true }
  }

  if (!auth.ready) await auth.load()

  if (to.meta.public) {
    return auth.isAuthenticated ? { name: 'schedule' } : true
  }
  if (!auth.isAuthenticated) {
    return { name: 'login', query: to.fullPath === '/' ? {} : { next: to.fullPath } }
  }
  // Client-side gating is UX. The API re-checks every call.
  if (to.meta.permission && !auth.can(to.meta.permission)) {
    return { name: 'account' }
  }
  return true
})

export default router
