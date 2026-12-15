<script setup lang="ts">
/**
 * "Easily missed" (T6, PLAN_frontend/prototyp_T6_V2.html): achievements almost everyone has, only some of us not.
 * A top list, not pages: the server sends the first 100 rows, "Show 100 more" asks for 200, more there are not.
 *
 * - One row per achievement with the avatars of every account lacking it (from 6 on "+N"). A click on an avatar,
 *   or on a player above the list, shows only what that player lacks.
 * - Only games the account started; private profiles are left out (server side).
 * - Limits per game (default 3) and per player (default 10); rows with several avatars only count per game. The
 *   rules are in AchievementListRepository.missed_achievements. While a player is filtered, the one per player does
 *   not apply, while a game is, neither does: the user wants that whole list. The server sees to that.
 * - Beta "Only what most of us have": only achievements more than half of our players with a start in the game
 *   have (from 3 such players); the row then says "k of n of us have it". With fewer players in the chosen group
 *   there can be no such achievement, so the switch is off.
 * - DLC achievements show a badge (AchievementRow) and can be hidden.
 * - A chosen group or comparison (useChosenGroup) limits everything to its members.
 * - Every setting lives in the URL: per_game, per_player, player, app_id, most_of_us=1, hide_dlc=1.
 * - Each row has the counter "k of n" next to the avatars and opens the panel "who of us has it"
 *   (ListedAchievementItem); only one at a time. A click on an avatar still filters by that player.
 */
import { BAlert, BBadge, BSpinner } from 'bootstrap-vue-next'
import { computed, ref, watch } from 'vue'

import { showsAchievements } from '@/accountVisibility'
import type { AccountInfo, GameNames, MissedAchievement, MissedAchievementList } from '@/api/types'
import AvatarStack from '@/components/AvatarStack.vue'
import GamePicker from '@/components/GamePicker.vue'
import ListedAchievementItem from '@/components/ListedAchievementItem.vue'
import PlayerFilter from '@/components/PlayerFilter.vue'
import { useAnswer } from '@/composables/useAnswer'
import { useChosenGroup } from '@/composables/useChosenGroup'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { achievementKey, useOpenRow } from '@/composables/useOpenRow'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf, useI18n, type MessageKey } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber, formatPlaytime } = useNumberFormat()
const params = useQueryParams()
const { choice, group, includes } = useChosenGroup()

const STEP = 100
const MAX_ROWS = 200
const NAMES = 3
const PER_GAME = { choices: ['1', '3', '5', 'all'], fallback: '3' } as const
const PER_PLAYER = { choices: ['5', '10', '25', 'all'], fallback: '10' } as const
/** MOST_OF_US_MIN_OWNERS in database/repositories/achievement_list_repository.py */
const MOST_OF_US_FROM = 3

// --- Players and games for the filters ---

const { data: accounts, error: accountsError } = useAnswer<AccountInfo[]>('/api/accounts')
const { data: games, error: gamesError } = useAnswer<GameNames[]>(() => `/api/games?lang=${encodeURIComponent(languageOf(locale.value))}`)
const shownAccounts = computed(() => (accounts.value ?? []).filter((account) => showsAchievements(account) && includes(account.account_id)))

// --- Settings from the URL ---

const perGame = computed(() => params.getChoice('per_game', PER_GAME))
const perPlayer = computed(() => params.getChoice('per_player', PER_PLAYER))
const player = computed<number | null>({
  get: () => params.getPositive('player') ?? null,
  set: (id) => params.set({ player: id === null ? undefined : String(id) }),
})
const appId = computed(() => params.getPositive('app_id') ?? null)
/** Why "only what most of us have" finds nothing here */
const mostOfUsOff = computed(() => {
  const known = accounts.value !== null && (choice.value === null || group.value !== null)
  return known && shownAccounts.value.length < MOST_OF_US_FROM ? t('missed.mostOfUsOff', { count: formatNumber(MOST_OF_US_FROM) }) : undefined
})
const mostOfUs = computed(() => params.get('most_of_us') === '1' && mostOfUsOff.value === undefined)
const hideDlc = computed(() => params.get('hide_dlc') === '1')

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
function togglePlayer(id: number): void {
  player.value = player.value === id ? null : id
}
function setAppId(id: number | null): void {
  params.set({ app_id: id === null ? undefined : String(id) })
}
function setFlag(name: 'most_of_us' | 'hide_dlc', on: boolean): void {
  params.set({ [name]: on ? '1' : undefined })
}

// --- The list ---

const limit = ref(STEP)
const filterQuery = computed(() => {
  const query = new URLSearchParams({ lang: languageOf(locale.value), per_game: perGame.value, per_player: perPlayer.value, ...choice.value })
  if (player.value !== null) query.set('player', String(player.value))
  if (appId.value !== null) query.set('app_id', String(appId.value))
  if (mostOfUs.value) query.set('most_of_us', '1')
  if (hideDlc.value) query.set('hide_dlc', '1')
  return query.toString()
})
// Other settings start again with the first 100
watch(filterQuery, () => (limit.value = STEP))
const request = computed(() => `/api/stats/achievements/missed?${filterQuery.value}&limit=${limit.value}`)
const { data: result, loading, error } = useAnswer<MissedAchievementList>(request)

/** Other settings close the open panel, "show more" keeps it */
const { isOpen, toggleRow } = useOpenRow(filterQuery)

const shownError = computed(() => error.value ?? accountsError.value ?? gamesError.value)

// --- Rows ---

const hours = (minutes: number) => formatPlaytime(minutes)

/** For rows with several accounts; a single one is named in the template, in bold */
function whoText(item: MissedAchievement): string {
  const names = item.missing.slice(0, NAMES).map((account) => account.name)
  const list = new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(names)
  return t('missed.several', {
    count: formatNumber(item.missing.length),
    owners: formatNumber(item.owners),
    names: item.missing.length > NAMES ? `${names.join(', ')} …` : list,
  })
}

const stackOf = (item: MissedAchievement) =>
  item.missing.map((account) => ({ ...account, label: t('missed.avatar', { name: account.name, time: hours(account.playtime_minutes) }) }))

const haveText = (item: MissedAchievement) =>
  t('missed.ours', { have: formatNumber(item.owners - item.missing.length), owners: formatNumber(item.owners) })
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-3 mb-2">
    <GamePicker :model-value="appId" :games="games ?? []" :placeholder="t('openList.gameFilter')" @update:model-value="setAppId" />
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
      <input id="missed-dlc" class="form-check-input" type="checkbox" :checked="hideDlc" @change="setFlag('hide_dlc', ($event.target as HTMLInputElement).checked)" />
      <label class="form-check-label small" for="missed-dlc">{{ t('missed.hideDlc') }}</label>
    </div>
    <div class="form-check form-switch mb-0" :title="mostOfUsOff">
      <input
        id="missed-ours"
        class="form-check-input"
        type="checkbox"
        :checked="mostOfUs"
        :disabled="mostOfUsOff !== undefined"
        @change="setFlag('most_of_us', ($event.target as HTMLInputElement).checked)"
      />
      <label class="form-check-label small" for="missed-ours" :title="mostOfUsOff ?? t('missed.mostOfUsInfo', { count: formatNumber(MOST_OF_US_FROM) })">
        {{ t('missed.mostOfUs') }} <BBadge variant="warning" class="beta">{{ t('missed.beta') }}</BBadge>
      </label>
    </div>
  </div>

  <PlayerFilter v-model="player" :accounts="shownAccounts" :label="t('missed.onlyFor')" class="mb-3" />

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
        v-for="(item, index) in result.items"
        :key="achievementKey(item)"
        :achievement="item"
        :have="item.owners - item.missing.length"
        :owners="item.owners"
        :rank="index + 1"
        :expanded="isOpen(achievementKey(item))"
        @toggle="toggleRow(achievementKey(item))"
      >
        <template #sub>
          <div class="small mt-1">
            <template v-if="item.missing.length === 1 && item.missing[0]">
              <i18n-t :keypath="'missed.single' satisfies MessageKey" scope="global">
                <template #name><strong>{{ item.missing[0].name }}</strong></template>
                <template #time>{{ hours(item.missing[0].playtime_minutes) }}</template>
              </i18n-t>
            </template>
            <template v-else>{{ whoText(item) }}</template>
            <template v-if="mostOfUs"> · <span class="text-success">{{ haveText(item) }}</span></template>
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

<style scoped>
.beta {
  font-size: 0.6rem;
  vertical-align: middle;
}
</style>
