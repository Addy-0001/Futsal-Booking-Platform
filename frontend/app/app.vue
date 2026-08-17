<script setup>
// Public site follows the OS theme; the panels are light-first.
useHead({ htmlAttrs: { lang: 'en', 'data-theme-auto': '' } })
</script>

<template>
  <NuxtRouteAnnouncer />
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>
