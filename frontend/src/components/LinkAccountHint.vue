<script setup lang="ts">
/**
 * In place of the "me" part of a page when the user has no linked account (PLAN_frontend/PLAN.md, T4): a friendly
 * hint instead of an error, with the way to the settings and to the other players. Linking is optional.
 */
import { BButton, BCard } from 'bootstrap-vue-next'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <BCard body-class="text-center py-5">
    <i class="bi bi-link-45deg fs-1 text-body-secondary" aria-hidden="true"></i>
    <p class="mb-2">{{ t('linkHint.text') }}</p>
    <BButton :to="{ name: 'settings-linked-accounts' }" size="sm" variant="primary">{{ t('linkHint.link') }}</BButton>
    <div class="small text-body-secondary mt-3">
      {{ t('linkHint.others') }}
      <RouterLink :to="{ name: 'players' }">{{ t('players.title') }}</RouterLink>
    </div>
  </BCard>
</template>
