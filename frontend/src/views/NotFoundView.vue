<script setup lang="ts">
/** Every app path the router does not know. Flask answers them all with index.html (web/views/frontend_views.py). */
import { useI18n } from '@/i18n'

const { t } = useI18n()
</script>

<template>
  <h1 class="h3 mb-3">{{ t('notFound.title') }}</h1>
  <p class="text-body-secondary">{{ t('notFound.text') }}</p>
  <RouterLink :to="{ name: 'home' }">{{ t('notFound.home') }}</RouterLink>
</template>
