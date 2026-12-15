<script setup lang="ts">
/** Icon buttons that choose how GameList shows its games. The page keeps the choice (useStoredChoice). */
import { GAME_LIST_VIEWS, type GameListView } from '@/gameList'
import { useI18n } from '@/i18n'

const view = defineModel<GameListView>({ required: true })
const { t } = useI18n()

const ICONS: Record<GameListView, string> = { table: 'bi-table', rows: 'bi-view-list', tiles: 'bi-grid-3x2-gap-fill' }
</script>

<template>
  <div class="btn-group btn-group-sm" role="group" :aria-label="t('playerGames.view.label')">
    <button
      v-for="choice in GAME_LIST_VIEWS"
      :key="choice"
      type="button"
      class="btn choice"
      :class="view === choice ? 'btn-primary' : 'btn-outline-secondary'"
      :title="t(`playerGames.view.${choice}`)"
      :aria-label="t(`playerGames.view.${choice}`)"
      :aria-pressed="view === choice"
      @click="view = choice"
    >
      <i class="bi" :class="ICONS[choice]" aria-hidden="true"></i>
    </button>
  </div>
</template>

<style scoped>
.choice {
  min-width: 2.25rem;
}
</style>
