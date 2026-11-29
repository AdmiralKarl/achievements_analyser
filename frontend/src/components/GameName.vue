<script setup lang="ts">
/**
 * Name of a game in a list searched with useFuzzySearch (keys name and name_english), with the matched parts marked.
 * The English name shows below only if the search found the game by it, e.g. "farming" → Landwirtschafts-Simulator.
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { AccountGame } from '@/api/types'
import HighlightedText from '@/components/HighlightedText.vue'
import type { FuzzyHit } from '@/composables/useFuzzySearch'

const { game, hit = undefined } = defineProps<{
  game: Pick<AccountGame, 'app_id' | 'name' | 'name_english'>
  hit?: FuzzyHit<unknown>
}>()

const { t } = useI18n()

const name = computed(() => game.name ?? game.name_english ?? t('player.unnamedGame', { appId: game.app_id }))
const english = computed(() =>
  game.name_english && game.name_english !== game.name && hit?.matches.name_english ? game.name_english : null,
)
</script>

<template>
  <span class="fw-semibold d-block">
    <HighlightedText :text="name" :ranges="game.name ? hit?.matches.name : undefined" />
  </span>
  <span v-if="english" class="small text-body-secondary d-block">
    <HighlightedText :text="english" :ranges="hit?.matches.name_english" />
  </span>
</template>
