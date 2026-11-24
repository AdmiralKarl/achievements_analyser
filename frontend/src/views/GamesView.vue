<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <h1 class="h3 mb-4">{{ t('games.title') }}</h1>
</template>
