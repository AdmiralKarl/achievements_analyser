<script setup lang="ts">
/**
 * Filter on one game for a list the server pages (T6): the server can only filter by app id, so the user picks the
 * game here. A fault-tolerant search (useFuzzySearch) over `games`, which the page loads as a whole, offers the best
 * hits below the field; a pick sets v-model to its app id and shows the game as a chip with a button to remove it.
 * Keyboard: arrow keys move through the hits, Enter picks, Escape empties the field.
 */
import { computed, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import HighlightedText from '@/components/HighlightedText.vue'
import { useFuzzySearch } from '@/composables/useFuzzySearch'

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

const MAX_HITS = 8

const query = ref('')
const active = ref(0)
const { hits } = useFuzzySearch(() => games, ['name', 'name_english'], query)
const shown = computed(() => (hits.value ?? []).slice(0, MAX_HITS))
watch(query, () => (active.value = 0))

const nameOf = (game: PickableGame) => game.name ?? game.name_english ?? t('player.unnamedGame', { appId: game.app_id })
const picked = computed(() => (appId.value === null ? null : (games.find((game) => game.app_id === appId.value) ?? null)))
const pickedName = computed(() => (picked.value ? nameOf(picked.value) : appId.value === null ? null : t('player.unnamedGame', { appId: appId.value })))

function pick(game: PickableGame): void {
  appId.value = game.app_id
  query.value = ''
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    query.value = ''
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (!shown.value.length) return
    event.preventDefault()
    const step = event.key === 'ArrowDown' ? 1 : -1
    active.value = (active.value + step + shown.value.length) % shown.value.length
  } else if (event.key === 'Enter') {
    const hit = shown.value[active.value]
    if (hit) pick(hit.item)
  }
}
</script>

<template>
  <div v-if="pickedName" class="d-inline-flex align-items-center gap-1 picked">
    <span class="badge text-bg-primary d-inline-flex align-items-center gap-1 py-1 px-2">
      <i class="bi bi-controller" aria-hidden="true"></i>
      <span class="text-truncate">{{ pickedName }}</span>
      <button type="button" class="btn-close btn-close-white ms-1" :aria-label="t('gamePicker.clear')" :title="t('gamePicker.clear')" @click="appId = null"></button>
    </span>
  </div>
  <div v-else class="position-relative game-picker">
    <div class="input-group input-group-sm">
      <span class="input-group-text"><i class="bi bi-controller" aria-hidden="true"></i></span>
      <input
        v-model="query"
        type="text"
        class="form-control"
        role="combobox"
        :placeholder="placeholder"
        :aria-label="placeholder"
        :aria-expanded="shown.length > 0"
        :aria-controls="`${id}-hits`"
        :aria-activedescendant="shown.length ? `${id}-hit-${active}` : undefined"
        autocomplete="off"
        spellcheck="false"
        @keydown="onKeydown"
      />
    </div>
    <ul v-if="query.trim()" :id="`${id}-hits`" class="dropdown-menu show w-100 hits" role="listbox">
      <li v-for="(hit, index) in shown" :id="`${id}-hit-${index}`" :key="hit.item.app_id" role="option" :aria-selected="index === active">
        <button type="button" class="dropdown-item text-truncate" :class="{ active: index === active }" @mousedown.prevent="pick(hit.item)">
          <HighlightedText :text="nameOf(hit.item)" :ranges="hit.item.name ? hit.matches.name : undefined" />
        </button>
      </li>
      <li v-if="!shown.length" class="dropdown-item-text small text-body-secondary">{{ t('gamePicker.noMatch') }}</li>
    </ul>
  </div>
</template>

<style scoped>
.game-picker {
  min-width: 14rem;
  max-width: 20rem;
}

.picked {
  max-width: 20rem;
}

.hits {
  max-height: 20rem;
  overflow-y: auto;
}
</style>
