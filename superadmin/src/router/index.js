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
