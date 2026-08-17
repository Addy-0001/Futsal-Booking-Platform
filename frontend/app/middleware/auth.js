export default defineNuxtRouteMiddleware((to) => {
  if (!useAuth().isAuthenticated.value) {
    return navigateTo({ path: '/login', query: { next: to.fullPath } })
  }
})
