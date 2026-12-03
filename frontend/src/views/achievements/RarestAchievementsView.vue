<script setup lang="ts">
/**
 * "Rarest" (T9, PLAN_frontend/prototyp_T9_V2.html): the rarest achievements, by Steam's percentage, that our players
 * have unlocked. A top list as "Easily missed": the first 100 rows, "Show 100 more" asks for 200, more there are not.
 *
 * - One row per achievement with everyone of us who has it. A click on an avatar, or on a player in the strip above
 *   the list (RarityStrip), shows only what that player has.
 * - Order as in Steam's showcase, see AchievementListRepository._rarest_order. No places: ties are the normal case.
 * - Limits per game (default 3) and per player (default 10, only rows with a single player count). While a player is
 *   filtered, the one per player does not apply, while a game is, neither does: the user wants that whole list. The
 *   server sees to that.
 * - A chosen group or comparison (useChosenGroup) limits everything to its members.
 * - Every setting lives in the URL: per_game, per_player, player, app_id, hide_dlc=1 and the strip's limit rare=5|10.
 * - Each row opens the panel "who of us has it" (ListedAchievementItem); only one at a time.
 */
import { BAlert, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'

import type { GameNames, RareLimit, RarestAchievement, RarestAchievementList, RareUnlocks } from '@/api/types'
import AvatarStack from '@/components/AvatarStack.vue'
import GamePicker from '@/components/GamePicker.vue'
import ListedAchievementItem from '@/components/ListedAchievementItem.vue'
import RarityStrip from '@/components/RarityStrip.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useDateFormat } from '@/composables/useDateFormat'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { achievementKey, useOpenRow } from '@/composables/useOpenRow'
import { useQueryParams, type QueryChoice } from '@/composables/useQueryParams'
import { filteredApiPath } from '@/groupChoice'
import { languageOf, useI18n } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber } = useNumberFormat()
const { formatDate } = useDateFormat()
const params = useQueryParams()
const { choice } = useChosenGroup()

const STEP = 100
const MAX_ROWS = 200
const NAMES = 3
const PER_GAME = { choices: ['1', '3', '5', 'all'], fallback: '3' } as const
const PER_PLAYER = { choices: ['5', '10', '25', 'all'], fallback: '10' } as const
const RARE: QueryChoice<RareLimit> = { choices: ['1', '5', '10'], fallback: '1' }

// --- Settings from the URL ---

const perGame = computed(() => params.getChoice('per_game', PER_GAME))
const perPlayer = computed(() => params.getChoice('per_player', PER_PLAYER))
const hideDlc = computed(() => params.get('hide_dlc') === '1')
const appId = computed<number | null>({
  get: () => params.getPositive('app_id') ?? null,
  set: (id) => params.set({ app_id: id === null ? undefined : String(id) }),
})
const player = computed<number | null>({
  get: () => params.getPositive('player') ?? null,
  set: (id) => params.set({ player: id === null ? undefined : String(id) }),
})
const rare = computed<RareLimit>({
  get: () => params.getChoice('rare', RARE),
  set: (value) => params.set({ rare: value === RARE.fallback ? undefined : value }),
})

/** Why the limit per player does not apply now */
const perPlayerOff = computed(() => {
  if (appId.value !== null) return t('openList.perGameOff')
  return player.value === null ? undefined : t('missed.perPlayerOff')
})

function setPerGame(value: string): void {
  params.set({ per_game: value === PER_GAME.fallback ? undefined : value })
}
function setPerPlayer(value: string): void {
  params.set({ per_player: value === PER_PLAYER.fallback ? undefined : value })
}
function setHideDlc(on: boolean): void {
  params.set({ hide_dlc: on ? '1' : undefined })
}
function togglePlayer(id: number): void {
  player.value = player.value === id ? null : id
}

// --- Answers of the server ---

const limit = ref(STEP)
const filterQuery = computed(() => {
  const query = new URLSearchParams({ lang: languageOf(locale.value), per_game: perGame.value, per_player: perPlayer.value, ...choice.value })
  if (player.value !== null) query.set('player', String(player.value))
  if (appId.value !== null) query.set('app_id', String(appId.value))
  if (hideDlc.value) query.set('hide_dlc', '1')
  return query.toString()
})
// Other settings start again with the first 100
watch(filterQuery, () => (limit.value = STEP))
const { data: result, loading, error } = useAnswer<RarestAchievementList>(
  () => `/api/stats/achievements/rarest?${filterQuery.value}&limit=${limit.value}`,
)
const { data: rareUnlocks, error: stripError } = useAnswer<RareUnlocks>(() => filteredApiPath('/api/stats/accounts/rare-unlocks', choice.value))
const { data: games, error: gamesError } = useAnswer<GameNames[]>(() => `/api/games?lang=${encodeURIComponent(languageOf(locale.value))}`)
const shownError = computed(() => error.value ?? stripError.value ?? gamesError.value)

// --- Rows ---

/** Other settings close the open panel, "show more" keeps it */
const { isOpen, toggleRow } = useOpenRow(filterQuery)

const dateText = (iso: string | null) => (iso === null ? t('whoHasIt.unknownDate') : formatDate(iso))

/** For rows with several accounts; a single one is named in the template, in bold */
function whoText(item: RarestAchievement): string {
  const names = item.unlocked_by.slice(0, NAMES).map((account) => account.name)
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(names)
  return t('rarest.several', {
    count: formatNumber(item.unlocked_by.length),
    names: item.unlocked_by.length > NAMES ? `${names.join(', ')} …` : list,
  })
}

const stackOf = (item: RarestAchievement) =>
  item.unlocked_by.map((account) => ({ ...account, label: t('rarest.avatar', { name: account.name }) }))
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-3 mb-3">
    <GamePicker v-model="appId" :games="games ?? []" :placeholder="t('openList.gameFilter')" />
    <label class="small d-flex align-items-center gap-1 mb-0" :class="{ 'text-body-secondary': appId !== null }">
      {{ t('openList.perGame') }}
      <select
        class="form-select form-select-sm w-auto"
        :value="perGame"
        :disabled="appId !== null"
        :title="appId !== null ? t('openList.perGameOff') : undefined"
        @change="setPerGame(($event.target as HTMLSelectElement).value)"
      >
        <option v-for="value in PER_GAME.choices" :key="value" :value="value">{{ value === 'all' ? t('openList.all') : value }}</option>
      </select>
    </label>
    <label class="small d-flex align-items-center gap-1 mb-0" :class="{ 'text-body-secondary': perPlayerOff !== undefined }">
      {{ t('missed.perPlayer') }}
      <select
        class="form-select form-select-sm w-auto"
        :value="perPlayer"
        :disabled="perPlayerOff !== undefined"
        :title="perPlayerOff"
        @change="setPerPlayer(($event.target as HTMLSelectElement).value)"
      >
        <option v-for="value in PER_PLAYER.choices" :key="value" :value="value">{{ value === 'all' ? t('openList.all') : value }}</option>
      </select>
    </label>
    <div class="form-check form-switch mb-0">
      <input id="rarest-dlc" class="form-check-input" type="checkbox" :checked="hideDlc" @change="setHideDlc(($event.target as HTMLInputElement).checked)" />
      <label class="form-check-label small" for="rarest-dlc">{{ t('missed.hideDlc') }}</label>
    </div>
  </div>

  <RarityStrip v-if="rareUnlocks" v-model:player="player" v-model:limit="rare" :accounts="rareUnlocks.accounts" :limits="RARE.choices" class="mb-2" />

  <BAlert v-if="result && result.not_counted_games > 0" :model-value="true" variant="secondary" class="py-2 small">
    <i class="bi bi-info-circle me-1" aria-hidden="true"></i>
    {{ t('missed.notCounted', { count: formatNumber(result.not_counted_games) }, result.not_counted_games) }}
  </BAlert>
  <BAlert :model-value="shownError !== null" variant="danger">{{ shownError }}</BAlert>

  <div v-if="result === null && error === null" class="text-center py-4">
    <BSpinner :label="t('common.loading')" />
  </div>
  <template v-else-if="result">
    <div v-if="result.items.length === 0" class="card">
      <div class="card-body text-center text-body-secondary py-4">{{ t('missed.empty') }}</div>
    </div>
    <div v-else class="d-flex flex-column gap-1" :class="{ 'opacity-50': loading }">
      <ListedAchievementItem
        v-for="item in result.items"
        :key="achievementKey(item)"
        :achievement="item"
        :have="item.unlocked_by.length"
        :owners="item.owners"
        :unlocked="null"
        :show-bar="false"
        :expanded="isOpen(achievementKey(item))"
        @toggle="toggleRow(achievementKey(item))"
      >
        <template #sub>
          <div class="small mt-1">
            <template v-if="item.unlocked_by.length === 1 && item.unlocked_by[0]">
              <strong>{{ item.unlocked_by[0].name }}</strong> · {{ dateText(item.unlocked_by[0].unlocked_at) }}
            </template>
            <template v-else>{{ whoText(item) }}</template>
          </div>
        </template>
        <template #extra>
          <AvatarStack :accounts="stackOf(item)" @pick="togglePlayer" />
        </template>
      </ListedAchievementItem>
    </div>
    <button v-if="result.has_more && limit < MAX_ROWS" type="button" class="btn btn-sm btn-outline-secondary mt-3" @click="limit = MAX_ROWS">
      {{ t('missed.more', { count: formatNumber(MAX_ROWS - STEP) }) }}
    </button>
    <p v-else-if="result.has_more" class="small text-body-secondary mt-3">{{ t('missed.end', { count: formatNumber(MAX_ROWS) }) }}</p>
  </template>
</template>
