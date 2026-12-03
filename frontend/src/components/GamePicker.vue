<script setup lang="ts">
/**
 * Filter on one game for a list the server pages (T6): the server can only filter by app id, so the user picks the
 * game here. SearchPicker searches `games`, which the page loads as a whole; a pick sets v-model to its app id and
 * shows the game as a chip with a button to remove it. The focus goes with it: to that button, and back to the field.
 */
import { computed, useTemplateRef, useId, watch } from 'vue'

import HighlightedText from '@/components/HighlightedText.vue'
import SearchPicker from '@/components/SearchPicker.vue'
import { useI18n } from '@/i18n'

export interface PickableGame {
  app_id: number
  name: string | null
  name_english?: string | null
}

const { games, placeholder } = defineProps<{
  games: readonly PickableGame[]
  placeholder: string
}>()

const appId = defineModel<number | null>({ required: true })
const { t } = useI18n()
const id = useId()

const unnamed = (wanted: number) => t('player.unnamedGame', { appId: wanted })
const nameOf = (game: PickableGame) => game.name ?? game.name_english ?? unnamed(game.app_id)
const pickedName = computed(() => {
  if (appId.value === null) return null
  const game = games.find((candidate) => candidate.app_id === appId.value)
  return game ? nameOf(game) : unnamed(appId.value)
})

const search = useTemplateRef('search')
const clearButton = useTemplateRef<HTMLButtonElement>('clearButton')
let moveFocus = false

function choose(value: number | null): void {
  moveFocus = true
  appId.value = value
}

// The pages keep the value in the URL, so it changes a moment later; "back" changes it too, but must not take the focus
watch(
  appId,
  (value) => {
    if (!moveFocus) return
    moveFocus = false
    if (value === null) search.value?.focus()
    else clearButton.value?.focus()
  },
  { flush: 'post' },
)
</script>

<template>
  <div v-if="pickedName" class="d-inline-flex align-items-center gap-1 picked">
    <span class="badge text-bg-primary d-inline-flex align-items-center gap-1 py-1 px-2">
      <i class="bi bi-controller" aria-hidden="true"></i>
      <span :id="`${id}-name`" class="text-truncate">{{ pickedName }}</span>
      <button
        ref="clearButton"
        type="button"
        class="btn-close btn-close-white ms-1"
        :aria-label="t('gamePicker.clear')"
        :aria-describedby="`${id}-name`"
        :title="t('gamePicker.clear')"
        @click="choose(null)"
      ></button>
    </span>
  </div>
  <SearchPicker
    v-else
    ref="search"
    v-slot="{ hit }"
    class="game-picker"
    :items="games"
    :keys="['name', 'name_english']"
    :placeholder="placeholder"
    :no-match="t('gamePicker.noMatch')"
    icon="bi-controller"
    @pick="choose($event.app_id)"
  >
    <HighlightedText :text="nameOf(hit.item)" :ranges="hit.item.name ? hit.matches.name : undefined" />
  </SearchPicker>
</template>

<style scoped>
.game-picker {
  min-width: 14rem;
  max-width: 20rem;
}

.picked {
  max-width: 20rem;
}
</style>
