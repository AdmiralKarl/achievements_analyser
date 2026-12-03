<script setup lang="ts" generic="T extends ListedGame">
/**
 * A list of games in one of three views (T5, PLAN_frontend/prototyp_T5.html): a table, rows like Steam with a large
 * header image, or tiles. Image, name (with the parts a search matched) and the link to the game are the same for
 * every list; what else is known about a game comes from the page:
 *
 * - `head` and `cells`: the table's column heads from the name on, and the cells after the name
 * - `row`, `tile`: below the name in the other two views
 * - `name-extra`: behind the name in every view
 * - `no-match`: below the text of an empty list
 *
 * The page filters, searches and sorts.
 */
import { useRouter, type RouteLocationRaw } from 'vue-router'

import GameImage from '@/components/GameImage.vue'
import GameName from '@/components/GameName.vue'
import type { FuzzyHit } from '@/composables/useFuzzySearch'
import { useGameName } from '@/composables/useGameName'
import type { GameListView, ListedGame } from '@/gameList'
import { useI18n } from '@/i18n'

const { games, view, linkTo, hitOf } = defineProps<{
  games: readonly T[]
  view: GameListView
  linkTo: (game: T) => RouteLocationRaw
  /** From useFuzzySearch */
  hitOf: ReadonlyMap<T, FuzzyHit<T>>
}>()

const { t } = useI18n()
const router = useRouter()
const displayName = useGameName()

function openGame(game: T, event: MouseEvent): void {
  // The name is a link itself; a click on it must not navigate twice
  if ((event.target as HTMLElement).closest('a')) return
  void router.push(linkTo(game))
}
</script>

<template>
  <div v-if="games.length === 0" class="card">
    <div class="card-body text-center text-body-secondary py-4">
      <i class="bi bi-search fs-3" aria-hidden="true"></i>
      <div>{{ t('playerGames.noMatch') }}</div>
      <slot name="no-match" />
    </div>
  </div>

  <div v-else-if="view === 'table'" class="table-responsive">
    <table class="table table-hover align-middle mb-0">
      <thead>
        <tr>
          <th scope="col"><span class="visually-hidden">{{ t('playerGames.columns.image') }}</span></th>
          <slot name="head" />
        </tr>
      </thead>
      <tbody>
        <tr v-for="game in games" :key="game.app_id" class="game-row" @click="openGame(game, $event)">
          <td class="image-cell"><GameImage :name="displayName(game)" :url="game.header_url" :width="92" /></td>
          <td>
            <RouterLink :to="linkTo(game)" class="text-decoration-none text-reset">
              <GameName :game="game" :hit="hitOf.get(game)"><slot name="name-extra" :game="game" /></GameName>
            </RouterLink>
          </td>
          <slot name="cells" :game="game" />
        </tr>
      </tbody>
    </table>
  </div>

  <ul v-else-if="view === 'rows'" class="list-unstyled d-flex flex-column gap-2 mb-0">
    <li v-for="game in games" :key="game.app_id">
      <RouterLink :to="linkTo(game)" class="game-card steam-row d-flex flex-wrap align-items-center gap-3 p-2">
        <GameImage :name="displayName(game)" :url="game.header_url" :width="184" />
        <div class="flex-grow-1 row-body">
          <GameName :game="game" :hit="hitOf.get(game)"><slot name="name-extra" :game="game" /></GameName>
          <slot name="row" :game="game" />
        </div>
      </RouterLink>
    </li>
  </ul>

  <ul v-else class="row g-3 list-unstyled mb-0">
    <li v-for="game in games" :key="game.app_id" class="col-sm-6 col-md-4 col-xl-3">
      <RouterLink :to="linkTo(game)" class="game-card card h-100">
        <GameImage :name="displayName(game)" :url="game.header_url" class="card-img-top" />
        <div class="card-body p-2">
          <GameName :game="game" :hit="hitOf.get(game)"><slot name="name-extra" :game="game" /></GameName>
          <slot name="tile" :game="game" />
        </div>
      </RouterLink>
    </li>
  </ul>
</template>

<style scoped>
.game-row {
  cursor: pointer;
}

.image-cell {
  width: 108px;
}

.game-card {
  color: inherit;
  text-decoration: none;
  border: 1px solid var(--bs-border-color);
}

.game-card:hover,
.game-card:focus-visible {
  border-color: var(--bs-link-color);
}

.steam-row {
  background-color: var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius);
}

.row-body {
  min-width: 14rem;
}
</style>
