<script setup lang="ts">
/**
 * "Easily missed" (T6, PLAN_frontend/prototyp_T6_V2.html): achievements almost everyone has, only some of us not.
 * A top list, not pages: the server sends the first 100 rows, "Show 100 more" asks for 200, more there are not.
 *
 * - One row per achievement with the avatars of every account lacking it (from 6 on "+N"). A click on an avatar,
 *   or on a player above the list, shows only what that player lacks.
 * - Only games the account started; private profiles are left out (server side).
 * - Limits per game (default 3) and per player (default 10); rows with several avatars only count per game. The
 *   rules are in AchievementListRepository.missed_achievements. With a player filter the limit per player does not
 *   apply (decided 2026-11-30): the user wants that player's whole list.
 * - Beta "Only what most of us have": only achievements more than half of our players with a start in the game
 *   have (from 3 such players); the row then says "k of n of us have it".
 * - DLC achievements show a badge (AchievementRow) and can be hidden.
 * - Every setting lives in the URL: per_game, per_player, player, app_id, most_of_us=1, hide_dlc=1.
 * - Each row has the counter "k of n" next to the avatars and opens the panel "who of us has it"
 *   (ListedAchievementItem); only one at a time. A click on an avatar still filters by that player.
 */
import { BAlert, BBadge, BSpinner } from 'bootstrap-vue-next'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { getJson } from '@/api/client'
import { errorMessage } from '@/api/errorMessage'
import type { AccountListEntry, GamePercentageSummary, MissedAchievement, MissedAchievementList } from '@/api/types'
import GamePicker from '@/components/GamePicker.vue'
import ListedAchievementItem from '@/components/ListedAchievementItem.vue'
import PlayerAvatar from '@/components/PlayerAvatar.vue'
import { useNumberFormat } from '@/composables/useNumberFormat'
import { useQueryParams } from '@/composables/useQueryParams'
import { languageOf } from '@/i18n'

const { t, locale } = useI18n()
const { formatNumber, formatPlaytime } = useNumberFormat()
const params = useQueryParams()

const STEP = 100
const MAX_ROWS = 200
const AVATARS = 5
const NAMES = 3
const PER_GAME = { choices: ['1', '3', '5', 'all'], fallback: '3' } as const
const PER_PLAYER = { choices: ['5', '10', '25', 'all'], fallback: '10' } as const

// --- Settings from the URL ---

function choice<T extends string>(name: string, setting: { choices: readonly T[]; fallback: T }): T {
  const value = params.get(name)
  return setting.choices.includes(value as T) ? (value as T) : setting.fallback
}

const perGame = computed(() => choice('per_game', PER_GAME))
const perPlayer = computed(() => choice('per_player', PER_PLAYER))
const player = computed(() => params.getPositive('player') ?? null)
const appId = computed(() => params.getPositive('app_id') ?? null)
const mostOfUs = computed(() => params.get('most_of_us') === '1')
const hideDlc = computed(() => params.get('hide_dlc') === '1')

function setPerGame(value: string): void {
  params.set({ per_game: value === PER_GAME.fallback ? undefined : value })
}
function setPerPlayer(value: string): void {
  params.set({ per_player: value === PER_PLAYER.fallback ? undefined : value })
}
function setPlayer(id: number | null): void {
  params.set({ player: id === null ? undefined : String(id) })
}
function togglePlayer(id: number): void {
  setPlayer(player.value === id ? null : id)
}
function setAppId(id: number | null): void {
  params.set({ app_id: id === null ? undefined : String(id) })
}
function setFlag(name: 'most_of_us' | 'hide_dlc', on: boolean): void {
  params.set({ [name]: on ? '1' : undefined })
}

// --- The list ---

const limit = ref(STEP)
const result = shallowRef<MissedAchievementList | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

const filterQuery = computed(() => {
  // With a player filter the limit per player does not apply: the user asked for that player's list
  const query = new URLSearchParams({
    lang: languageOf(locale.value),
    per_game: perGame.value,
    per_player: player.value === null ? perPlayer.value : 'all',
  })
  if (player.value !== null) query.set('player', String(player.value))
  if (appId.value !== null) query.set('app_id', String(appId.value))
  if (mostOfUs.value) query.set('most_of_us', '1')
  if (hideDlc.value) query.set('hide_dlc', '1')
  return query.toString()
})
// Other settings start again with the first 100
watch(filterQuery, () => (limit.value = STEP))
const request = computed(() => `/api/stats/achievements/missed?${filterQuery.value}&limit=${limit.value}`)

async function load(path: string): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const answer = await getJson<MissedAchievementList>(path)
    if (path === request.value) result.value = answer
  } catch (caught) {
    if (path === request.value) error.value = errorMessage(caught)
  } finally {
    if (path === request.value) loading.value = false
  }
}
watch(request, (path) => void load(path), { immediate: true })

/** The row whose panel is open, as app_id/api_name; other settings close it, "show more" keeps it */
const openRow = ref<string | null>(null)
watch(filterQuery, () => (openRow.value = null))
const toggleRow = (key: string) => (openRow.value = openRow.value === key ? null : key)
const rowKey = (item: MissedAchievement) => `${item.app_id}/${item.api_name}`

// --- Players and games for the filters ---

const accounts = shallowRef<AccountListEntry[]>([])
const games = shallowRef<GamePercentageSummary[]>([])

onMounted(async () => {
  try {
    // Private profiles and those hiding every achievement can never lack one here (server side, CONVENTIONS.md §12)
    accounts.value = (await getJson<AccountListEntry[]>('/api/accounts')).filter(
      (account) => account.is_public && account.games_with_achievements !== account.hidden_games,
    )
  } catch (caught) {
    error.value = errorMessage(caught)
  }
})

async function loadGames(): Promise<void> {
  const language = languageOf(locale.value)
  try {
    const answer = await getJson<GamePercentageSummary[]>(`/api/stats/games/global-percentage-summary?lang=${encodeURIComponent(language)}`)
    if (languageOf(locale.value) === language) games.value = answer
  } catch (caught) {
    error.value = errorMessage(caught)
  }
}
watch(locale, loadGames, { immediate: true })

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

const haveText = (item: MissedAchievement) =>
  t('missed.ours', { have: formatNumber(item.owners - item.missing.length), owners: formatNumber(item.owners) })

const playerName = computed(() => accounts.value.find((account) => account.id === player.value)?.name ?? null)
</script>

<template>
  <div class="d-flex flex-wrap align-items-center gap-3 mb-2">
    <GamePicker :model-value="appId" :games="games" :placeholder="t('openList.gameFilter')" @update:model-value="setAppId" />
    <label class="small d-flex align-items-center gap-1 mb-0">
      {{ t('openList.perGame') }}
      <select class="form-select form-select-sm w-auto" :value="perGame" @change="setPerGame(($event.target as HTMLSelectElement).value)">
        <option v-for="value in PER_GAME.choices" :key="value" :value="value">{{ value === 'all' ? t('openList.all') : value }}</option>
      </select>
    </label>
    <label class="small d-flex align-items-center gap-1 mb-0" :class="{ 'text-body-secondary': player !== null }">
      {{ t('missed.perPlayer') }}
      <select
        class="form-select form-select-sm w-auto"
        :value="perPlayer"
        :disabled="player !== null"
        :title="player !== null ? t('missed.perPlayerOff') : undefined"
        @change="setPerPlayer(($event.target as HTMLSelectElement).value)"
      >
        <option v-for="value in PER_PLAYER.choices" :key="value" :value="value">{{ value === 'all' ? t('openList.all') : value }}</option>
      </select>
    </label>
    <div class="form-check form-switch mb-0">
      <input id="missed-dlc" class="form-check-input" type="checkbox" :checked="hideDlc" @change="setFlag('hide_dlc', ($event.target as HTMLInputElement).checked)" />
      <label class="form-check-label small" for="missed-dlc">{{ t('missed.hideDlc') }}</label>
    </div>
    <div class="form-check form-switch mb-0">
      <input id="missed-ours" class="form-check-input" type="checkbox" :checked="mostOfUs" @change="setFlag('most_of_us', ($event.target as HTMLInputElement).checked)" />
      <label class="form-check-label small" for="missed-ours" :title="t('missed.mostOfUsInfo')">
        {{ t('missed.mostOfUs') }} <BBadge variant="warning" class="beta">{{ t('missed.beta') }}</BBadge>
      </label>
    </div>
  </div>

  <div class="d-flex flex-wrap align-items-center gap-1 mb-3" role="group" :aria-label="t('missed.onlyFor')">
    <span class="small text-body-secondary me-1">{{ t('missed.onlyFor') }}</span>
    <button
      v-for="account in accounts"
      :key="account.id"
      type="button"
      class="chip"
      :class="{ on: player === account.id }"
      :aria-pressed="player === account.id"
      @click="togglePlayer(account.id)"
    >
      <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="24" />
    </button>
    <template v-if="player !== null">
      <span class="small ms-2">{{ playerName }}</span>
      <button type="button" class="btn btn-sm btn-outline-info ms-2 py-0" @click="setPlayer(null)">
        <i class="bi bi-x-lg me-1" aria-hidden="true"></i>{{ t('missed.showAll') }}
      </button>
    </template>
  </div>

  <BAlert v-if="result && result.not_counted_games > 0" :model-value="true" variant="secondary" class="py-2 small">
    <i class="bi bi-info-circle me-1" aria-hidden="true"></i>
    {{ t('missed.notCounted', { count: formatNumber(result.not_counted_games) }, result.not_counted_games) }}
  </BAlert>
  <BAlert :model-value="error !== null" variant="danger">{{ error }}</BAlert>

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
        :key="rowKey(item)"
        :achievement="item"
        :have="item.owners - item.missing.length"
        :owners="item.owners"
        :rank="index + 1"
        :expanded="openRow === rowKey(item)"
        @toggle="toggleRow(rowKey(item))"
      >
        <template #sub>
          <div class="small mt-1">
            <template v-if="item.missing.length === 1">
              <i18n-t keypath="missed.single" scope="global">
                <template #name><strong>{{ item.missing[0]!.name }}</strong></template>
                <template #time>{{ hours(item.missing[0]!.playtime_minutes) }}</template>
              </i18n-t>
            </template>
            <template v-else>{{ whoText(item) }}</template>
            <template v-if="mostOfUs"> · <span class="text-success">{{ haveText(item) }}</span></template>
          </div>
        </template>
        <template #extra>
          <span class="avatar-stack d-none d-sm-inline-flex">
            <button
              v-for="account in item.missing.slice(0, AVATARS)"
              :key="account.account_id"
              type="button"
              class="stacked"
              :aria-label="t('missed.avatar', { name: account.name, time: hours(account.playtime_minutes) })"
              @click="togglePlayer(account.account_id)"
            >
              <PlayerAvatar :name="account.name" :url="account.avatar_url" :size="28" />
            </button>
            <span
              v-if="item.missing.length > AVATARS"
              class="stacked more"
              :title="item.missing.slice(AVATARS).map((account) => account.name).join(', ')"
            >
              +{{ formatNumber(item.missing.length - AVATARS) }}
            </span>
          </span>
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
.chip {
  all: unset;
  cursor: pointer;
  opacity: 0.55;
  border-radius: var(--bs-border-radius-sm);
  line-height: 0;
}

.chip.on,
.chip:hover {
  opacity: 1;
}

.chip.on {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 1px;
}

.chip:focus-visible,
.stacked:focus-visible {
  outline: 2px solid var(--bs-link-color);
  outline-offset: 1px;
}

.avatar-stack {
  flex-shrink: 0;
  align-items: center;
}

.stacked {
  all: unset;
  cursor: pointer;
  line-height: 0;
  margin-left: -6px;
  border: 2px solid var(--bs-secondary-bg);
  border-radius: var(--bs-border-radius-sm);
}

.stacked:first-child {
  margin-left: 0;
}

.more {
  cursor: default;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  font-size: 0.65rem;
  line-height: 1;
  background-color: var(--bs-tertiary-bg);
}

.beta {
  font-size: 0.6rem;
  vertical-align: middle;
}
</style>
