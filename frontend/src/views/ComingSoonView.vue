<script setup lang="ts">
/** Placeholder for an area of the navbar whose sub-plan is not built yet; the route names its title. */
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

const { t } = useI18n()
const route = useRoute()
</script>

<template>
  <h1 class="h3 mb-3">{{ route.meta.title ? t(route.meta.title) : '' }}</h1>
  <p class="text-body-secondary">
    <i class="bi bi-cone-striped me-2" aria-hidden="true"></i>{{ t('comingSoon.text') }}
  </p>
</template>
