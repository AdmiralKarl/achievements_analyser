<script setup lang="ts">
/**
 * Name of a game in a list searched with useFuzzySearch (keys name and name_english), with the matched parts marked.
 * The English name shows below only if the search found the game by it, e.g. "farming" → Landwirtschafts-Simulator.
 * The slot adds something behind the name.
 */
import { computed } from 'vue'

import type { AccountGame } from '@/api/types'
import HighlightedText from '@/components/HighlightedText.vue'
import type { FuzzyHit } from '@/composables/useFuzzySearch'
import { useGameName } from '@/composables/useGameName'

const { game, hit = undefined } = defineProps<{
  game: Pick<AccountGame, 'app_id' | 'name' | 'name_english'>
  hit?: FuzzyHit<unknown>
}>()

const displayName = useGameName()

const name = computed(() => displayName(game))
const english = computed(() =>
  game.name_english && game.name_english !== game.name && hit?.matches.name_english ? game.name_english : null,
)
</script>

<template>
  <span class="fw-semibold d-block">
    <HighlightedText :text="name" :ranges="game.name ? hit?.matches.name : undefined" /><slot />
  </span>
  <span v-if="english" class="small text-body-secondary d-block">
    <HighlightedText :text="english" :ranges="hit?.matches.name_english" />
  </span>
</template>
