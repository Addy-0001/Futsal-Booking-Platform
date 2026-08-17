<script setup>
const { public: cfg } = useRuntimeConfig()

useSeoMeta({
  title: 'Booksal | Book futsal, badminton, and basketball courts in Kathmandu',
  description:
    'Find an open court near you and book it in under a minute. Live availability from every venue on Booksal.',
  ogTitle: 'Booksal',
  ogDescription: 'Find an open court near you and book it in under a minute.',
  ogUrl: cfg.siteUrl,
  ogType: 'website',
  twitterCard: 'summary_large_image',
})
</script>

<template>
  <main>
    <section class="hero">
      <h1>An open court, near you, tonight.</h1>
      <p>Live availability from every venue on Booksal. Book in under a minute.</p>
      <div class="actions">
        <AppButton @click="navigateTo('/venues')">Find a court</AppButton>
        <AppButton variant="secondary" @click="navigateTo('/register')">
          Create account
        </AppButton>
      </div>
    </section>
  </main>
</template>

<style scoped>
main {
  flex: 1;
  display: grid;
  align-items: center;
  padding: 64px 20px;
}

.hero {
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
}

h1 {
  margin: 0;
  font-size: clamp(2rem, 6vw, 3.25rem);
  line-height: 1.05;
  letter-spacing: -0.035em;
}

.hero p {
  margin: 16px 0 28px;
  max-width: 42ch;
  font-size: 17px;
  color: var(--ink-2);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
</style>
