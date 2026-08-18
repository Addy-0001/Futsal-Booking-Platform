import { createRouter, createWebHistory } from 'vue-router'

import { useAuth } from '@/stores/auth'
import OverviewView from '@/views/OverviewView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'overview', component: OverviewView, meta: { nav: 'Overview' } },
    {
      path: '/venues',
      name: 'venues',
      component: () => import('@/views/VenuesView.vue'),
      meta: { nav: 'Venues' },
    },
    {
      path: '/venues/:id',
      name: 'venue-detail',
      component: () => import('@/views/VenueDetailView.vue'),
    },
    {
      path: '/bookings',
      name: 'bookings',
      component: () => import('@/views/BookingsView.vue'),
      meta: { nav: 'Bookings' },
    },
    {
      path: '/payments',
      name: 'payments',
      component: () => import('@/views/PaymentsView.vue'),
      meta: { nav: 'Payments', adminOnly: true },
    },
    {
      path: '/tournaments',
      name: 'tournaments',
      component: () => import('@/views/TournamentsView.vue'),
      meta: { nav: 'Tournaments' },
    },
    {
      path: '/sports',
      name: 'sports',
      component: () => import('@/views/SportsView.vue'),
      meta: { nav: 'Sports' },
    },
    {
      path: '/people',
      name: 'people',
      component: () => import('@/views/UsersView.vue'),
      meta: { nav: 'People' },
    },
    {
      path: '/conduct',
      name: 'conduct',
      component: () => import('@/views/ConductView.vue'),
      meta: { nav: 'Problem numbers' },
    },
    {
      path: '/analytics',
      name: 'analytics',
      component: () => import('@/views/AnalyticsView.vue'),
      meta: { nav: 'Analytics', adminOnly: true },
    },
    {
      path: '/reviews',
      name: 'reviews',
      component: () => import('@/views/ReviewsView.vue'),
      meta: { nav: 'Reviews' },
    },
    {
      path: '/waitlist',
      name: 'waitlist',
      component: () => import('@/views/WaitlistView.vue'),
      meta: { nav: 'Waitlist' },
    },
    {
      path: '/extras',
      name: 'extras',
      component: () => import('@/views/ExtrasView.vue'),
      meta: { nav: 'Extras' },
    },
    {
      path: '/regulars',
      name: 'regulars',
      component: () => import('@/views/RegularsView.vue'),
      meta: { nav: 'Regulars' },
    },
    {
      path: '/board',
      name: 'board',
      component: () => import('@/views/BoardView.vue'),
      meta: { nav: 'Player board' },
    },
    {
      path: '/support',
      name: 'support',
      component: () => import('@/views/TicketsView.vue'),
      meta: { nav: 'Support' },
    },
    {
      path: '/messaging',
      name: 'messaging',
      component: () => import('@/views/MessagingView.vue'),
      meta: { nav: 'Messaging' },
    },
    {
      path: '/activity',
      name: 'activity',
      component: () => import('@/views/AuditView.vue'),
      meta: { nav: 'Activity' },
    },
    {
      path: '/billing',
      name: 'billing',
      component: () => import('@/views/BillingView.vue'),
      meta: { nav: 'Billing', adminOnly: true },
    },
    {
      path: '/revenue',
      name: 'revenue',
      component: () => import('@/views/RevenueView.vue'),
      meta: { nav: 'Revenue', adminOnly: true },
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
  if (!auth.ready) await auth.load()

  if (to.meta.public) {
    return auth.isPlatformAdmin ? { name: 'overview' } : true
  }
  // A venue owner holding a valid token must not land inside the platform panel.
  if (!auth.isPlatformAdmin) {
    return { name: 'login', query: to.fullPath === '/' ? {} : { next: to.fullPath } }
  }
  if (to.meta.adminOnly && !auth.canSeeRevenue) {
    return { name: 'overview' }
  }
  return true
})

export default router
