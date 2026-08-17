// Resolve the session once, during SSR, so the first paint already knows the
// user. Without this the header flickers from signed-out to signed-in.
export default defineNuxtPlugin(async () => {
  await useAuth().fetchUser()
})
