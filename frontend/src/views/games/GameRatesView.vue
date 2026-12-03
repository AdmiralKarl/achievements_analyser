<script setup lang="ts">
/** "Games by rate" (T13): every game with achievements as a dot at its global unlock rate. */
import { BAlert, BSpinner } from 'bootstrap-vue-next'

import type { GameSummary } from '@/api/types'
import GamePercentageSwarm from '@/components/GamePercentageSwarm.vue'
import { useAnswer } from '@/composables/useAnswer'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()

const { data: games, error } = useAnswer<GameSummary[]>(() => `/api/stats/games/summary?lang=${encodeURIComponent(languageOf(locale.value))}`)
</script>

<template>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>
  <div v-if="games === null && error === null" class="text-center py-5">
    <BSpinner :label="t('common.loading')" />
  </div>
  <template v-if="games">
    <p class="small text-body-secondary">{{ t('games.swarm.description') }}</p>
    <GamePercentageSwarm :games="games" />
  </template>
</template>
